"""Last resort for fields the strict matcher leaves empty.

Take the closest label to the text that no accepted label explains, unless that
text is a clean name after a marker: it is then outside the lists and stays None.
Accepted fields never change.
"""

from collections import Counter
from difflib import SequenceMatcher, get_close_matches
import re

from address_segmentation.approximate import COMPONENT_SEPARATOR, name_start, protected_tokens
from address_segmentation.normalize import HOUSE_NUMBER, HOUSE_PREFIXES, adjacent_swaps, tokenize_label
from address_segmentation.retrieve import (
    MARKER_ENDINGS, MARKER_FIELD_BY_ENDING, bounded_entries, conflicts_with_marker, find_preceding_marker, joined_markers,
)

GUESS_ORDER = ("street", "ward", "province")
GUESS_FLOOR = {True: 0.7, False: 0.75}  # lowest similarity with and without a marker
FULL_MARKERS = ("phuong", "duong", "tinh", "thanhpho")
# These name nothing by themselves: "Phường ,", "Số nhà", "None".
NAMELESS = frozenset(MARKER_FIELD_BY_ENDING) | HOUSE_PREFIXES | {
    "sonha", "thitran", "thixa", "quan", "q", "huyen", "h", "khupho", "todanpho", "thon",
    "none", "null", "nan", "n/a", "khong", "khongco", "khongro", "chuaro", "trong"}
STRAY = 0.2  # penalty for a marker whose own field is already filled
CITIES = {"hanoi", "hochiminh", "danang", "haiphong", "cantho", "hue"}  # a label may lack "Thành phố"
OTHER_NAMES = {"hochiminh": ("sg", "saigon", "hcmc"), "hue": ("tth", "tthue", "thuathienhue"), "hanoi": ("thudo",)}
COMMON = {"danang", "quangninh", "thainguyen", "laocai"}  # the usual reading of ĐN, QN, TN and LC
MAX_COMPARISONS = 3000  # names compared per address, so long lists stay inside the time limit
MAX_CLOSE_MATCHES = 64  # full similarity calculations after cheap length/count checks


def closest_names(text, names, floor, remaining):
    """Apply the same ranking as get_close_matches, with bounded full comparisons."""
    if len(text) > 64 or not remaining:
        return (), remaining
    matcher = SequenceMatcher(None, "", text)
    ranked = []
    for name in names:
        matcher.set_seq1(name)
        if matcher.real_quick_ratio() < floor or matcher.quick_ratio() < floor:
            continue
        if not remaining:
            # No reliable ranking of this field if the scan was incomplete.
            return (), 0
        remaining -= 1
        score = matcher.ratio()
        if score >= floor:
            ranked.append((score, name))
    return [name for _, name in sorted(ranked, reverse=True)[:4]], remaining


def numeric_shapes(words, catalog):
    """Abbreviate letters only. Keep every numeric group, including leading zeros."""
    digits = tuple(re.findall(r"\d+", " ".join(words)))
    compact = "".join(words)
    short = "".join(w if any(c.isdigit() for c in w) else w[0] for w in words)
    keys = {(compact, digits), (short, digits)}
    # A literal compact spelling can join groups across a dash (D3-5E).
    if len(digits) > 1:
        keys.add((compact, tuple(re.findall(r"\d+", compact))))
    if len(words) == 2 and words[1].startswith("0"):
        code, number = words[0], words[1].lstrip("0") or "0"
        if catalog.lookup_unpadded_code((code, number)):
            keys.add((code + number, (number,)))
    if len(words) == 1:
        # A letter swap in a street code retains its whole suffix (AN10 -> NA10).
        prefix = compact.rstrip("0123456789")
        if prefix.isalpha() and 2 <= len(prefix) <= 20 and len(prefix) < len(compact):
            keys.update((swap + compact[len(prefix):], digits) for swap in adjacent_swaps(prefix))
    return keys


