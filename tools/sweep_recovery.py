"""Reproducible source-recovery diagnostics, separate from labelled accuracy tests.

Mutations retain their source label, not an asserted unique interpretation. A
different returned label is a source mismatch, not automatically a matcher bug.
Latency measures identify() after construction; trace collection is untimed.
"""

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
import json
from pathlib import Path
import random
import time
import unicodedata

from address_segmentation import AddressMatcher
from address_segmentation.catalog import Catalog
from address_segmentation.io import load_config, load_dictionary
from address_segmentation.model import MatcherConfig
from address_segmentation.normalize import fold_accents
from tools.benchmark import compute_stats
from tools.datasets import canonical_json_hash, get_platform_metadata, get_source_hash, sha256_file
from tools.evaluate_teacher_v2 import load_teacher_v2

FIELDS = ("street", "ward", "province")
TONE_KEYS = dict(zip("\u0301\u0300\u0309\u0303\u0323", ("s1", "f2", "r3", "x4", "j5")))
SHAPE_KEYS = {"ă": ("aw", "a8"), "â": ("aa", "a6"), "ê": ("ee", "e6"),
              "ô": ("oo", "o6"), "ơ": ("ow", "o7"), "ư": ("uw", "u7"), "đ": ("dd", "d9")}


def encode_typing(word, mode):
    """Encode contiguous shape pairs and a terminal tone, independently of decoder."""
    index = 0 if mode == "telex" else 1
    decomposed = unicodedata.normalize("NFD", word.casefold())
    tones = [TONE_KEYS[c][index] for c in decomposed if c in TONE_KEYS]
    if len(tones) > 1:
        return None  # Not a single Vietnamese syllable.
    shaped = unicodedata.normalize("NFC", "".join(c for c in decomposed if c not in TONE_KEYS))
    return "".join(SHAPE_KEYS.get(c, (c, c))[index] for c in shaped) + "".join(tones)


def marker_for(entry):
    if entry.field == "street":
        return "Đường", "Đ"
    prefix = tuple(fold_accents(w) for w in entry.prefix_tokens)
    if entry.field == "ward":
        if prefix in (("xa",), ("x",)):
            return "Xã", "X"
        if prefix in (("thi", "tran"), ("tt",)):
            return "Thị trấn", "TT"
        return "Phường", "P"
    return ("Tỉnh", "T") if prefix in (("tinh",), ("t",)) else ("Thành phố", "TP")


def swap_positions(text):
    return [i for i in range(len(text) - 1)
            if text[i].isalpha() and text[i + 1].isalpha() and text[i] != text[i + 1]]


def swap(text, index):
    return text[:index] + text[index + 1] + text[index] + text[index + 2:]


def variants(entry):
    body = " ".join(entry.body_nfc_tokens)
    folded = " ".join(entry.body_folded_tokens)
    marker, joined = marker_for(entry)
    yield "exact-control", marker + " " + body
    yield "folded-control", marker + " " + folded
    for index in swap_positions(folded):
        yield "transposition", marker + " " + swap(folded, index)
    positions = swap_positions(folded)
    if positions and positions[-1] > positions[0] + 1:
        yield "two-transpositions", marker + " " + swap(swap(folded, positions[0]), positions[-1])
    if len(entry.body_nfc_tokens) > 1:
        yield "compact", marker + " " + body.replace(" ", "")
    yield "joined-marker", joined + body.title()
    if positions:
        yield "joined-transposition", joined + swap(folded, positions[-1]).title()
    for mode in ("telex", "vni"):
        words = [encode_typing(word, mode) for word in entry.body_nfc_tokens]
        if all(word is not None for word in words) and " ".join(words) != body:
            yield mode, marker + " " + " ".join(words)


