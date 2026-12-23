"""Measure input recovery with the fixed public inventories."""

import argparse
from collections import Counter, defaultdict
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import random
import re

from address_segmentation.normalize import fold_accents
from tools.benchmark_solution import MAX_LIMIT_NS, MEAN_LIMIT_NS, load_solution_class, run_pass
from tools.datasets import EvaluationCase, get_platform_metadata, sha256_file
from tools.evaluate_teacher_v2 import compare_teacher_v2, load_teacher_v2, write_report
from tools.sweep_recovery import encode_typing


def transpose(text):
    """Swap the last pair of distinct adjacent letters, leaving numbers intact."""
    for i in range(len(text) - 1, 0, -1):
        left, right = text[i - 1:i + 1]
        if left.isalpha() and right.isalpha() and left.casefold() != right.casefold():
            return text[:i - 1] + right + left + text[i + 1:]
    return text


def telex(text):
    # Keep punctuation out of the syllable so that "Chánh," ends in "s,".
    return re.sub(r"[^\W\d_]+", lambda m: encode_typing(m[0], "telex") or m[0], text)


def variants(case):
    street, ward, province = (case.expected[f] for f in ("street", "ward", "province"))
    first, middle, last = (part.strip() for part in case.address.split(","))
    if not middle.endswith(ward) or not last.endswith(province):
        raise ValueError(f"Unexpected public component boundaries at row {case.id}")
    yield "public", case.address
    yield "folded", fold_accents(case.address)
    yield "no_comma", case.address.replace(",", "")
    yield "dash", case.address.replace(", ", " - ")
    yield "slash", case.address.replace(", ", "/")
    yield "bare", f"123 {street}, {ward}, {province}"
    yield "bare_no_comma", f"123 {street} {ward} {province}"
    yield "compact_names", "123 " + ", ".join(
        label.replace(" ", "") for label in (street, ward, province))
    yield "telex_names", f"123 {telex(street)}, {telex(ward)}, {telex(province)}"
    yield "telex_original", telex(case.address)
    yield "without_ward", f"{first}, {last}"
    if last.startswith("Thành phố"):
        yield "joined_city", f"{first}, {middle}, Thànhphố{province}"
        yield "dotted_city", f"{first}, {middle}, T.P. {province}"
    if street.startswith("Đ"):
        yield "initial_control", f"123 {street}, {middle}, {last}"
        yield "lost_initial", f"123 {street[1:]}, {middle}, {last}"
    if street[0].isalpha():
        yield "house_control", f"74/59 {street}, {middle}, {last}"
        yield "attached_house", f"74/59{street}, {middle}, {last}"
        yield "house_slash_fields", f"74/59 {street}/{middle}/{last}"
    typo = transpose(street)
    for field, label in case.expected.items():
        edited = transpose(label)
        if edited != label:
            labels = {**case.expected, field: edited}
            yield f"bare_{field}_typo", "123 " + " ".join(
                labels[key] for key in ("street", "ward", "province"))
    # Vary accents and delimiters independently on exactly the same typos.
    damaged = f"123 {typo}, {transpose(ward)}, {transpose(province)}"
    yield "three_typos", damaged
    yield "typos_no_comma", damaged.replace(",", "")
    yield "typos_folded", fold_accents(damaged)
    yield "typos_folded_no_comma", fold_accents(damaged).replace(",", "")
    if typo != street:
        for name, prefix in (("number", "12A"), ("alley", "Ngõ 12A"), ("suffix", "74/59 B")):
            yield name + "_clean", f"{prefix} {street}, {middle}, {last}"
            yield name + "_typo", f"{prefix} {typo}, {middle}, {last}"
    if first.startswith(("Ngách ", "Kiệt ", "Hẻm ", "Ngõ ")) and first.endswith(street) and typo != street:
        yield "original_alley_typo", f"{first[:-len(street)]}{typo}, {middle}, {last}"
    # Preserve the teacher's original markers, including joined forms.
    if transpose(ward) != ward:
        yield "ward_typo", f"{first}, {middle[:-len(ward)]}{transpose(ward)}, {last}"
    if transpose(province) != province:
        yield "province_typo", f"{first}, {middle}, {last[:-len(province)]}{transpose(province)}"