def guess_names(catalog):
    """Names by their joined letters, and whole names in another shape: "T H Siêu", "Đ.Nai", "Cao Xanh" for "Xanh Cao"."""
    names, shapes = {f: {} for f in MARKER_ENDINGS}, {f: {} for f in MARKER_ENDINGS}
    for e in catalog.entries:
        words = e.body_folded_tokens
        numbers = protected_tokens(words)
        names[e.field].setdefault("".join(words), []).append(
            ("".join(e.body_nfc_tokens), e.canonical_label, numbers))
        if numbers:
            keys = numeric_shapes(words, catalog)
            # One damaged trailing letter can replace the end of a code
            # (ĐC 1z) or follow a complete code (B5z). Index both readings
            # together so a collision such as Số 9 / Số 94 stays unresolved.
            if e.field == "street" and any(c.isdigit() for c in words[-1]):
                for prefix in (words[-1][:-1], words[-1]):
                    key = ("suffix", words[:-1], prefix)
                    shapes["street"].setdefault(key, []).append(e.canonical_label)
        elif len(words) > 1:
            initials = "".join(w[0] for w in words)
            keys = {initials[:-1] + words[-1], " ".join(sorted(words))}
            if e.field != "province" or len(initials) >= 3:
                keys.add(initials)  # "Khu ĐT" is not Đồng Tháp
        else:
            continue
        for key in sorted(keys):
            shapes[e.field].setdefault(key, []).append(e.canonical_label)
    known = Counter(w for e in catalog.entries for w in {*e.body_nfc_tokens, *e.body_folded_tokens})
    return names, shapes, known, province_aliases([e for e in catalog.entries if e.field == "province"])


def province_aliases(entries):
    """Short province forms by their joined letters: hcm, tphcm, "TP. H.C.M", "thủ đô HN"; "tỉnh ĐN" is Đồng Nai."""
    ranked = {}
    for e in entries:
        name = "".join(e.body_folded_tokens)
        for short in ("".join(w[0] for w in e.body_folded_tokens), *OTHER_NAMES.get(name, ())):
            for marker in ("", "tp", "thanhpho", "thudo", "t", "tinh"):
                fits = not marker or (name in CITIES) == (marker not in ("t", "tinh"))
                rank = (not marker and short in OTHER_NAMES.get(name, ()), fits, name in COMMON, e.canonical_label)
                for key in (marker + short, marker + short + "city"):
                    ranked[key] = max(ranked.get(key, rank), rank)
    return {key: rank[-1] for key, rank in ranked.items() if len(key) > 1}


def trailing_province(address, tokens, accepted, aliases):
    """The province written short at the very end of the address, as (label, start, end)."""
    end = len(tokens)
    while end and tokens[end-1].folded in ("vn", "viet", "nam", "vietnam"):
        end -= 1
    for i in range(max(0, end - 5), end):
        start, stop, key = tokens[i].start, tokens[end-1].end, "".join(w.folded for w in tokens[i:end])
        if (key not in aliases or COMPONENT_SEPARATOR.search(address, start, stop)
                or any(a < stop and start < b for a, b in accepted)
                or conflicts_with_marker(tokens, i, "province", address)
                or i + 1 < end and MARKER_FIELD_BY_ENDING.get(tokens[i].folded) == "ward"):  # "P. T" is a ward
            continue
        before = tokens[i-1].end if i else 0
        # Two letters count only as a component of their own.
        if (len(key) > 2 or not i or COMPONENT_SEPARATOR.search(address, before, start)
                or any(b == before for _, b in accepted)):
            return aliases[key], start, stop
    return None