def generate_probes(dictionaries, per_bucket=0, seed=42):
    """Sweep alphabetic bodies; sample labels per field and spaced name length.

    Eligibility and collision flags use dictionary text, never predictions. All
    adjacent unequal letters within each word are swapped for selected labels.
    Numeric bodies and punctuation other than marker periods are excluded.
    """
    if per_bucket < 0:
        raise ValueError("per_bucket must be non-negative")
    entries = Catalog(**dictionaries).entries
    buckets, body_labels = defaultdict(list), defaultdict(set)
    excluded = Counter()
    for entry in entries:
        words = entry.body_nfc_tokens
        # Tokenization drops punctuation; inspect the original label as well.
        if not words or not all(c.isalpha() or c.isspace() or c == "." for c in entry.canonical_label):
            excluded[entry.field] += 1
            continue
        if not all(word.isalpha() for word in words):
            excluded[entry.field] += 1
            continue
        marker, _ = marker_for(entry)
        folded = " ".join(entry.body_folded_tokens)
        body_labels[entry.field, marker, folded].add(entry.canonical_label)
        buckets[entry.field, len(folded)].append(entry)
    rng = random.Random(seed)
    selected = []
    for key, bucket in sorted(buckets.items()):
        selected.extend(rng.sample(bucket, per_bucket) if per_bucket and len(bucket) > per_bucket else bucket)
    probes = []
    for entry in selected:
        folded = " ".join(entry.body_folded_tokens)
        marker, _ = marker_for(entry)
        seen = set()
        for kind, address in variants(entry):
            if (kind, address) in seen:
                continue
            seen.add((kind, address))
            # Known literal and source-body collisions are evidence of ambiguity;
            # this does not enumerate every fuzzy neighbour in the dictionary.
            input_body = address[len(marker) + 1:] if address.startswith(marker + " ") else ""
            alternatives = body_labels.get((entry.field, marker, fold_accents(input_body)), set())
            probes.append({"id": f"sweep-{len(probes) + 1}", "field": entry.field,
                           "label": entry.canonical_label, "kind": kind, "address": address,
                           "name_length": len(folded),
                           "source_body_collision": len(body_labels[entry.field, marker, folded]) > 1,
                           "literal_alternatives": sorted(alternatives - {entry.canonical_label})})
    origins = defaultdict(set)
    for probe in probes:
        origins[probe["field"], probe["address"]].add(probe["label"])
    for probe in probes:
        probe["multiple_generated_origins"] = len(origins[probe["field"], probe["address"]]) > 1
    return probes, {"eligible_labels": sum(map(len, buckets.values())),
                    "selected_labels": len(selected), "excluded_labels_by_field": dict(excluded),
                    "buckets": [{"field": field, "name_length": length, "eligible": len(bucket),
                                 "selected": min(len(bucket), per_bucket) if per_bucket else len(bucket)}
                                for (field, length), bucket in sorted(buckets.items())]}


def summarize(records):
    outcomes = Counter(record["outcome"] for record in records)
    return {"count": len(records),
            **{key: outcomes[key] for key in ("recovered", "other_label", "abstained")},
            "complete_source_matches": sum(record["complete_source_match"] for record in records),
            "unexpected_other_field": sum(bool(record["unexpected_fields"]) for record in records),
            "known_collision_cases": sum(record["known_collision"] for record in records),
            "budget_exhausted": sum(record["budgets"]["exhausted"] for record in records),
            "exhaustion_flags": dict(Counter(flag for record in records
                                             for flag, hit in record["budgets"].get("exhaustion_flags", {}).items() if hit)),
            "latency": compute_stats([ns for record in records for ns in record["latency_ns"]]),
            "work_counts": {key: {"mean": sum(values) / len(values), "max": max(values)}
                            for key in ("postings", "verifications", "candidates_per_span")
                            if (values := [record["budgets"]["counts"][key] for record in records])}}


