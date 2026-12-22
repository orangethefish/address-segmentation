"""Joint candidate enumeration, combination scoring, top-K pruning, and ambiguity resolution.

# Selection and Ambiguity Model (Stage C)

This module implements joint candidate selection across fields (street, ward, province).
Unlike single-field independent matching, joint selection evaluates complete triples:

1. **Compatibility**:
   Combinations cannot reuse overlapping character spans across different fields.
   Candidates at distinct non-overlapping spans can both be selected even if they share
   canonical labels.
2. **Deterministic Top-K Pruning**:
   Each field retains at most K candidates (default 8). If pruning is required for a field,
   it is conservatively nulled BEFORE scoring and recorded in `pruned_fields` to prevent
   arbitrarily omitted candidates from creating false uniqueness or biasing other fields.
3. **Contained Name Supersession**:
   At one occurrence, complete exact/folded names supersede contained fragments,
   preserving explicit accents and independent markers. Verified recovery can
   explain contained name fragments. Separate occurrences remain competitors.
4. **Ambiguity and Rejection Policy**:
   A field is emitted only if:
   - Exactly one canonical label appears across all combinations within `ambiguity_margin`
     of the global best score.
   - The null interpretation does NOT appear within `ambiguity_margin` of the global best score.
   - The winning candidate's score meets or exceeds `min_score` (default 10.0).
   - The field was not pruned.
   Deterministic ordering is strictly used for trace/display reproducibility, NEVER for tie resolution.
"""

from bisect import bisect_left
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from address_segmentation.model import Candidate, MatcherConfig

if TYPE_CHECKING:
    from address_segmentation.normalize import Token

FIELDS: tuple[str, ...] = ("street", "ward", "province")


def _has_conflicting_accents(
    longer: Candidate,
    short: Candidate,
    tokens: Sequence["Token"],
) -> bool:
    """Return True if tokens under `longer` outside `short` have explicit accents disagreeing with `longer`."""
    longer_tokens = [t for t in tokens if t.start >= longer.start and t.end <= longer.end]
    if len(longer_tokens) == len(longer.entry.nfc_tokens):
        target_nfc = longer.entry.nfc_tokens
    elif len(longer_tokens) == len(longer.entry.body_nfc_tokens):
        target_nfc = longer.entry.body_nfc_tokens
    else:
        target_set = frozenset(longer.entry.nfc_tokens)
        return any(
            (t.end <= short.start or t.start >= short.end)
            and t.nfc != t.folded
            and t.nfc not in target_set
            for t in longer_tokens
        )
    return any(
        (t.end <= short.start or t.start >= short.end)
        and t.nfc != t.folded
        and t.nfc != target_tok
        for t, target_tok in zip(longer_tokens, target_nfc)
    )