def build_groups(cases):
    groups = defaultdict(list)
    for case in cases:
        for name, address in variants(case):
            expected = case.expected
            if name == "without_ward":
                expected = {**expected, "ward": ""}
            groups[name].append(replace(case, address=address, expected=expected))
    # The grader may combine three unrelated places. Rotate the original
    # components independently, retaining their house numbers and markers.
    if len(cases) >= 3:
        for i, case in enumerate(cases):
            ward = cases[(i + 1) % len(cases)]
            province = cases[(i - 1) % len(cases)]
            address = ",".join(row.address.split(",")[j]
                               for j, row in enumerate((case, ward, province)))
            expected = dict(street=case.expected["street"], ward=ward.expected["ward"],
                            province=province.expected["province"])
            groups["mixed_fields"].append(replace(case, address=address, expected=expected))
    return groups


def boundary_groups(cases, inventories):
    """Keep the original 35 scenarios comparable. Test combinations separately."""
    groups = defaultdict(list)
    groups["public"].extend(cases)
    folded = Counter(map(fold_accents, inventories["street"]))
    for case in cases:
        s, w, p = (case.expected[k] for k in ("street", "ward", "province"))
        a, b, c = case.address.split(", ")
        variants = {
            "slash_first": f"{a}/{b}, {c}",
            "slash_second": f"{a}, {b}/{c}",
            "compact_no_comma": "123 " + " ".join(x.replace(" ", "") for x in (s, w, p)),
        }
        typo = transpose(w)
        if w != typo:
            variants["comma_before_ward"] = f"123 {s}, {typo} {p}"
            variants["comma_after_ward"] = f"123 {s} {typo}, {p}"
        if re.fullmatch(r"(Ngõ|Ngách|Hẻm|Kiệt) [0-9/]+ " + re.escape(s), a):
            variants["attached_alley"] = f"{a[:-len(s)-1]}{s}, {b}, {c}"
        if s[0].isalpha():
            variants["attached_after_so"] = f"Số 74/59{s}, {b}, {c}"
        street = fold_accents(s)
        if folded[street] == 1 and street != s.casefold():
            variants["house_4A"] = f"Số 4A Đường {street}, {b}, {c}"
        for name, text in variants.items():
            groups[name].append(replace(case, address=text))
    if cases:
        for i, street in enumerate(inventories["street"], 1):
            groups["joined_street"].append(replace(
                cases[0], id=str(i), group_id=str(i), address="Đường" + street,
                expected={"street": street, "ward": "", "province": ""}))
    return groups


def recombined_groups(cases, inventories, seed=20261223):
    """Shuffle each inventory independently and exercise every label at least five times."""
    rng = random.Random(seed)
    fields = ("street", "ward", "province")
    count = 5 * max(len(inventories[f]) for f in fields)

    def shuffled(labels):
        if not labels:
            raise ValueError("Recombined probes need three nonempty inventories")
        pool = []
        while len(pool) < count:
            pool.extend(rng.sample(labels, len(labels)))
        return pool[:count]

    groups = defaultdict(list)
    groups["public"].extend(cases)
    pools = [shuffled(inventories[f]) for f in fields]
    # Skip inputs that lose the only distinguishing letters or accents.
    folded_counts = {f: Counter(map(fold_accents, inventories[f])) for f in fields}
    initials = {p: "".join(w[0] for w in p.split()) for p in inventories["province"]}
    initial_counts = Counter(map(fold_accents, initials.values()))
    for i, triple in enumerate(zip(*pools), 1):
        street, ward, province = triple
        expected = dict(zip(fields, triple))
        bare = "123 " + ", ".join(triple)
        probes = {
            "marked": f"123 Đường {street}, Phường {ward}, Tỉnh {province}",
            "bare": bare,
            "no_comma": bare.replace(",", ""),
            "swap": "123 " + ", ".join(map(transpose, triple)),
        }
        if all(folded_counts[f][fold_accents(v)] == 1 for f, v in expected.items()):
            probes["folded"] = fold_accents(bare)
        short = initials[province]
        if len(short) > 1 and initial_counts[fold_accents(short)] == 1:
            probes["province_initials"] = f"123 {street}, {ward}, {short}"
        for name, text in probes.items():
            groups[name].append(EvaluationCase(
                str(i), text, expected, ("recombined", name), str(i), "recoverable"))
    return groups