def run_sweep(matcher, probes, repetitions=3, seed=42):
    if repetitions <= 0:
        raise ValueError("repetitions must be positive")
    records = []
    for probe in probes:
        prediction, trace = matcher.identify_with_trace(probe["address"])
        field = probe["field"]
        value = prediction[field]
        outcome = "recovered" if value == probe["label"] else "abstained" if value is None else "other_label"
        unexpected = {f: prediction[f] for f in FIELDS if f != field and prediction[f] is not None}
        stages = {stage: any(c["field"] == field and c["label"] == probe["label"] for c in trace[stage])
                  for stage in ("retrieved", "verified", "retained")}
        records.append({**probe, "prediction": prediction, "outcome": outcome,
                        "complete_source_match": outcome == "recovered" and not unexpected,
                        "unexpected_fields": unexpected, "target_in_stages": stages,
                        "rejection_reason": trace["selection"]["rejection_reasons"].get(field),
                        "known_collision": bool(probe["source_body_collision"] or probe["literal_alternatives"]
                                                or probe["multiple_generated_origins"]),
                        "budgets": trace["budgets"], "latency_ns": []})
    print(f"Collected traces for {len(records)} probes", flush=True)
    rng = random.Random(seed)
    for repetition in range(repetitions):
        order = list(range(len(records)))
        rng.shuffle(order)
        for index in order:
            record = records[index]
            start = time.perf_counter_ns()
            prediction = matcher.identify(record["address"])
            elapsed = time.perf_counter_ns() - start
            if prediction != record["prediction"]:
                raise ValueError(f"Trace/identify or repeated-call mismatch: {record['id']}")
            record["latency_ns"].append(elapsed)
        print(f"Timing repetition {repetition + 1}/{repetitions} complete", flush=True)
    groups = {}
    for dimension in ("kind", "field", "name_length", "known_collision"):
        grouped = defaultdict(list)
        for record in records:
            grouped[str(record[dimension])].append(record)
        groups[dimension] = {key: summarize(value) for key, value in sorted(grouped.items())}
    grouped = defaultdict(list)
    for record in records:
        grouped[f"{record['kind']}/{record['name_length']}"].append(record)
    groups["kind_and_length"] = {key: summarize(value) for key, value in sorted(grouped.items())}
    return {"summary": summarize(records), "groups": groups, "records": records}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--dictionary", type=Path)
    source.add_argument("--teacher-dir", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--per-bucket", type=int, default=0, help="Labels per field/name-length bucket; 0 sweeps all.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--config", type=Path)
    args = parser.parse_args(argv)
    if args.per_bucket < 0 or args.repetitions < 1:
        parser.error("--per-bucket must be non-negative and --repetitions must be positive")
    if args.teacher_dir:
        inventories, _, provenance = load_teacher_v2(args.teacher_dir)
        dictionaries = {field + "s": inventories[field] for field in FIELDS}
    else:
        dictionaries = load_dictionary(str(args.dictionary))
        provenance = {"dictionary_path": str(args.dictionary), "dictionary_sha256": sha256_file(args.dictionary)}
    config = load_config(str(args.config)) if args.config else MatcherConfig()
    source_hash, harness_hash = get_source_hash(), sha256_file(__file__)
    probes, coverage = generate_probes(dictionaries, args.per_bucket, args.seed)
    if not probes:
        parser.error("No eligible alphabetic labels in dictionary")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    probes_path = args.output_dir / "probes.jsonl"
    probes_path.write_text("".join(json.dumps(probe, ensure_ascii=False) + "\n" for probe in probes), encoding="utf-8")
    start = time.perf_counter_ns()
    matcher = AddressMatcher(**dictionaries, config=config)
    construction_ns = time.perf_counter_ns() - start
    print(f"Sweeping {len(probes)} probes from {coverage['selected_labels']} labels", flush=True)
    report = run_sweep(matcher, probes, args.repetitions, args.seed)
    report["metadata"] = {"schema_version": 1, "provenance": provenance, "coverage": coverage,
                          "dictionary_counts": {key: len(value) for key, value in dictionaries.items()},
                          "dictionary_hash": canonical_json_hash(dictionaries),
                          "probes_hash": sha256_file(probes_path), "source_hash": source_hash,
                          "harness_hash": harness_hash, "platform": get_platform_metadata(),
                          "config": asdict(config), "seed": args.seed, "per_bucket": args.per_bucket,
                          "repetitions": args.repetitions, "construction_ns": construction_ns,
                          "timing": "Warm identify only, after untimed trace pass; excludes construction, tracing, scoring and I/O.",
                          "interpretation": "Source-label recovery diagnostics, not labelled accuracy. Known collisions are flags, not an exhaustive ambiguity oracle; other_label requires review. Length includes inter-word spaces. Two-transpositions applies two disjoint swaps, not necessarily minimum edit distance two."}
    output = args.output_dir / "report.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    print(f"Report: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