def supersede_contained_prefixes(
    candidates: list[Candidate],
    tokens: Sequence["Token"] | None = None,
) -> list[Candidate]:
    """Prefer complete names over their contained fragments at one occurrence.

    Full exact/folded names explain unmarked fragments across fields; recovered
    names can explain contained fragments across fields. Separate occurrences and
    explicitly marked competing fields remain independent.
    """
    by_start: dict[int, list[Candidate]] = {}
    for candidate in candidates:
        by_start.setdefault(candidate.start, []).append(candidate)
    starts = sorted(by_start)
    removed = set()
    # A literal full canonical spelling is stronger than a different entry's
    # marker-plus-body interpretation of the identical text. This matters when
    # both "Phố X" and "Đường X" are catalog labels: "Phố X" is exact evidence
    # for the former, even though "Phố" can also act as a street marker.
    for candidate in candidates:
        if candidate.path != "exact" or "exact_full" not in candidate.reasons:
            continue
        for other in by_start[candidate.start]:
            if (other is not candidate and other.end == candidate.end
                    and other.field == candidate.field and other.path == "exact"
                    and "exact_body" in other.reasons):
                removed.add(id(other))
    for longer in candidates:
        # Compare only candidates inside this occurrence, rather than scanning all
        # repeated names elsewhere in a long input.
        for pos in range(bisect_left(starts, longer.start), bisect_left(starts, longer.end)):
            for short in by_start[starts[pos]]:
                if (short is longer or short.end > longer.end
                        or (short.start == longer.start and short.end == longer.end)
                        or (short.field == longer.field and short.label == longer.label)):
                    continue
                if short.field != longer.field and short.context_marker:
                    continue
                if (longer.path == "fuzzy" and longer.cost == 1 and short.path == "abbreviation"
                        and longer.start == short.start and short.field == longer.field
                        and longer.score >= short.score and not short.context_marker):
                    # The last word of an apparent abbreviation may simply be
                    # the middle of a longer, fully verified name.
                    removed.add(id(short))
                if longer.path in ("exact", "folded") and "province_initials" not in longer.reasons:
                    # A fully observed name supersedes its contained name fragments,
                    # including suffixes. Preserve explicit accent evidence: an exact
                    # fragment must also occur literally in the longer canonical name.
                    attr = "body_nfc_tokens" if short.path == "exact" else "body_folded_tokens"
                    small, large = getattr(short.entry, attr), getattr(longer.entry, attr)
                    if (small and len(small) < len(large)
                            and any(large[i:i + len(small)] == small
                                    for i in range(len(large) - len(small) + 1))):
                        if (longer.path == "folded" and short.path == "exact"
                                and tokens is not None
                                and _has_conflicting_accents(longer, short, tokens)):
                            continue
                        removed.add(id(short))
                elif (longer.path in ("fuzzy", "compact", "telex", "vni", "abbreviation")
                      and longer.cost <= 2 and longer.score >= 10.0):
                    # Verified recovery may explain a contained name at this occurrence.
                    for attr in ("nfc_tokens", "body_nfc_tokens", "folded_tokens", "body_folded_tokens"):
                        small, large = getattr(short.entry, attr), getattr(longer.entry, attr)
                        if small and len(small) < len(large) and any(large[i:i + len(small)] == small
                                for i in range(len(large) - len(small) + 1)):
                            removed.add(id(short))
                            break
    return [c for c in candidates if id(c) not in removed]


def spans_overlap(c1: Candidate, c2: Candidate) -> bool:
    """Return True if character spans of two candidates overlap."""
    return max(c1.start, c2.start) < min(c1.end, c2.end)


