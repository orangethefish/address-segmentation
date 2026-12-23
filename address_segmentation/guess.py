"""Last resort for fields the strict matcher leaves empty.

Take the closest label to the text that no accepted label explains, unless that
text is a clean name after a marker: it is then outside the lists and stays None.
Accepted fields never change.
"""

from collections import Counter
from difflib import SequenceMatcher, get_close_matches

from address_segmentation.approximate import COMPONENT_SEPARATOR, name_start
from address_segmentation.normalize import HOUSE_PREFIXES, tokenize_label
from address_segmentation.retrieve import (
    MARKER_ENDINGS, MARKER_FIELD_BY_ENDING, conflicts_with_marker, find_preceding_marker, joined_markers,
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


def guess_names(catalog):
    """Names by their joined letters, and whole names in another shape: "T H Siêu", "Đ.Nai", "Cao Xanh" for "Xanh Cao"."""
    names, shapes = {f: {} for f in MARKER_ENDINGS}, {f: {} for f in MARKER_ENDINGS}
    for e in catalog.entries:
        words = e.body_folded_tokens
        names[e.field].setdefault("".join(words), []).append(("".join(e.body_nfc_tokens), e.canonical_label))
        if len(words) > 1:
            initials = "".join(w[0] for w in words)
            for key in {initials[:-1] + words[-1], " ".join(sorted(words)),
                        *([initials] if e.field != "province" else ())}:  # "Khu ĐT" is not Đồng Tháp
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
    first = name_start(tokens, 0, len(tokens))
    runs, parts = [[]], [[None, []]]  # unexplained words; the same cut at markers, with the field each marker names
    for i in range(first, len(tokens)):
        token = tokens[i]
        inside = any(start < token.end and token.start < end for start, end in accepted)
        if inside or (i > first and COMPONENT_SEPARATOR.search(address, tokens[i-1].end, token.start)):
            runs.append([])
            parts.append([None, []])
        if inside:
            continue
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
            if len(words) == 1 and words[0] in NAMELESS or len("".join(words)) < 3 - bool(skip):
                break
            hits = {f: labels[0] for f in GUESS_ORDER if result[f] is None
                    for key in ("".join(words), " ".join(sorted(words)))
                    if len(labels := shapes[f].get(key, ())) == 1}
            if len(hits) > 1:
                named = MARKER_FIELD_BY_ENDING.get(run[skip-1].folded) if skip else None
                hits = {f: label for f, label in hits.items() if f == named}
            if hits:
                result.update(hits)
                break

    known, guesses, budget = dict(result), [], MAX_COMPARISONS
    parts = [p for p in parts if "".join(w.folded for w in p[1]) not in NAMELESS
             and not all(w.folded in NAMELESS for w in p[1])]
    views = [(k, owner, words) for k, (owner, words) in enumerate(parts)]
    # "Phưiờng Mỹ Tho": also compare the text without a misspelt marker.
    views += [(k, MARKER_FIELD_BY_ENDING[marker[0]], words[1:]) for k, owner, words in views
              if owner is None and len(words) > 1 and (marker := get_close_matches(words[0].folded, FULL_MARKERS, 1))]
    for k, owner, words in views:
        text, accented = "".join(w.folded for w in words), "".join(w.nfc for w in words)
        if (owner and all(w.nfc in vocabulary for w in words)
                and not any(text in names[f] for f in GUESS_ORDER if result[f] is None)):
            continue  # clean words: a real name outside the lists, not a damaged one
        start = words[0].start
        leading = not COMPONENT_SEPARATOR.search(address, 0, start) and all(start < s for s, _ in accepted)
        usual = "street" if leading else "province" if words[-1].end == tokens[-1].end else "ward"
        # A lone word nearer to a marker than to every label is a damaged marker, not a name.
        bare = max(SequenceMatcher(None, text, m).ratio() for m in FULL_MARKERS) if owner is None and len(words) == 1 else 0
        for place, field in enumerate(GUESS_ORDER):
            stray = owner not in (None, field) and known.get(owner)  # "P. Đà Nẵng" once the ward is known
            if result[field] is not None or not (owner in (None, field) or stray) or len(names[field]) > budget:
                continue
            budget -= len(names[field])
            for name in get_close_matches(text, names[field], 4, GUESS_FLOOR[owner is not None]):
                score = SequenceMatcher(None, text, name).ratio()
                if score >= bare:
                    score += 0.001 * place - 0.02 * (field != usual) - STRAY * bool(stray)
                    for nfc, label in names[field][name]:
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
    comma = address.find(",")
    head = "".join(t.folded for t in tokens if t.end <= comma)
    if result["street"] is None and head in names["street"]:
        result["street"] = names["street"][head][0][1]
