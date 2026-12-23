"""Exact and folded token-window candidate retrieval with prefix-body recognition.

# Retrieval Architecture (Stage C)

This module scans normalized token sequences across bounded token windows:
1. Complete exact and folded matching against full canonical catalog entries.
2. Field-specific prefix-body matching (e.g., 'Phường Bến Thành' matched via 'Bến Thành').
3. Administrative marker detection ('Đường', 'Phường', 'P.', 'Thành phố', 'TP.', 'Tỉnh', etc.)
   immediately preceding candidate bodies.
4. Deduplication by (entry ID, start, end) character offsets, strictly preferring exact accented
   matches over accent-folded alternatives.
5. Strict containment: candidates cannot claim administrative prefixes from unrelated spans
   or across major punctuation boundaries.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from address_segmentation.model import Candidate, MatcherConfig
from address_segmentation.normalize import HOUSE_NUMBER, MAX_RECOVERY_TOKENS, Token, fold_accents, is_combining_mark, normalize_nfc
from address_segmentation.verify import thresholded_osa_distance

if TYPE_CHECKING:
    from address_segmentation.catalog import Catalog, CatalogEntry

FULL_EXACT_SCORE: float = 120.0
BODY_EXACT_WITH_MARKER_SCORE: float = 115.0
BARE_EXACT_SCORE: float = 100.0

FULL_FOLDED_SCORE: float = 70.0
BODY_FOLDED_WITH_MARKER_SCORE: float = 65.0
BARE_FOLDED_SCORE: float = 50.0

MARKER_KINDS = {
    "phuong": "phuong", "phg": "phuong", "p": "phuong", "xa": "xa", "x": "xa",
    "thi": "thi_tran", "tt": "thi_tran",
    "dac": "dac_khu", "dk": "dac_khu",
    "thanh": "thanh_pho", "thanhpho": "thanh_pho", "tp": "thanh_pho", "tinh": "tinh", "t": "tinh",
    "duong": "duong", "d": "duong", "pho": "duong", "dg": "duong",
    "dl": "duong", "ql": "duong", "kdc": "duong",
}

MARKER_ENDINGS = {
    "ward": frozenset(("phuong", "phg", "p", "xa", "x", "tt", "tran", "khu", "dk")),
    "province": frozenset(("pho", "thanhpho", "tp", "tinh", "t")),
    "street": frozenset(("duong", "d", "pho", "dg", "dl", "ql", "kdc")),
}
MARKER_FIELD_BY_ENDING = {
    ending: field for field, endings in MARKER_ENDINGS.items() for ending in endings
}

ALLEY_CONTEXT_PREFIXES = frozenset(("hem", "kiet", "ngo", "ngach", "so"))

# Indexed by the folded initial of the marker's final syllable.
JOINED_MARKER_PATTERNS = {
    "p": (("ward", "", "phường", "phuong"), ("province", "thành", "phố", "pho"),
          ("ward", "", "p", "p")),
    "x": (("ward", "", "xã", "xa"), ("ward", "", "x", "x")),
    "t": (("province", "", "thànhphố", "thanhpho"), ("ward", "thị", "trấn", "tran"),
          ("province", "", "tỉnh", "tinh"),
          ("province", "", "tp", "tp"), ("ward", "", "tt", "tt"),
          ("province", "", "t", "t")),
    "d": (("street", "", "đường", "duong"), ("ward", "", "đk", "dk"), ("street", "", "đ", "d")),
    "k": (("ward", "đặc", "khu", "khu"),),
}


@dataclass(frozen=True, slots=True)
class JoinedMarker:
    field: str
    word: str
    start: int
    body: Token
    exact: bool
    nfc: tuple[str, ...]
    folded: tuple[str, ...]


def joined_markers(tokens: list[Token], index: int, address: str, *, catalog: "Catalog | None" = None):
    """Yield alternative splits of a token, keeping its literal view available."""
    token = tokens[index]
    if not token.folded:
        return
    if token.folded in MARKER_FIELD_BY_ENDING:
        # Allow a single-letter join only when the suffix itself looks
        # like a capitalized dictionary word, e.g. P + Hương.
        if not (catalog and len(token.text) > 2 and token.text[1:].istitle()
                and catalog.window_lengths(token.folded[1:])):
            return
    recovery_markers = {}
    for field, head, tail, folded_tail in JOINED_MARKER_PATTERNS.get(token.folded[0], ()):
        if len(token.folded) <= len(folded_tail) or not token.folded.startswith(folded_tail):
            continue
        if catalog is not None:
            suffix_folded = token.folded[len(folded_tail):]
            if not (catalog.window_lengths(suffix_folded)
                    or catalog.lookup_body_initials(suffix_folded)
                    or (field == "street" and "/" in suffix_folded)
                    or catalog.abbreviation_lengths(suffix_folded[:1])):
                continue
        start = token.start
        nfc_head, folded_head = (), ()
        if head:
            if index == 0:
                continue
            previous = tokens[index - 1]
            delimiter = address[previous.end:token.start]
            if (previous.folded != fold_accents(head)
                    or "\n" in delimiter or not is_valid_marker_delimiter(delimiter)):
                continue
            start = previous.start
            nfc_head, folded_head = (previous.nfc,), (previous.folded,)

        # The folded Vietnamese marker has one base character per letter.
        # Count in the original token so decomposed accents retain their offsets.
        cut = 0
        for _ in folded_tail:
            cut += 1
            while cut < len(token.text) and is_combining_mark(token.text[cut]):
                cut += 1
            if cut == len(token.text):
                break
        prefix, suffix = token.text[:cut], token.text[cut:]
        # Require a capitalized suffix before recovering one-letter joins.
        # Exact lookup can support case-insensitive splits.
        if not suffix or not suffix[0].isalnum():
            continue
        allows_recovery = len(folded_tail) > 1 or (
            suffix[0].isupper()
        )
        if (catalog is None and not allows_recovery) or fold_accents(prefix) != folded_tail:
            continue
        nfc = normalize_nfc(suffix).casefold()
        body = Token(suffix, nfc, fold_accents(nfc), token.start + cut, token.end)
        prefix_nfc = normalize_nfc(prefix).casefold()
        marker_nfc = (*nfc_head, prefix_nfc)
        marker_folded = (*folded_head, folded_tail)
        exact = (not head or nfc_head == (head,)) and (
            prefix_nfc == tail or (tail == "đ" and prefix_nfc == "d")
        )
        marker = JoinedMarker(field, marker_folded[0], start, body, exact, marker_nfc, marker_folded)
        if catalog is not None:
            yield marker
        else:
            # For recovery, prefer exact marker spelling and then greater
            # coverage. For example, X + An has stronger spelling evidence
            # than the accent-folded Xa + n split.
            key = (start, field)
            previous = recovery_markers.get(key)
            if previous is None or (marker.exact, body.start) > (previous.exact, previous.body.start):
                recovery_markers[key] = marker
    yield from recovery_markers.values()


def bounded_entries(entries):
    """Do not expand very common initials or a large spelling collision.

    Selection compares overlapping candidates in pairs. Drop the whole bucket
    rather than letting an arbitrary prefix of it create a unique winner.
    Literal and accent-folded lookups have independent buckets.
    """
    return entries if len(entries) <= 32 else ()


def numeric_continuation(tokens, end_index, address):
    """Keep numeric groups together within a component, including 05-2 and 05.2."""
    if end_index >= len(tokens) or not tokens[end_index].folded.isdigit():
        return False
    gap = address[tokens[end_index - 1].end:tokens[end_index].start]
    return "\n" not in gap and (gap.isspace() or gap.strip() in ("-", ".", "–", "—"))


def month_aliases(catalog, body, start):
    if (body.folded.count("/") != 1 or not body.folded.replace("/", "").isdigit()
            or catalog.lookup_body_folded((body.folded,))):
        return
    day, month = body.folded.split("/")
    for entry in bounded_entries(catalog.lookup_body_folded((day, "thang", month))):
        if entry.field == "street":
            yield Candidate(entry, start, body.end, "abbreviation", score=55.0,
                            context_marker=True, reasons=("month_abbreviation",))


def _retrieve_joined(tokens, catalog, address, literal_candidates):
    literal_scores = {}
    for candidate in literal_candidates:
        key = (candidate.start, candidate.end, candidate.path)
        literal_scores[key] = max(candidate.score, literal_scores.get(key, 0.0))

    for index in range(len(tokens)):
        if tokens[index].folded[:1] not in JOINED_MARKER_PATTERNS:
            continue
        for marker in joined_markers(tokens, index, address, catalog=catalog):
            if (marker.field == "street" and "/" in marker.body.folded
                    and not numeric_continuation(tokens, index + 1, address)):
                yield from month_aliases(catalog, marker.body, marker.start)
            for entry in bounded_entries(catalog.lookup_body_initials(marker.body.folded)):
                if (entry.field == marker.field and accepts_marker(entry, marker.word)
                        and marker.body.text.isupper()
                        # Keep the number attached to street codes. Reading
                        # ĐDC as Đ + DC would discard the 05 in "ĐDC 05".
                        and not (entry.field == "street" and numeric_continuation(tokens, index + 1, address))
                        and tokens[index].folded != "tth"):  # Thừa Thiên Huế, not T. Thanh Hóa
                    yield Candidate(entry, marker.start, marker.body.end, "abbreviation",
                                    score=45.0, context_marker=True,
                                    reasons=("joined_marker", "body_initials"))
            for length in catalog.window_lengths(marker.body.folded):
                end_index = index + length
                if end_index > len(tokens):
                    continue
                window = [marker.body, *tokens[index + 1:end_index]]
                if any(any(c in address[left.end:right.start] for c in ",;\n")
                       for left, right in zip(window, window[1:])):
                    continue
                end = window[-1].end
                if (window[-1].folded[-1:].isdigit()
                        and numeric_continuation(tokens, end_index, address)):
                    continue
                nfc = tuple(t.nfc for t in window)
                folded = tuple(t.folded for t in window)
                exact_ids = {entry.entry_id for entry in catalog.lookup_body_exact(nfc)}
                for entry in bounded_entries(catalog.lookup_body_folded(folded)):
                    if entry.field != marker.field or not accepts_marker(entry, marker.word):
                        continue
                    exact_body = entry.entry_id in exact_ids
                    full = entry.has_prefix and marker.folded == entry.folded_tokens[:len(entry.prefix_tokens)]
                    if full:
                        exact = exact_body and marker.nfc == entry.prefix_tokens
                    else:
                        exact = exact_body and (marker.exact or not entry.has_prefix)
                    path = "exact" if exact else "folded"
                    if full:
                        score = (FULL_EXACT_SCORE if exact else FULL_FOLDED_SCORE) + 5.0
                    elif exact:
                        score = BODY_EXACT_WITH_MARKER_SCORE if entry.has_prefix else FULL_EXACT_SCORE
                    else:
                        score = BODY_FOLDED_WITH_MARKER_SCORE if entry.has_prefix else FULL_FOLDED_SCORE
                    # Equal-quality literal evidence remains viable at the same
                    # occurrence. A joined interpretation gets no free advantage.
                    literal_score = literal_scores.get((marker.start, end, path))
                    if literal_score is not None:
                        score = min(score, literal_score)
                    if literal_candidates:
                        start_index = index if marker.start == tokens[index].start else index - 1
                        for field in MARKER_ENDINGS:
                            preceding = find_preceding_marker(tokens, start_index, field, address)
                            if preceding and (preceding[0], end, path) in literal_scores:
                                score = min(score, BARE_EXACT_SCORE if exact else BARE_FOLDED_SCORE)
                                break
                    yield Candidate(entry, marker.start, end, path, score=score,
                                    context_marker=True, reasons=("joined_marker", "marker"))


def accepts_marker(entry: "CatalogEntry", marker_word: str | None) -> bool:
    """A typed marker cannot support a different canonical administrative type.

    Bare canonical labels have no type to contradict. Both arguments use folded
    tokens, so accented, accentless and abbreviated markers share the same rule.
    """
    if marker_word is None or not entry.has_prefix:
        return True
    marker_kind = MARKER_KINDS.get(marker_word)
    entry_kind = MARKER_KINDS.get(entry.folded_tokens[0])
    if marker_kind == entry_kind:
        return True
    # Huế transitioned from Tỉnh to Thành phố in 2025.
    return (
        entry.field == "province"
        and marker_kind == "tinh"
        and entry_kind == "thanh_pho"
        and entry.body_folded_tokens == ("hue",)
    )


def is_valid_marker_delimiter(sep: str) -> bool:
    """Return True if separation between marker and body is whitespace, dots, colons, or hyphens."""
    return "\n" not in sep and all(c.isspace() or c in ".:-" for c in sep)


def is_city_word(word: str) -> bool:
    """Thành, or Thành with one slip: hành, Thnàh, Thàng."""
    return len(word) > 3 and word.isalpha() and thresholded_osa_distance(word, "thanh", 1) <= 1


def find_preceding_marker(
    tokens: list[Token],
    body_start_idx: int,
    field: str,
    address: str,
) -> tuple[int, bool] | None:
    """Check if token(s) immediately preceding body_start_idx form an administrative marker.

    Returns (marker_start_char_offset, is_exact) or None.
    """
    if body_start_idx < 1:
        return None

    prev_tok = tokens[body_start_idx - 1]
    if prev_tok.folded not in MARKER_ENDINGS[field]:
        return None
    sep = address[prev_tok.end : tokens[body_start_idx].start]
    if not is_valid_marker_delimiter(sep):
        return None

    # Check 2-token administrative markers first
    if body_start_idx >= 2:
        tok2 = tokens[body_start_idx - 2]
        sep2 = address[tok2.end : prev_tok.start]
        if is_valid_marker_delimiter(sep2):
            if (field == "street" and prev_tok.folded == "pho"
                    and (tok2.folded in ("khu", "dan") or is_city_word(tok2.folded))):
                return None
            if field == "ward":
                pair_nfc = (tok2.nfc, prev_tok.nfc)
                if pair_nfc in (("thị", "trấn"), ("đặc", "khu")):
                    return (tok2.start, True)
                pair_folded = (tok2.folded, prev_tok.folded)
                if pair_folded in (("thi", "tran"), ("dac", "khu")):
                    return (tok2.start, False)
            elif field == "province":
                pair_nfc = (tok2.nfc, prev_tok.nfc)
                if pair_nfc == ("thành", "phố"):
                    return (tok2.start, True)
                pair_folded = (tok2.folded, prev_tok.folded)
                if pair_folded[1] == "pho" and is_city_word(pair_folded[0]):
                    return (tok2.start, False)

    # Check 1-token administrative markers
    if field == "ward":
        if prev_tok.nfc in ("phường", "xã", "phg", "p", "x", "tt", "đk", "dk"):
            return (prev_tok.start, True)
        if prev_tok.folded in ("phuong", "xa"):
            return (prev_tok.start, False)
    elif field == "province":
        if prev_tok.nfc in ("tỉnh", "thànhphố", "tp", "t"):
            return (prev_tok.start, True)
        if prev_tok.folded in ("tinh", "thanhpho"):
            return (prev_tok.start, False)
    elif field == "street":
        if prev_tok.nfc in ("đường", "đ", "d", "phố", "đg", "dg", "đl", "dl", "ql", "kdc"):
            return (prev_tok.start, True)
        if prev_tok.folded in ("duong", "pho"):
            return (prev_tok.start, False)

    return None


def conflicts_with_marker(tokens, index, field, address):
    """A marker owns the following name, even when that name is unlisted."""
    if index > 0 and is_valid_marker_delimiter(address[tokens[index - 1].end:tokens[index].start]):
        if tokens[index - 1].folded in ("quan", "q", "huyen", "h", "tx"):
            return True
        if index >= 2 and tuple(t.folded for t in tokens[index - 2:index]) == ("thi", "xa"):
            return True
    return any(other != field and find_preceding_marker(tokens, index, other, address)
               for other in MARKER_ENDINGS)


def follows_house_number(tokens, i, address):
    """Recognize both '74/59Số 2' and '74/59 B Số 2' without crossing fields."""
    if i < 1:
        return False
    previous = tokens[i-1]
    gap = address[previous.end:tokens[i].start]
    if "\n" in gap or (gap and not gap.isspace()):
        return False
    if len(previous.text) == 1 and previous.text.isupper() and i >= 2:
        suffix_gap = address[tokens[i-2].end:previous.start]
        if "\n" in suffix_gap or not suffix_gap.isspace():
            return False
        previous = tokens[i-2]
    return bool(HOUSE_NUMBER.fullmatch(previous.folded))


def follows_leading_house_or_alley(tokens: list[Token], i: int, address: str) -> bool:
    """Return True when tokens[i] immediately follows a leading house/alley number in the first component."""
    if i < 1 or any(c in address[:tokens[i].start] for c in ",;\n"):
        return False
    if not follows_house_number(tokens, i, address):
        return False
    num_idx = i - 1
    if len(tokens[num_idx].text) == 1 and tokens[num_idx].text.isupper() and i >= 2:
        num_idx = i - 2
    if num_idx == 0:
        return True
    if num_idx == 1:
        return (
            tokens[0].folded in ALLEY_CONTEXT_PREFIXES
            and is_valid_marker_delimiter(address[tokens[0].end:tokens[1].start])
        )
    if num_idx == 2:
        return (
            tokens[0].folded == "so"
            and tokens[1].folded == "nha"
            and is_valid_marker_delimiter(address[tokens[0].end:tokens[1].start])
            and is_valid_marker_delimiter(address[tokens[1].end:tokens[2].start])
        )
    return False


def retrieve_candidates(
    tokens: list[Token],
    catalog: "Catalog",
    config: MatcherConfig,
    address: str,
) -> list[Candidate]:
    """Retrieve all exact and folded window candidates from input tokens.

    Deduplicates candidates on (entry ID, start, end) preferring exact path.
    """
    num_tokens = len(tokens)
    if num_tokens == 0 or catalog.max_tokens == 0:
        return []

    raw_candidates: list[Candidate] = []
    tokens_by_start = {t.start: t for t in tokens}
    token_indices = {t.start: index for index, t in enumerate(tokens)}

    # Bounded token-window scanning
    for i, token in enumerate(tokens):
        if "/" in token.folded:
            # A date-like spelling is meaningful only with an explicit street
            # marker. A literal 3/2 takes precedence over a 3 Tháng 2 alias.
            marker = find_preceding_marker(tokens, i, "street", address)
            if marker and not numeric_continuation(tokens, i+1, address):
                raw_candidates.extend(month_aliases(catalog, token, marker[0]))
        elif (token.folded.isdigit() and i + 1 < num_tokens
              and tokens[i + 1].folded.isdigit()
              and not numeric_continuation(tokens, i + 2, address)):
            # Hyphenated day-month streets like "Đường 3-2" matching canonical "3/2" (or "3 Tháng 2").
            next_tok = tokens[i + 1]
            dash_gap = address[token.end:next_tok.start]
            if ("\n" not in dash_gap and dash_gap.strip() in ("-", "–", "—")
                    and (i == 0 or not (tokens[i - 1].folded[-1:].isdigit()
                                        and address[tokens[i - 1].end:token.start].strip() in ("-", "–", "—", ".")))
                    and not conflicts_with_marker(tokens, i, "street", address)):
                marker = find_preceding_marker(tokens, i, "street", address)
                at_comp_end = (
                    i + 2 == num_tokens
                    or any(c in address[next_tok.end:tokens[i + 2].start] for c in ",;\n")
                )
                if marker is not None or (follows_house_number(tokens, i, address) and at_comp_end):
                    slash_key = (f"{token.folded}/{next_tok.folded}",)
                    matched_slash = False
                    for entry in bounded_entries(catalog.lookup_body_exact(slash_key)):
                        if entry.field != "street":
                            continue
                        if marker is not None and not accepts_marker(entry, tokens_by_start[marker[0]].folded):
                            continue
                        matched_slash = True
                        raw_candidates.append(Candidate(
                            entry=entry,
                            start=marker[0] if marker else token.start,
                            end=next_tok.end,
                            path="abbreviation",
                            score=55.0 if marker else 40.0,
                            context_marker=marker is not None,
                            reasons=("hyphen_slash_alias",),
                        ))
                    if not matched_slash and marker is not None:
                        for entry in bounded_entries(catalog.lookup_body_folded((token.folded, "thang", next_tok.folded))):
                            if entry.field == "street" and accepts_marker(entry, tokens_by_start[marker[0]].folded):
                                raw_candidates.append(Candidate(
                                    entry=entry,
                                    start=marker[0],
                                    end=next_tok.end,
                                    path="abbreviation",
                                    score=55.0,
                                    context_marker=True,
                                    reasons=("hyphen_slash_alias", "month_abbreviation"),
                                ))
        for length in catalog.window_lengths(token.folded):
            if i + length > num_tokens:
                continue
            window = tokens[i : i + length]
            if any(any(c in address[left.end:right.start] for c in ",;\n")
                   for left, right in zip(window, window[1:])):
                continue  # A component cannot straddle explicit address separators.
            body_start_char = window[0].start
            body_end_char = window[-1].end
            window_nfc = tuple(t.nfc for t in window)
            window_folded = tuple(t.folded for t in window)
            if (length == 1 and window[0].text.isupper()
                    and window_nfc[0].replace("đ", "d") == window_folded[0]):
                # Initials need explicit casing evidence, just like body initials.
                # Lowercase name fragments (e.g. "na") are ordinary words.
                marker_info = find_preceding_marker(tokens, i, "province", address)
                suppress_bare_initial = False
                if marker_info is None and len(window_folded[0]) == 2:
                    if (i > 0 and tokens[i - 1].folded == "khu"
                            and not any(c in address[tokens[i - 1].end:body_start_char] for c in ",;\n")):
                        suppress_bare_initial = True
                    elif (window_folded[0] == "dt" and i + 1 < num_tokens and tokens[i + 1].folded.isdigit()
                          and len(tokens[i + 1].folded) >= 7
                          and not any(c in address[body_end_char:tokens[i + 1].start] for c in ",;\n")):
                        suppress_bare_initial = True
                if not suppress_bare_initial:
                    for entry in bounded_entries(catalog.lookup_province_initials(window_folded[0])):
                        if conflicts_with_marker(tokens, i, entry.field, address):
                            continue
                        marker_word = tokens_by_start[marker_info[0]].folded if marker_info else None
                        if not accepts_marker(entry, marker_word):
                            continue
                        raw_candidates.append(Candidate(
                            entry=entry, start=marker_info[0] if marker_info else body_start_char,
                            end=body_end_char, path="folded",
                            score=60.0 if marker_info else 30.0,
                            context_marker=marker_info is not None, reasons=("province_initials",),
                        ))
            if window[-1].folded[-1:].isdigit() and numeric_continuation(tokens, i + length, address):
                # A detached postal code can follow a complete, marked street.
                # Never consume a short continuation or guess the name itself.
                extra = tokens[i + length]
                if not (length >= 2 and len(extra.text) in (5, 6)
                        and address[body_end_char:extra.start].isspace()
                        and i + length + 1 < num_tokens
                        and "," in address[extra.end:tokens[i + length + 1].start]
                        and find_preceding_marker(tokens, i, "street", address)
                        and any(e.field == "street" for e in catalog.lookup_exact(window_nfc))):
                    continue

            # "Số 4A" and "B5" are also literal street labels. When a
            # house/lot prefix introduces them before another name, leave
            # that name for retrieval. Keep "Đường Số 4A" and "21 Số 4A".
            if (i + length < num_tokens and tokens[i+length].text[0].isalpha()
                    and not any(c in address[body_end_char:tokens[i+length].start] for c in ",;\n")
                    and ((length == 2 and token.folded == "so"
                          and HOUSE_NUMBER.fullmatch(window_folded[1])
                          and not follows_house_number(tokens, i, address)
                          and not find_preceding_marker(tokens, i, "street", address))
                         or (length == 1 and i and tokens[i-1].folded == "lo"
                             and token.folded[1:].isdigit()
                             and is_valid_marker_delimiter(address[tokens[i-1].end:token.start])))):
                continue

            # Only a unique street code may recover omitted leading zeros.
            # Do this after the numeric-continuation guard, without changing
            # any number in the input seen by the other matching paths.
            if (length == 2 and window_folded[1].isdecimal()
                    and window_nfc[0].replace("đ", "d") == window_folded[0]
                    and is_valid_marker_delimiter(address[token.end:window[1].start])):
                for entry in catalog.lookup_unpadded_code(window_folded):
                    if (i + 2 < num_tokens and tokens[i+2].folded[0].isdigit()
                            and not any(c in address[body_end_char:tokens[i+2].start] for c in ",;\n")):
                        continue  # Keep 5-2 and 5.2 distinct from 05.
                    if conflicts_with_marker(tokens, i, "street", address):
                        continue
                    marker = find_preceding_marker(tokens, i, "street", address)
                    raw_candidates.append(Candidate(
                        entry, marker[0] if marker else body_start_char, body_end_char,
                        "abbreviation", score=55.0 if marker else 40.0,
                        context_marker=marker is not None, reasons=("unpadded_code",)))

            # --- 1. Full matches ---
            exact_full = bounded_entries(catalog.lookup_exact(window_nfc))
            if not exact_full and length >= 3 and "đ" in window_nfc[1:-1]:
                # Expand an internal Đ. only if the entire name, including
                # the alley and its number, occurs literally in the catalog.
                pos = window_nfc.index("đ", 1)
                if address.startswith(".", window[pos].end):
                    expanded = window_nfc[:pos] + ("đường",) + window_nfc[pos+1:]
                    for entry in bounded_entries(catalog.lookup_exact(expanded)):
                        if entry.field == "street" and not conflicts_with_marker(tokens, i, entry.field, address):
                            raw_candidates.append(Candidate(
                                entry, body_start_char, body_end_char, "abbreviation", score=55.0,
                                context_marker=True, reasons=("embedded_marker",)))
            exact_full_ids = set()
            for entry in exact_full:
                if conflicts_with_marker(tokens, i, entry.field, address):
                    continue
                exact_full_ids.add(entry.entry_id)
                # Check preceding marker if entry does not have prefix in canonical label
                has_marker = entry.has_prefix
                cand_start = body_start_char
                if not has_marker:
                    marker_info = find_preceding_marker(tokens, i, entry.field, address)
                    if marker_info is not None:
                        has_marker = True
                        cand_start = marker_info[0]

                numeric_street_after_house = (
                    entry.field == "street" and window_folded[0] == "so"
                    and follows_house_number(tokens, i, address)
                    and (i + length == num_tokens or any(
                        c in address[body_end_char:tokens[i + length].start] for c in ",;\n"))
                )
                if (not has_marker and not numeric_street_after_house
                        and all(t == "so" or t.replace("/", "").isdigit() for t in window_folded)):
                    continue
                score = (FULL_EXACT_SCORE if has_marker else BARE_EXACT_SCORE) + (5.0 if entry.has_prefix else 0.0)
                reasons = ("exact_full",) + (("marker",) if has_marker else ())
                raw_candidates.append(
                    Candidate(
                        entry=entry,
                        start=cand_start,
                        end=body_end_char,
                        path="exact",
                        cost=0,
                        score=score,
                        context_marker=has_marker,
                        reasons=reasons,
                    )
                )

            folded_full = bounded_entries(catalog.lookup_folded(window_folded))
            for entry in folded_full:
                if conflicts_with_marker(tokens, i, entry.field, address):
                    continue
                if entry.entry_id in exact_full_ids:
                    continue
                has_marker = entry.has_prefix
                cand_start = body_start_char
                if not has_marker:
                    marker_info = find_preceding_marker(tokens, i, entry.field, address)
                    if marker_info is not None:
                        has_marker = True
                        cand_start = marker_info[0]

                numeric_street_after_house = (
                    entry.field == "street" and window_folded[0] == "so"
                    and follows_house_number(tokens, i, address)
                    and (i + length == num_tokens or any(
                        c in address[body_end_char:tokens[i + length].start] for c in ",;\n"))
                )
                if (not has_marker and not numeric_street_after_house
                        and all(t == "so" or t.replace("/", "").isdigit() for t in window_folded)):
                    continue
                score = (FULL_FOLDED_SCORE if has_marker else BARE_FOLDED_SCORE) + (5.0 if entry.has_prefix else 0.0)
                reasons = ("folded_full",) + (("marker",) if has_marker else ())
                raw_candidates.append(
                    Candidate(
                        entry=entry,
                        start=cand_start,
                        end=body_end_char,
                        path="folded",
                        cost=0,
                        score=score,
                        context_marker=has_marker,
                        reasons=reasons,
                    )
                )

            # --- 2. Body matches for entries with canonical prefixes ---
            exact_body = bounded_entries(catalog.lookup_body_exact(window_nfc))
            exact_body_ids = set()
            for entry in exact_body:
                if conflicts_with_marker(tokens, i, entry.field, address):
                    continue
                if not entry.has_prefix:
                    # Entries without prefix were already handled as full matches
                    continue
                exact_body_ids.add(entry.entry_id)
                marker_info = find_preceding_marker(tokens, i, entry.field, address)
                if marker_info is not None and not accepts_marker(entry, tokens_by_start[marker_info[0]].folded):
                    continue
                has_marker = marker_info is not None
                if not has_marker and all(t == "so" or t.replace("/", "").isdigit() for t in window_folded):
                    continue
                cand_start = marker_info[0] if marker_info is not None else body_start_char
                marker_exact = marker_info[1] if marker_info is not None else True
                path = "exact" if marker_exact else "folded"
                if path == "exact":
                    score = BODY_EXACT_WITH_MARKER_SCORE if has_marker else BARE_EXACT_SCORE
                else:
                    score = BODY_FOLDED_WITH_MARKER_SCORE if has_marker else BARE_FOLDED_SCORE
                reasons = ("exact_body",) + (("marker",) if has_marker else ())
                raw_candidates.append(
                    Candidate(
                        entry=entry,
                        start=cand_start,
                        end=body_end_char,
                        path=path,
                        cost=0,
                        score=score,
                        context_marker=has_marker,
                        reasons=reasons,
                    )
                )

            folded_body = bounded_entries(catalog.lookup_body_folded(window_folded))
            for entry in folded_body:
                if conflicts_with_marker(tokens, i, entry.field, address):
                    continue
                if not entry.has_prefix or entry.entry_id in exact_body_ids:
                    continue
                marker_info = find_preceding_marker(tokens, i, entry.field, address)
                if marker_info is not None and not accepts_marker(entry, tokens_by_start[marker_info[0]].folded):
                    continue
                has_marker = marker_info is not None
                if not has_marker and all(t == "so" or t.replace("/", "").isdigit() for t in window_folded):
                    continue
                cand_start = marker_info[0] if marker_info is not None else body_start_char
                score = BODY_FOLDED_WITH_MARKER_SCORE if has_marker else BARE_FOLDED_SCORE
                reasons = ("folded_body",) + (("marker",) if has_marker else ())
                raw_candidates.append(
                    Candidate(
                        entry=entry,
                        start=cand_start,
                        end=body_end_char,
                        path="folded",
                        cost=0,
                        score=score,
                        context_marker=has_marker,
                        reasons=reasons,
                    )
                )

    raw_candidates.extend(_retrieve_joined(tokens, catalog, address, raw_candidates))
    literal_spans = {(c.field, c.start, c.end) for c in raw_candidates
                     if c.path in ("exact", "folded") and "joined_marker" not in c.reasons}

    # Name-body abbreviations: each observed word may be a prefix of its
    # dictionary word. Keep every collision so selection can abstain.
    for i, token in enumerate(tokens if num_tokens <= MAX_RECOVERY_TOKENS else ()):
        first = token.folded[:1]
        if not first or not first.isalpha() or token.folded in MARKER_FIELD_BY_ENDING:
            continue
        after_house = (len(token.text) == 1 and token.text.isupper()
                       and follows_house_number(tokens, i, address))
        for length in catalog.abbreviation_lengths(first):
            if i + length > num_tokens:
                continue
            window = tokens[i:i + length]
            if any(any(c in address[left.end:right.start] for c in ",;\n")
                   for left, right in zip(window, window[1:])):
                continue
            if (i + length < num_tokens and len(tokens[i + length].folded) == 1
                    and tokens[i + length].folded not in MARKER_KINDS
                    and address[window[-1].end:tokens[i + length].start].isspace()):
                continue  # Likely an unfinished or split name word.
            if (after_house and i + length < num_tokens
                    and tokens[i + length].folded not in MARKER_FIELD_BY_ENDING
                    and not any(c in address[window[-1].end:tokens[i + length].start] for c in ",;\n")):
                continue  # "74/59 B Đặng Thai Mai": B is a house suffix. "316 Q Trung,": Q is a name.
            observed = tuple(t.folded for t in window)
            if not all(word.isalpha() for word in observed):
                continue
            # Lossless narrowing: every prefix-matching entry shares the exact
            # concatenated initial letter of every token in observed.
            initials_key = "".join(word[0] for word in observed)
            obs0 = observed[0]
            for entry in bounded_entries(catalog.lookup_body_initials(initials_key)):
                body = entry.body_folded_tokens
                if len(body) != length or observed == body or not body[0].startswith(obs0):
                    continue
                if not all(name.startswith(short) for name, short in zip(body[1:], observed[1:])):
                    continue
                if conflicts_with_marker(tokens, i, entry.field, address):
                    continue
                marker = find_preceding_marker(tokens, i, entry.field, address)
                if marker is not None and not accepts_marker(entry, tokens_by_start[marker[0]].folded):
                    continue
                # One-letter fragments need either a marker or another complete
                # name word; three-word initials are handled below as one token.
                if (not marker and not any(name == short for name, short in zip(body, observed))
                        and length < 3):
                    continue
                raw_candidates.append(Candidate(
                    entry=entry, start=marker[0] if marker else window[0].start,
                    end=window[-1].end, path="abbreviation",
                    score=55.0 if marker else 40.0,
                    context_marker=marker is not None, reasons=("name_abbreviation",),
                ))

        if (len(token.folded) >= 2 and token.folded.isalnum() and token.text.isupper()
                and token.nfc.replace("đ", "d") == token.folded):
            following = tokens[i+1] if i + 1 < num_tokens else None
            if (following and following.folded.isalpha() and address[token.end:following.start].isspace()
                    and any(e.body_folded_tokens[-1] == following.folded
                            for e in catalog.lookup_body_initials(token.folded + following.folded[0]))):
                continue  # "BT Ngô" is Bùi Thiện Ngô, not BT.
            for entry in bounded_entries(catalog.lookup_body_initials(token.folded)):
                if conflicts_with_marker(tokens, i, entry.field, address):
                    continue
                marker = find_preceding_marker(tokens, i, entry.field, address)
                if marker is not None and not accepts_marker(entry, tokens_by_start[marker[0]].folded):
                    continue
                if len(token.folded) < 3 and marker is None:
                    continue
                raw_candidates.append(Candidate(
                    entry=entry, start=marker[0] if marker else token.start,
                    end=token.end, path="abbreviation",
                    score=45.0 if marker else 30.0,
                    context_marker=marker is not None, reasons=("body_initials",),
                ))

        # Joined administrative markers may precede a shortened name word.
        for marker in joined_markers(tokens, i, address, catalog=catalog):
            if not marker.body.text[0].isupper():
                continue
            initial = marker.body.folded[:1]
            for length in catalog.abbreviation_lengths(initial):
                if i + length > num_tokens:
                    continue
                window = [marker.body, *tokens[i + 1:i + length]]
                if (marker.field, marker.start, window[-1].end) in literal_spans:
                    continue  # A complete folded name outranks a speculative joined abbreviation.
                if any(any(c in address[left.end:right.start] for c in ",;\n")
                       for left, right in zip(window, window[1:])):
                    continue
                observed = tuple(t.folded for t in window)
                if not all(word.isalpha() for word in observed):
                    continue
                initials_key = "".join(word[0] for word in observed)
                obs0 = observed[0]
                for entry in bounded_entries(catalog.lookup_body_initials(initials_key)):
                    if entry.field != marker.field or not accepts_marker(entry, marker.word):
                        continue
                    body = entry.body_folded_tokens
                    if (len(body) != length or observed == body or not body[0].startswith(obs0)
                            or not all(name.startswith(short) for name, short in zip(body[1:], observed[1:]))):
                        continue
                    raw_candidates.append(Candidate(
                        entry=entry, start=marker.start, end=window[-1].end,
                        path="abbreviation", score=55.0, context_marker=True,
                        reasons=("joined_marker", "name_abbreviation"),
                    ))

    # Both sides of a coordinated street share the same marker credit,
    # including a canonical prefix bonus. Never cross a component boundary.
    marked_scores = {}
    unmarked_ward_spans = set()
    province_spans = set()
    for cand in raw_candidates:
        if cand.field == "street" and cand.context_marker and cand.path in ("exact", "folded"):
            key = (cand.end, cand.path)
            marked_scores[key] = max(cand.score, marked_scores.get(key, 0.0))
        elif cand.field == "ward" and not cand.context_marker and cand.path in ("exact", "folded"):
            unmarked_ward_spans.add((cand.start, cand.end, cand.path))
        elif cand.field == "province":
            province_spans.add((cand.start, cand.end))
    coordinated = set()
    enhanced_candidates = []
    for cand in raw_candidates:
        i = token_indices.get(cand.start, 0)
        if not cand.context_marker and cand.field == "street" and cand.path in ("exact", "folded"):
            applied_conj = False
            if marked_scores and i:
                prior = tokens[i-1]
                gap = address[prior.end:cand.start]
                left_end = None
                if gap.strip() == "&" and "\n" not in gap:
                    left_end = prior.end
                elif i >= 2 and prior.nfc in ("và", "va"):
                    before = address[tokens[i-2].end:prior.start]
                    if gap.isspace() and before.isspace() and "\n" not in gap + before:
                        left_end = tokens[i-2].end
                if left_end is not None and (left_end, cand.path) in marked_scores:
                    coordinated.add(cand.span)
                    cand = Candidate(cand.entry, cand.start, cand.end, cand.path,
                                     score=marked_scores[left_end, cand.path], context_marker=True,
                                     reasons=cand.reasons + ("conjunction_marker",))
                    applied_conj = True
            if (not applied_conj
                    and (cand.start, cand.end, cand.path) in unmarked_ward_spans
                    and ((cand.start, cand.end) not in province_spans or len(province_spans) > 1)
                    and follows_leading_house_or_alley(tokens, i, address)):
                cand = Candidate(cand.entry, cand.start, cand.end, cand.path,
                                 cost=cand.cost, score=cand.score + 5.0,
                                 context_marker=False,
                                 reasons=cand.reasons + ("house_context",))
        enhanced_candidates.append(cand)

    # Deduplicate by (entry ID, start, end) character offsets, strictly preferring exact
    deduped: dict[tuple[int, int, int], Candidate] = {}
    for cand in enhanced_candidates:
        if coordinated and cand.field != "street" and not cand.context_marker and cand.span in coordinated:
            continue
        key = (cand.entry.entry_id, cand.start, cand.end)
        if key not in deduped:
            deduped[key] = cand
        else:
            existing = deduped[key]
            # Exact path beats folded path
            if existing.path == "folded" and cand.path == "exact":
                deduped[key] = cand
            elif existing.path == cand.path:
                # Prefer higher score / marker presence
                if cand.score > existing.score:
                    deduped[key] = cand

    # Sort deterministically
    return sorted(
        deduped.values(),
        key=lambda c: (-c.score, c.cost, c.start, c.end, c.entry.entry_id),
    )