def guess_missing(address, tokens, result, retained, tables):
    names, shapes, vocabulary, aliases = tables
    accepted = [(c.start, c.end) for c in retained if result[c.field] == c.label]
    if result["province"] is None and (found := trailing_province(address, tokens, accepted, aliases)):
        result["province"] = found[0]
        accepted.append(found[1:])
    # A short final transposition needs two independent earlier matches.
    # A candidate such as Lào Cai can be a ward even if it tied for province.
    last = tokens[-1]
    if (result["province"] is None and len(last.folded) == 3 and last.folded.isalpha()
            and len(tokens) >= 3 and COMPONENT_SEPARATOR.search(address, tokens[-2].end, last.start)
            and all(end <= last.start for _, end in accepted)
            and last.folded not in names["province"]):
        matches = [label for key in adjacent_swaps(last.folded)
                   for _, label, _ in names["province"].get(key, ())]
        # The widest gap in either order contains a separator iff some
        # street / ward pair can anchor two separate components.
        starts, ends = {}, {}
        for c in retained:
            if c.field in ("street", "ward") and c.end <= last.start and result[c.field] in (None, c.label):
                starts[c.field] = max(starts.get(c.field, 0), c.start)
                ends[c.field] = min(ends.get(c.field, last.start), c.end)
        if len(matches) == 1 and len(ends) == 2 and (
                COMPONENT_SEPARATOR.search(address, ends["street"], starts["ward"])
                or COMPONENT_SEPARATOR.search(address, ends["ward"], starts["street"])):
            result["province"] = matches[0]
            accepted.append((last.start, last.end))
    first = name_start(tokens, 0, len(tokens))
    street_starts = {c.start for c in retained if c.field == "street" and c.label == result["street"]}
    runs, parts = [[]], [[None, []]]  # unexplained words; the same cut at markers, with the field each marker names
    for i in range(first, len(tokens)):
        token = tokens[i]
        inside = any(start < token.end and token.start < end for start, end in accepted)
        if inside or (i > first and COMPONENT_SEPARATOR.search(address, tokens[i-1].end, token.start)):
            runs.append([])
            parts.append([None, []])
        if inside:
            continue
        # In "tp. hcm 12 Âu Cơ" the house number belongs with the
        # recognized street, outside the preceding abbreviation.
        if not (i + 1 < len(tokens) and tokens[i+1].start in street_starts
                and address[token.end:tokens[i+1].start].isspace() and HOUSE_NUMBER.fullmatch(token.folded)):
            runs[-1].append(token)
        if i and all(conflicts_with_marker(tokens, i, f, address) for f in GUESS_ORDER):
            found = [("", tokens[i - 1 - (tokens[i-1].folded == "xa")].start, token)]  # a district is none of the three
        else:
            found = [(f, marker[0], token) for f in GUESS_ORDER
                     if (marker := find_preceding_marker(tokens, i, f, address))
                     and not any(start <= marker[0] < end for start, end in accepted)]  # Dương in Bình Dương
            found += [(m.field, m.start, m.body) for m in joined_markers(tokens, i, address)
                      if m.exact and m.body.text[0].isupper() and not token.text.isupper()]  # PHẠM is not P + HẠM
        if found:
            field, start, token = found[0]
            parts[-1][1] = [w for w in parts[-1][1] if w.start < start]
            parts.append([field, [token]])
        else:
            parts[-1][1].append(token)

    for run in runs:
        for skip in range(min(3, len(run))):
            if skip and (run[skip-1].folded not in NAMELESS or run[skip-1].folded in ("quan", "q", "huyen", "h")):
                break
            words = [w.folded for w in run[skip:]]
            joined = "".join(words)
            if len(words) == 1 and joined in NAMELESS:
                break
            digits = tuple(re.findall(r"\d+", " ".join(words)))
            if len(joined) < 3 - bool(skip or digits):
                break
            keys = ((joined, digits),) if digits else (joined, " ".join(sorted(words)))
            hits = {f: labels[0] for f in GUESS_ORDER if result[f] is None
                    for key in keys
                    if len(labels := shapes[f].get(key, ())) == 1}
            if (not hits and result["street"] is None and result["ward"] and result["province"]
                    and joined[-1].isalpha() and joined not in names["street"]):
                key = ("suffix", tuple(words[:-1]), words[-1][:-1])
                labels = shapes["street"].get(key, ())
                if len(labels) == 1:
                    hits["street"] = labels[0]
            named = MARKER_FIELD_BY_ENDING.get(run[skip-1].folded) if skip else None
            if len(hits) > 1 or named:
                hits = {f: label for f, label in hits.items() if f == named}
            if hits:
                result.update(hits)
                break

    known, guesses, budget = dict(result), [], MAX_COMPARISONS
    parts = [p for p in parts if "".join(w.folded for w in p[1]) not in NAMELESS
             and not all(w.folded in NAMELESS for w in p[1])]
    remaining = MAX_CLOSE_MATCHES
    # Too many unrelated fragments for a useful similarity guess.
    views = [(k, owner, words) for k, (owner, words) in enumerate(parts)] if len(parts) <= 6 else []
    # "Phưiờng Mỹ Tho": also compare the text without a misspelt marker.
    views += [(k, MARKER_FIELD_BY_ENDING[marker[0]], words[1:]) for k, owner, words in views
              if owner is None and len(words) > 1 and (marker := get_close_matches(words[0].folded, FULL_MARKERS, 1))]
    first_separator = COMPONENT_SEPARATOR.search(address)
    for k, owner, words in views:
        text, accented = "".join(w.folded for w in words), "".join(w.nfc for w in words)
        numbers = protected_tokens(w.folded for w in words)
        if (owner and all(w.nfc in vocabulary for w in words)
                and not any(text in names[f] for f in GUESS_ORDER if result[f] is None)):
            continue  # clean words: a real name outside the lists, not a damaged one
        start = words[0].start
        leading = (not first_separator or start <= first_separator.start()) and all(start < s for s, _ in accepted)
        usual = "street" if leading else "province" if words[-1].end == tokens[-1].end else "ward"
        # A lone word nearer to a marker than to every label is a damaged marker, not a name.
        bare = max(SequenceMatcher(None, text, m).ratio() for m in FULL_MARKERS) if owner is None and len(words) == 1 else 0
        for place, field in enumerate(GUESS_ORDER):
            # A city before a separately identified province can be a legacy
            # district. Its TP marker is not evidence for a missing ward.
            stray = owner not in (None, field, "province") and known.get(owner)
            if result[field] is not None or not (owner in (None, field) or stray) or len(names[field]) > budget:
                continue
            budget -= len(names[field])
            matches, remaining = closest_names(text, names[field], GUESS_FLOOR[owner is not None], remaining)
            for name in matches:
                score = SequenceMatcher(None, text, name).ratio()
                if score >= bare:
                    score += 0.001 * place - 0.02 * (field != usual) - STRAY * bool(stray)
                    for nfc, label, target_numbers in bounded_entries(names[field][name]):
                        # Generic similarity must not undo the strict numeric
                        # checks (e.g. ĐCD 50 vs ĐCD 05, Số 96 vs Số 6).
                        if numbers != target_numbers:
                            continue
                        same = SequenceMatcher(None, accented, nfc).ratio()
                        if text == accented or same >= GUESS_FLOOR[owner is not None] - 0.05:
                            # "Dinh Cong Trang": between equals, Công is a more usual word than Cõng.
                            usual_words = sum(vocabulary[w] for w in tokenize_label(label)[0])
                            guesses.append((score + 0.2 * same, usual_words, field, k, label))
    used = set()
    for *_, field, k, label in sorted(guesses, reverse=True):
        if result[field] is None and k not in used:
            result[field] = label
            used.add(k)
    # "Số 8, Phường …" has no house number: the first component is itself a listed street.
    if result["street"] is None and (comma := address.find(",")) >= 0:
        head = [t.folded for t in tokens if t.end <= comma]
        for _, label, numbers in names["street"].get("".join(head), ()):
            if numbers == protected_tokens(head):
                result["street"] = label
                break