def input_hash(group):
    rows = [(case.id, case.address, case.expected) for case in group]
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


def compare_groups(groups, report, baseline):
    if groups.keys() != baseline["groups"].keys():
        raise ValueError("Baseline scenarios differ")
    changes = {}
    for name, group in groups.items():
        old = baseline["groups"][name]
        current = report["groups"][name]
        if old.get("input_sha256") != current["input_sha256"]:
            raise ValueError(f"Baseline inputs differ for {name}")
        changes[name] = compare_teacher_v2(
            group, report["source"], current["metrics"],
            {"metadata": baseline["source"], "metrics": old["metrics"]})
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--solution", type=Path, default=Path("Group_01/Group_01.ipynb"))
    parser.add_argument("--output", type=Path, default=Path("reports/private-review/probes.json"))
    parser.add_argument("--baseline", type=Path, help="Previous probe JSON for the same inputs")
    scenarios = parser.add_mutually_exclusive_group()
    scenarios.add_argument("--boundaries", action="store_true",
                           help="Run the extra separator, joined name and house number scenarios")
    scenarios.add_argument("--recombined", action="store_true",
                           help="Independently shuffle all three public name lists")
    args = parser.parse_args()
    inventories, cases, metadata = load_teacher_v2("teacher-info/v2_2_level_address")
    solution = load_solution_class(args.solution)
    results = {}
    print("scenario                  rows    street ward prov   correct    mean_ms max_ms")
    if args.recombined:
        groups = recombined_groups(cases, inventories)
    elif args.boundaries:
        groups = boundary_groups(cases, inventories)
    else:
        groups = build_groups(cases)
    for name, group in groups.items():
        stats, _ = run_pass(solution, inventories, group)
        stats["input_sha256"] = input_hash(group)
        results[name] = stats
        metrics = stats["metrics"]
        rates = metrics["per_field_accuracy"]
        counts = " ".join(f"{rates[f]['numerator']:4}" for f in ("street", "ward", "province"))
        print(f"{name:25} {len(group):4}     {counts}  "
              f"{metrics['correct_fields']:3}/{metrics['total_fields']:<3}    "
              f"{stats['mean_ns']/1e6:6.3f} {stats['maximum_ns']/1e6:6.3f}")
    report = {
        "source": metadata, "solution_sha256": sha256_file(args.solution),
        "platform": get_platform_metadata(), "groups": results,
    }
    regressions = 0
    if args.baseline:
        baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
        changes = compare_groups(groups, report, baseline)
        report["baseline_sha256"] = baseline["solution_sha256"]
        report["changes"] = changes
        regressions = sum(len(row["fields"]) for diff in changes.values() for row in diff["regressions"])
        print(f"Field regressions: {regressions}")
    write_report(args.output, report)
    return bool(regressions) or any(r["exceptions"] or r["mean_ns"] > MEAN_LIMIT_NS or r["maximum_ns"] > MAX_LIMIT_NS
               for r in results.values()) or bool(results["public"]["metrics"]["failures"])


if __name__ == "__main__":
    raise SystemExit(main())