def select_candidates(
    verified_candidates: list[Candidate],
    config: MatcherConfig,
    *,
    fully_covered: bool = False,
    tokens: Sequence["Token"] | None = None,
) -> tuple[dict[str, str | None], list[Candidate], dict[str, Any]]:
    """Jointly evaluate candidate combinations and return (result, retained_candidates, selection_trace).

    - result: Fresh dictionary with exact keys 'street', 'ward', 'province'.
    - retained_candidates: List of post-pruning Candidate objects evaluated in joint selection.
    - selection_trace: JSON-serializable dictionary with best_score, ambiguous_fields,
      pruned_fields, and rejection_reasons.
    """
    # Step 1: Supersede contained name fragments at the same occurrence
    post_supersede = supersede_contained_prefixes(
        [c for c in verified_candidates if c.score >= config.min_score],
        tokens=tokens,
    )

    # Step 2: Top-K Pruning per field
    by_field: dict[str, list[Candidate]] = {f: [] for f in FIELDS}
    for c in post_supersede:
        by_field[c.field].append(c)

    pruned_fields: list[str] = []
    retained_by_field: dict[str, list[Candidate]] = {}

    for f in FIELDS:
        cands_f = by_field[f]
        # Sort deterministically
        sorted_f = sorted(
            cands_f,
            key=lambda c: (-c.score, c.cost, c.start, c.end, c.entry.entry_id),
        )
        if (len(sorted_f) > config.top_k
                and (sorted_f[0].score > sorted_f[1].score + config.ambiguity_margin
                     or (fully_covered and all(c.label == sorted_f[0].label for c in sorted_f)))
                and not any(spans_overlap(sorted_f[0], other)
                            for field in FIELDS if field != f for other in by_field[field])):
            # With no cross-field conflicts the best occurrence dominates
            # weaker alternatives. Collapse repetitions only when there is
            # no unexplained text that could hide another interpretation.
            retained_by_field[f] = sorted_f[:1]
        elif len(sorted_f) > config.top_k:
            # Conservative pruning: null field before scoring to avoid retained
            # arbitrary candidates forcing decisions in other fields.
            pruned_fields.append(f)
            retained_by_field[f] = []
        else:
            retained_by_field[f] = sorted_f

    retained_candidates: list[Candidate] = []
    for f in FIELDS:
        retained_candidates.extend(retained_by_field[f])

    # Step 3: Enumerate compatible triples bounded by (K+1)^3
    choices: dict[str, list[Candidate | None]] = {
        f: list(retained_by_field[f]) + [None] for f in FIELDS
    }

    best_score: float = 0.0
    label_max_score: dict[str, dict[str | None, float]] = {f: {} for f in FIELDS}

    for cs in choices["street"]:
        for cw in choices["ward"]:
            if cs is not None and cw is not None and spans_overlap(cs, cw):
                continue
            for cp in choices["province"]:
                if cp is not None:
                    if cs is not None and spans_overlap(cs, cp):
                        continue
                    if cw is not None and spans_overlap(cw, cp):
                        continue

                # Compatible combination
                combo_score = (
                    (cs.score if cs else 0.0)
                    + (cw.score if cw else 0.0)
                    + (cp.score if cp else 0.0)
                )

                if combo_score > best_score:
                    best_score = combo_score

                # Aggregate max combo score achieved by each field label
                for f, cand in (("street", cs), ("ward", cw), ("province", cp)):
                    lbl = cand.label if cand is not None else None
                    prev_max = label_max_score[f].get(lbl, -1.0)
                    if combo_score > prev_max:
                        label_max_score[f][lbl] = combo_score

    # Step 4: Evaluate per-field ambiguity and acceptance
    threshold = best_score - config.ambiguity_margin
    ambiguous_fields: list[str] = []
    rejection_reasons: dict[str, str] = {}
    result: dict[str, str | None] = {"street": None, "ward": None, "province": None}

    for f in FIELDS:
        if f in pruned_fields:
            result[f] = None
            rejection_reasons[f] = "pruned"
            continue

        if not retained_by_field[f]:
            result[f] = None
            rejection_reasons[f] = "no_candidates"
            continue

        # Collect all labels achieving score within margin of best
        labels_in_margin = [
            lbl
            for lbl, max_s in label_max_score[f].items()
            if max_s >= threshold - 1e-9
        ]
        non_null_labels = [lbl for lbl in labels_in_margin if lbl is not None]
        has_null = None in labels_in_margin

        # Field emitted only if exactly one canonical label and no null in margin
        if not has_null and len(non_null_labels) == 1:
            winning_label = non_null_labels[0]
            # Verify candidate score meets min_score
            best_cand_score = max(
                (c.score for c in retained_by_field[f] if c.label == winning_label),
                default=0.0,
            )
            if best_cand_score >= config.min_score:
                result[f] = winning_label
            else:
                result[f] = None
                rejection_reasons[f] = "below_min_score"
        else:
            result[f] = None
            ambiguous_fields.append(f)
            rejection_reasons[f] = "ambiguous"

    selection_trace: dict[str, Any] = {
        "best_score": round(float(best_score), 4),
        "ambiguous_fields": sorted(ambiguous_fields),
        "pruned_fields": sorted(pruned_fields),
        "rejection_reasons": rejection_reasons,
    }

    return result, retained_candidates, selection_trace
