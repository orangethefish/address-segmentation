"""Approximate typo recovery using Optimal String Alignment and intact partitions.

# Approximate Recovery Architecture (Stage D)

Stage D adds bounded, deterministic typo recovery for address components:
1. Indexing: Prepares per-entry FULL and BODY folded forms once per matcher.
   Precomputes character counts, trigrams, length buckets and intact-block
   postings keyed by field, length and edit radius.
2. Spans: Extracts component windows around administrative markers and
   comma/newline-delimited segments, stripping leading house numbers.
3. Non-Greedy Extension: Trailing unexplained name tokens after an exact prefix
   trigger extended recovery windows (e.g., 'An Phú' + 'dnog' -> 'An Phú Đông').
4. Candidate Retrieval: Chooses the smaller complete traversal of intact-block
   postings or a length bucket, bounded by `max_postings`. Safe character-count
   and positional edit bounds prune forms before ranking by trigram overlap.
   Shortlists remain bounded by `max_candidates_per_span`.
5. Verification: Computes thresholded OSA distance bounded by `max_verifications`
   and `max_edits`. Conservative acceptance requires length >= 5, max 1 edit
   for < 9 letters, max 2 edits for longer, and enough unchanged text.
   Number tokens are immutable. Short province names require explicit context.
6. Budgets: Tracks exact counts for fuzzy_spans, postings, verifications, and
   candidates_per_span. If any budget is exhausted, affected fuzzy fields and
   unresolved suspicious exact prefixes conservatively abstain. Independent exact
   fields are preserved.
"""

from bisect import bisect_left, bisect_right
from collections import Counter
from itertools import islice
import re
from typing import Any
import unicodedata
from address_segmentation.retrieve import (
    JOINED_MARKER_PATTERNS, MARKER_FIELD_BY_ENDING, accepts_marker, find_preceding_marker, joined_markers,
)
from dataclasses import dataclass

from address_segmentation.catalog import Catalog, CatalogEntry
from address_segmentation.model import Candidate, MatcherConfig
from address_segmentation.normalize import HOUSE_NUMBER, Token, preserves_compact_accents
from address_segmentation.verify import thresholded_osa_distance

COMPONENT_SEPARATOR = re.compile(r"[,;\n]")

_CHAR_BITS = {c: 1 << i for i, c in enumerate(" abcdefghijklmnopqrstuvwxyz")}
_CHAR_SHIFT = {c: i * 6 for i, c in enumerate(" abcdefghijklmnopqrstuvwxyz")}
_TONE_MARKS = frozenset("\u0301\u0300\u0309\u0303\u0323")


def _word_tones(word: str) -> frozenset[str]:
    return frozenset(c for c in unicodedata.normalize("NFD", word) if c in _TONE_MARKS)


def _strip_tones(word: str) -> str:
    nfd = unicodedata.normalize("NFD", word)
    stripped = "".join(c for c in nfd if c not in _TONE_MARKS)
    return unicodedata.normalize("NFC", stripped)


def _encode_char_stats(counts: Counter) -> tuple[int, int, bool]:
    """Encode 27-char presence mask (1 CPython digit) and 6-bit unary counts for O(1) L1 bounds."""
    mask = 0
    bits = 0
    exact = True
    for ch, cnt in counts.items():
        shift = _CHAR_SHIFT.get(ch)
        if shift is None:
            exact = False
        else:
            mask |= _CHAR_BITS[ch]
            if cnt <= 6:
                bits |= ((1 << cnt) - 1) << shift
            else:
                bits |= 0x3F << shift
                exact = False
    return mask, bits, exact


class ExhaustedDict(dict):
    """Dictionary of budget exhaustion flags that evaluates truthy if any flag is True."""

    def __bool__(self) -> bool:
        return any(self.values())


@dataclass(frozen=True, slots=True)
class TargetForm:
    """An indexed catalog target form (full canonical or body only)."""

    form_id: int
    entry: CatalogEntry
    form_type: str  # 'full' or 'body'
    folded_text: str
    length: int
    trigrams: tuple[str, ...]
    character_counts: tuple[tuple[str, int], ...]
    char_mask: int = 0
    space_count: int = 0
    count_bits: int = 0
    count_bits_exact: bool = False


@dataclass(frozen=True, slots=True)
class CandidateSpan:
    """A candidate text window in the source address for approximate matching."""

    start: int
    end: int
    words: tuple[Token, ...]
    folded_text: str
    has_marker: bool
    field_hint: str | None
    is_extension_of: Candidate | None
    marker_word: str | None = None
    joined: bool = False
    literal_alternatives: tuple[str, ...] = ()


def extract_trigrams(text: str) -> tuple[str, ...]:
    """Extract character trigrams from normalized string."""
    if len(text) < 3:
        return ()
    return tuple(text[i : i + 3] for i in range(len(text) - 2))


def partition_bounds(length: int, radius: int):
    """Split a target into at least 2k+1 blocks; k OSA edits leave at least one intact.

    A substitution/deletion affects one block, an insertion can split one,
    and a transposition across a boundary affects at most two. An intact
    block shifts by at most k characters. Using 7 blocks for longer strings
    at radius 2 preserves the 2k-delta+1 intact guarantee while letting
    candidate_groups skip two dense prefix/suffix blocks (e.g. 'nguyen'/'dong').
    """
    parts = 7 if (radius == 2 and length >= 18) else 2 * radius + 1
    return tuple((length * i // parts, length * (i + 1) // parts)
                 for i in range(parts))


def partition_keys(text: str, length: int, radius: int, field: str):
    """Enumerate intact blocks at shifts affordable at both ends of an alignment.

    If an intact block shifts by d and the total length change is delta,
    its prefix needs at least abs(d) indels and its suffix abs(delta-d).
    Thus abs(d) + abs(delta-d) <= radius is necessary. Swaps and substitutions
    cannot pay for either shift. The 2k+1-block recall guarantee still applies.
    """
    delta = len(text) - length
    if abs(delta) > radius:
        return
    slack = (radius - abs(delta)) // 2
    min_shift = min(0, delta) - slack
    max_shift = max(0, delta) + slack
    for block, (start, end) in enumerate(partition_bounds(length, radius)):
        width = end - start
        seen = set()
        for offset in range(max(0, start + min_shift), min(len(text) - width, start + max_shift) + 1):
            value = text[offset:offset + width]
            if value not in seen:
                seen.add(value)
                yield field, length, radius, block, value


def candidate_groups(index, text: str, length: int, radius: int, fields):
    """Choose the complete traversal with fewer posting visits for this length.

    A length difference forces at least abs(delta) indels, each damaging at
    most one target block; other edits damage at most two. Thus any
    2*radius-abs(delta)+1 blocks contain an intact block. Per field, choose
    that many cheapest blocks, retaining every affordable shift of each.
    Common blocks can repeat a form in multiple postings. Falling back to the
    length bucket prevents that duplication from costing more than a full scan.
    Prepared lists expose their size without materializing forms or entries.
    """
    delta = abs(len(text) - length)
    if delta > radius:
        return ()
    field_buckets = getattr(index, "field_length_buckets", None)
    needed = 2 * radius - delta + 1
    parts = len(partition_bounds(length, radius))
    partitions = index.partitions
    if field_buckets is None:
        bucket = index.length_buckets.get(length, ())
        if not bucket:
            return ()
        groups, count = [], 0
        for field in fields:
            blocks = [[] for _ in range(parts)]
            sizes = [0] * parts
            for key in partition_keys(text, length, radius, field):
                group = partitions.get(key, ())
                if group:
                    blocks[key[3]].append(group)
                    sizes[key[3]] += len(group)
            # Empty blocks also count toward the guarantee. Omitting them from
            # selection would waste visits when few blocks match the query.
            selected = sorted(range(parts), key=lambda block: (sizes[block], block))[:needed]
            for block in sorted(selected):
                count += sizes[block]
                if count >= len(bucket):
                    return (bucket,)
                groups.extend(blocks[block])
        return groups

    groups = []
    any_bucket = False
    for field in fields:
        field_bucket = field_buckets.get((field, length), ())
        if not field_bucket:
            continue
        any_bucket = True
        blocks = [[] for _ in range(parts)]
        sizes = [0] * parts
        for key in partition_keys(text, length, radius, field):
            group = partitions.get(key, ())
            if group:
                blk = key[3]
                blocks[blk].append(group)
                sizes[blk] += len(group)
        selected = sorted(range(parts), key=lambda block: (sizes[block], block))[:needed]
        field_count = 0
        field_groups = []
        bucket_len = len(field_bucket)
        use_bucket = False
        for block in sorted(selected):
            field_count += sizes[block]
            if field_count >= bucket_len:
                use_bucket = True
                break
            field_groups.extend(blocks[block])
        if use_bucket:
            groups.append(field_bucket)
        else:
            groups.extend(field_groups)
    return groups if any_bucket else ()


def _passes_positional_bound(
    text: str, grams, size: int, delta: int, radius: int, required_changes: int,
) -> bool:
    """Cover missing target grams with the footprints of at most two OSA edits.

    An untouched target gram must occur at a displacement affordable at both
    ends of the alignment, just like an intact retrieval block.
    A swap affects at most size+1 consecutive gram starts, a substitution or
    deletion size, and an insertion size-1. Character-count deficits require
    at least required_changes non-swap edits; abs(delta) must be indels.
    Give other required changes substitution-sized footprints. This also
    covers a balanced deletion/insertion pair: each footprint is no larger
    than a substitution's, even when their character-count effects cancel.
    With radius <= 2, the two orders below exhaust the footprint permutations.
    """
    # Here delta is target length minus query length (opposite to partition_keys).
    # Shifting an untouched gram by d costs at least abs(d) + abs(-delta-d)
    # indels across its prefix and suffix. Damaged grams are covered below.
    slack = (radius - (delta if delta >= 0 else -delta)) >> 1
    neg_delta = -delta
    min_shift = (0 if neg_delta > 0 else neg_delta) - slack
    max_shift = (neg_delta if neg_delta > 0 else 0) + slack
    hi_bias = max_shift + size
    max_missing = (size + 1) * radius
    find = text.find
    missing = []
    append = missing.append
    for offset, gram in enumerate(grams):
        lo = offset + min_shift
        if lo < 0:
            lo = 0
        if find(gram, lo, offset + hi_bias) < 0:
            append(offset)
            if len(missing) > max_missing:
                return False
    if not missing:
        return True
    abs_delta = delta if delta >= 0 else -delta
    widths = (size if delta > 0 else size - 1,) * abs_delta
    widths += (size,) * (required_changes - abs_delta)
    widths += (size + 1,) * (radius - required_changes)
    m_len = len(missing)
    for order in (widths, widths[::-1]):
        position = 0
        for width in order:
            # Greedily start each footprint at the first uncovered position.
            # Moving it left cannot cover any additional missing occurrence.
            end = missing[position] + width
            while position < m_len and missing[position] < end:
                position += 1
            if position == m_len:
                return True
    return False


def passes_edit_bounds(text: str, counts: Counter, form: TargetForm, radius: int) -> bool:
    """Cheap necessary conditions for OSA, never a replacement for verification."""
    common = sum(min(counts.get(char, 0), count) for char, count in form.character_counts)
    required_changes = max(len(text), form.length) - common
    if required_changes > radius:
        return False
    delta = form.length - len(text)
    return (_passes_positional_bound(text, form.trigrams, 3, delta, radius, required_changes)
            and _passes_positional_bound(text, form.folded_text, 1, delta, radius, required_changes))


def protected_tokens(words):
    """Require exact token position and spelling for every token containing digits."""
    return tuple(f"{i}:{word}" for i, word in enumerate(words) if any(c.isdigit() for c in word))


class ApproximateIndex:
    """Immutable inverted trigram index and length buckets for catalog forms."""

    def __init__(self, catalog: Catalog) -> None:
        forms: list[TargetForm] = []
        postings: dict[str, list[TargetForm]] = {}
        length_buckets: dict[int, list[TargetForm]] = {}
        field_length_buckets: dict[tuple[str, int], list[TargetForm]] = {}
        short_name_forms: list[TargetForm] = []
        # A numeric name is eligible only with its original number tokens.
        # Keep those and short province transpositions out of ordinary buckets.
        boundaries, guarded = {}, {}
        for entry in catalog.entries:
            words = entry.body_folded_tokens
            if 2 <= len(words) <= 8:
                for key in boundary_keys(words):
                    boundaries.setdefault(key, set()).add(entry.field)
            for kind, parts in (("full", entry.folded_tokens), ("body", words)):
                if kind == "body" and not entry.has_prefix:
                    continue
                text = " ".join(parts)
                signature = protected_tokens(parts)
                if signature:
                    if parts != words or not any(word.isalpha() for word in parts):
                        continue
                elif len(text) < 5:
                    if entry.field != "province" or len(text) != 3 or not text.isalpha():
                        continue
                    signature = ("short_province",)
                grams = extract_trigrams(text)
                counts = Counter(text)
                char_mask, count_bits, count_bits_exact = _encode_char_stats(counts)
                form = TargetForm(
                    len(forms), entry, kind, text, len(text), grams,
                    tuple(counts.items()), char_mask, counts.get(" ", 0),
                    count_bits, count_bits_exact,
                )
                forms.append(form)
                if signature:
                    guarded.setdefault(signature, []).append(form)
                    continue
                length_buckets.setdefault(form.length, []).append(form)
                field_length_buckets.setdefault((entry.field, form.length), []).append(form)
                if form.length <= 7:
                    short_name_forms.append(form)
                for gram in set(grams):
                    postings.setdefault(gram, []).append(form)
        self.boundaries = {k: tuple(sorted(v)) for k, v in boundaries.items()}
        self.guarded = {k: tuple(v) for k, v in guarded.items()}

        self._forms: tuple[TargetForm, ...] = tuple(forms)
        partitions = {}
        for form in forms:
            if form.length < 5 or any(c.isdigit() for c in form.folded_text):
                continue
            for radius in (1, 2) if form.length >= 9 else (1,):
                for block, (start, end) in enumerate(partition_bounds(form.length, radius)):
                    key = (form.entry.field, form.length, radius, block, form.folded_text[start:end])
                    partitions.setdefault(key, []).append(form)
        self.partitions = {key: tuple(values) for key, values in partitions.items()}
        self._postings: dict[str, tuple[TargetForm, ...]] = {
            k: tuple(v) for k, v in postings.items()
        }
        self._length_buckets: dict[int, tuple[TargetForm, ...]] = {
            k: tuple(v) for k, v in length_buckets.items()
        }
        self._field_length_buckets: dict[tuple[str, int], tuple[TargetForm, ...]] = {
            k: tuple(v) for k, v in field_length_buckets.items()
        }
        self._short_name_forms: tuple[TargetForm, ...] = tuple(short_name_forms)
        self.max_length = max((f.length for f in forms), default=0)
        self._gram_frequency: dict[str, int] = {
            g: len(p) for g, p in self._postings.items()
        }

    @property
    def gram_frequency(self) -> dict[str, int]:
        return self._gram_frequency

    @property
    def postings(self) -> dict[str, tuple[TargetForm, ...]]:
        return self._postings

    @property
    def short_name_forms(self) -> tuple[TargetForm, ...]:
        return self._short_name_forms

    @property
    def length_buckets(self) -> dict[int, tuple[TargetForm, ...]]:
        return self._length_buckets

    @property
    def field_length_buckets(self) -> dict[tuple[str, int], tuple[TargetForm, ...]]:
        return self._field_length_buckets


def is_house_number_token(tok: Token) -> bool:
    """Check whether the token contains digits."""
    return any(c.isdigit() for c in tok.text)


def boundary_keys(words, slop=0):
    """Mask one alphabetic word, preserving all other words and numbers."""
    for i, word in enumerate(words):
        if word.isalpha():
            for length in range(len(word) - slop, len(word) + slop + 1):
                yield words[:i] + (f"#{length}",) + words[i + 1:]


def adjacent_swaps(word):
    for i in range(1, len(word)):
        if word[i-1] != word[i]:
            yield word[:i-1] + word[i] + word[i-1] + word[i+1:]


def infer_components(address, tokens, index, catalog, compact=None):
    """Locate missing separators only with a complete dictionary-backed split.

    Prefer exact anchors, then transpositions, then a matching context around
    one damaged word. Never use field order to break ties. The returned view
    replaces whitespace with commas so every path sees the same boundaries.
    """
    if not 3 <= len(tokens) <= 18 or (index is None and compact is None):
        return address, {}
    # Never consume a real boundary, even if a higher-scoring split would
    # straddle it. With one fixed cut there are at most 14 other positions.
    sep = COMPONENT_SEPARATOR.search(address)
    if sep and COMPONENT_SEPARATOR.search(address, sep.end()):
        return address, {}
    first = name_start(tokens, 0, len(tokens))
    last = len(tokens)
    if not 3 <= last - first <= 15:
        return address, {}
    fixed = bisect_left(tokens, sep.start(), key=lambda t: t.start) if sep else None
    if fixed is not None and not first < fixed < last:
        return address, {}
    compact_only = last - first < 5 or index is None
    if compact_only and compact is None:
        return address, {}
    folded = tuple(t.folded for t in tokens)
    if catalog.lookup_folded(folded) or catalog.lookup_body_folded(folded[first:]):
        return address, {}
    cache = {}

    def choices(left, right):
        if (left, right) in cache:
            return cache[left, right]
        words = folded[left:right]
        ranks = {e.field: 4 for e in catalog.lookup_body_folded(words)}
        if not ranks:
            # Recognize explicit separated or joined administrative markers so
            # comma-less inputs with markers (e.g. "Phường Cam Đường Lào Cai",
            # "PBình Phước Tỉnh Đồng Nai") can locate clean component cuts.
            for body_idx in (left + 1, left + 2):
                if body_idx >= right:
                    break
                for field in ("street", "ward", "province"):
                    marker = find_preceding_marker(tokens, body_idx, field, address)
                    if marker is not None and marker[0] == tokens[left].start:
                        for entry in catalog.lookup_body_folded(folded[body_idx:right]):
                            if entry.field == field and accepts_marker(entry, folded[left]):
                                ranks[field] = 4
            if not ranks:
                for pos in (left, left + 1):
                    if pos >= right or folded[pos][:1] not in JOINED_MARKER_PATTERNS:
                        continue
                    for jm in joined_markers(tokens, pos, address, catalog=catalog):
                        if jm.start != tokens[left].start:
                            continue
                        if len(jm.folded[-1]) == 1 and not jm.body.text[0].isupper():
                            continue
                        body_words = (jm.body.folded, *folded[pos + 1:right])
                        for entry in catalog.lookup_body_folded(body_words):
                            if entry.field == jm.field and accepts_marker(entry, jm.word):
                                ranks[jm.field] = 4
        if not ranks and compact is not None and len(words) == 1:
            # Use the index only to propose boundaries. Actual compact
            # verification (including accents and budgets) runs as usual.
            for pos, (entry, _) in enumerate(compact.get(words[0], ())):
                if pos >= 8:
                    ranks.clear()
                    break
                ranks[entry.field] = 3
        if not ranks and not compact_only:
            if len(words) >= 2:
                for key in boundary_keys(words, slop=1):
                    for field in index.boundaries.get(key, ()):
                        ranks[field] = 1
            # Confirm stronger anchors without scanning a list of labels.
            if len(words) == 1 or len(ranks) > 1:
                for i, word in enumerate(words):
                    if word.isalpha() and 2 <= len(word) <= 20:
                        for swap in adjacent_swaps(word):
                            for entry in catalog.lookup_body_folded(words[:i] + (swap,) + words[i+1:]):
                                ranks[entry.field] = 2
        cache[left, right] = ranks
        return ranks

    lengths = {size for size in catalog.token_lengths if 1 <= size <= 8}
    for size in list(lengths):
        if size + 1 <= 10:
            lengths.add(size + 1)
        if size + 2 <= 10:
            lengths.add(size + 2)
    if compact is not None:
        lengths.add(1)
    best, cuts, owners = -1, None, ()
    for size in lengths:
        middle = first + size
        if middle >= last - 1 or (fixed and middle > fixed) or not choices(first, middle):
            continue
        for tail in lengths:
            end = last - tail
            if fixed and fixed not in (middle, end):
                continue
            if end - middle not in lengths:
                continue
            for a, left_score in choices(first, middle).items():
                for b, mid_score in choices(middle, end).items():
                    if a == b:
                        continue
                    for c, right_score in choices(end, last).items():
                        if c in (a, b):
                            continue
                        if compact_only and 3 not in (left_score, mid_score, right_score):
                            continue
                        score = left_score + mid_score + right_score
                        if fixed and score < 9:
                            continue  # Avoid guessing two damaged boundaries around a single known field.
                        if score > best:
                            best, cuts, owners = score, (middle, end), (a, b, c)
                        elif score == best:
                            if cuts != (middle, end):
                                cuts = None
                            else:
                                owners = tuple(x if x == y else None for x, y in zip(owners, (a, b, c)))
    if cuts is None:
        return address, {}
    # Protect a complete name spanning two proposed components. A fragment
    # like "An Bình" straddling "Chu Văn An" and "Bình Dương" is insufficient.
    for left, right in ((first, cuts[1]), (cuts[0], last)):
        if fixed and left < fixed < right:
            continue
        if (catalog.lookup_exact(tuple(t.nfc for t in tokens[left:right]))
                or (fixed and (catalog.lookup_body_folded(folded[left:right])
                               or (best < 10 and choices(left, right))))):
            return address, {}
    for pos in cuts:
        if pos == fixed:
            continue
        cut = tokens[pos].start - 1
        if not address[cut].isspace():
            return address, {}
        if fixed:
            # Never split "Thành phố" away from its name. A marker-like
            # ending of a complete name ("Bình Dương") can still be a cut.
            left = first if pos < fixed else fixed
            for field in ("street", "ward", "province"):
                marker = find_preceding_marker(tokens, pos, field, address)
                if marker and marker[0] == tokens[left].start:
                    return address, {}
    for pos in cuts:
        if pos == fixed:
            continue
        cut = tokens[pos].start - 1
        address = address[:cut] + "," + address[cut+1:]
    return address, dict(zip((0, *cuts), owners))


def name_start(tokens, left, right):
    """Skip only complete house/alley prefixes, never an isolated name word."""
    pos = left
    while pos + 1 < right:
        word = tokens[pos].folded
        if word == "so" and tokens[pos + 1].folded == "nha":
            if pos+2 >= right or not HOUSE_NUMBER.fullmatch(tokens[pos+2].folded):
                break
            pos += 3
        elif word in ("hem", "ngo", "ngach", "kiet", "tang", "so", "ap", "kp") and HOUSE_NUMBER.fullmatch(tokens[pos+1].folded):
            if word == "so" and pos > left and tokens[left].folded != "tang":
                break  # "12A Số 8" contains a street named Số 8.
            pos += 2
        elif word == "lo" and re.fullmatch(r"[a-z][0-9]+", tokens[pos+1].folded):
            pos += 2
        elif pos == left and HOUSE_NUMBER.fullmatch(word):
            pos += 1
        else:
            break
    if (left < pos < right - 1 and len(tokens[pos].text) == 1 and tokens[pos].text.isupper()
            and (tokens[pos+1].text[0].isalpha() or pos+2 < right)
            and tokens[pos].folded not in MARKER_FIELD_BY_ENDING):
        pos += 1
    return pos


def extract_spans(
    address: str,
    tokens: list[Token],
    exact_candidates: list[Candidate],
    max_spans: int,
    inferred_fields=None,
) -> tuple[list[CandidateSpan], bool, list[Candidate]]:
    """Extract bounded component windows and non-greedy extension spans.

    Returns:
        (spans, spans_exhausted, suspicious_exact_candidates)
    """
    spans = []
    seen = set()
    suspicious = []
    exhausted = False
    coverage = sorted((c.start, c.end) for c in exact_candidates)
    coverage_position, covered_end = 0, -1
    candidates_by_start = {}
    for candidate in exact_candidates:
        candidates_by_start.setdefault(candidate.start, []).append(candidate)
    ordered_candidates = sorted(exact_candidates, key=lambda c: c.start)
    candidate_ends = []
    for candidate in ordered_candidates:
        candidate_ends.append(max(candidate.end, candidate_ends[-1] if candidate_ends else -1))

    def incomplete_candidates(start, end, field):
        # An embedded marker can move a recovery span's start inside an exact
        # prefix. Suffixes can also be fragments of a damaged longer name.
        # Query overlapping occurrences, including candidates starting earlier,
        # without repeatedly scanning independent components in long inputs.
        fragments = []
        for pos in range(bisect_right(candidate_ends, start), len(ordered_candidates)):
            candidate = ordered_candidates[pos]
            if candidate.start >= end:
                break
            if (candidate.end > start
                    and (candidate.start > start or candidate.end < end)
                    and (field is None or candidate.field == field)):
                fragments.append(candidate)
        return fragments

    def add_span(start, words, field, prefix, marker_word, *, joined=False, literal_alternatives=()):
        nonlocal exhausted
        end = words[-1].end
        folded = " ".join(word.folded for word in words)
        if len(folded) < 3:
            return  # Too short for any indexed recovery, even a typed or numeric label.
        key = (start, end, folded, field)
        if key in seen:
            return
        if len(spans) >= max_spans:
            exhausted = True
            return
        seen.add(key)
        spans.append(CandidateSpan(start, end, words, folded, marker_word is not None, field,
                                   prefix, marker_word, joined, literal_alternatives))

    # Partition tokens at separators and explicit field markers, including no-comma input.
    boundaries = [0]
    for index in range(1, len(tokens)):
        if COMPONENT_SEPARATOR.search(address, tokens[index - 1].end, tokens[index].start):
            boundaries.append(index)
    boundaries.append(len(tokens))
    candidate_starts = sorted(candidates_by_start)
    for group_start, group_end in zip(boundaries, boundaries[1:]):
        if exhausted:
            # Further recovery is already inconclusive. Only groups with an
            # exact candidate can still affect the suspicious-prefix policy.
            exact_pos = bisect_left(candidate_starts, tokens[group_start].start)
            if exact_pos == len(candidate_starts) or candidate_starts[exact_pos] >= tokens[group_end - 1].end:
                continue
        initial = (group_start if inferred_fields and group_start > 0
                   else name_start(tokens, group_start, group_end))
        markers = {}
        for index in range(group_start + 1, group_end):
            previous_token = tokens[index - 1]
            for field in ("province", "ward", "street"):
                marker = find_preceding_marker(tokens, index, field, address)
                if marker is not None:
                    marker_index = index - 1 if previous_token.start == marker[0] else index - 2
                    if marker_index >= group_start:
                        markers[marker_index] = (index, field)
                        break
        inferred_owner = inferred_fields.get(group_start) if inferred_fields else None
        if (len(boundaries) == 4 and group_end == len(tokens) and group_end - initial == 1
                and len(tokens[initial].folded) == 3 and tokens[initial].folded.isalpha()
                and not markers and not inferred_owner):
            # A short final name can be a province if both preceding fields
            # are independently anchored. A standalone short typo still fails.
            owners = [{c.field for c in exact_candidates if c.path == "exact"
                       and tokens[start].start <= c.start and c.end == tokens[stop-1].end}
                      for start, stop in zip(boundaries[:2], boundaries[1:3])]
            if {"street"} in owners and {"ward"} in owners:
                add_span(tokens[initial].start, (tokens[initial],), "province", None, None)
        if initial in markers and group_end - initial >= 2:
            # A marker can itself be the first word of a name (Phố Hiến, Xã Đàn).
            # A detached X before a number can also be the tail of ĐX.
            lead = tokens[initial]
            if lead.folded == "pho" or (initial > group_start and (
                    lead.folded in ("xa", "phuong")
                    or (lead.folded == "x" and tokens[initial+1].folded.isdigit()))):
                stop = min((m for m in markers if m > initial), default=group_end)
                add_span(lead.start, tuple(tokens[initial:stop]), inferred_owner, None, None)
                if stop < group_end:
                    add_span(lead.start, tuple(tokens[initial:group_end]), inferred_owner, None, None)
        # Keep the outer reading for Phố in "Phường Phố Hiến" or
        # Dương in "An Dương Vương".
        if initial < group_end and markers and (inferred_owner or any(i > initial for i in markers)):
            body, field = ((initial, inferred_owner) if inferred_owner
                           else markers.get(initial, (initial, None)))
            if body < group_end and not any(c.end >= tokens[group_end-1].end
                                            for c in candidates_by_start.get(tokens[initial].start, ())):
                add_span(tokens[initial].start, tuple(tokens[body:group_end]), field, None,
                         tokens[initial].folded if body > initial else None)
        cuts = sorted({group_start, group_end, *markers})
        for left, right in zip(cuts, cuts[1:]):
            hint = markers.get(left)
            body = hint[0] if hint else left
            if hint is None:
                body = initial if left == group_start else name_start(tokens, body, right)
                left = body
            if body >= right:
                continue
            start, end = tokens[left].start, tokens[right - 1].end
            while coverage_position < len(coverage) and coverage[coverage_position][0] <= start:
                covered_end = max(covered_end, coverage[coverage_position][1])
                coverage_position += 1
            if covered_end >= end:
                continue
            # An exact suffix can anchor the end of a damaged preceding
            # component even with only one of the two commas present.
            for split in range(body + 1, min(right, body + 9)):
                anchors = candidates_by_start.get(tokens[split].start, ())
                if any(c.path in ("exact", "folded") and
                       ((c.context_marker and c.field in ("ward", "province") and
                         (not hint or c.field != hint[1])) or
                        (hint and c.field != hint[1] and c.end == end))
                       for c in anchors):
                    add_span(start, tuple(tokens[body:split]), hint[1] if hint else None, None,
                             tokens[left].folded if hint else None)
                    break
            prefixes = incomplete_candidates(start, end, hint[1] if hint else None)
            prefix = next(iter(prefixes), None)
            suspicious.extend(prefixes)
            # A known literal name can begin with a marker word, e.g. Phố
            # Nguyễn Hùng Huy + a damaged final word. Keep its full spelling
            # available as well as the marker-stripped body; otherwise faster
            # pruning can finish an irrelevant body search and leave the
            # incomplete literal prefix selected.
            literal_prefix = next((c for c in prefixes if c.start <= start
                                   and c.entry.body_folded_tokens
                                   and c.entry.body_folded_tokens[0] == tokens[left].folded), None)
            if hint and literal_prefix is not None:
                add_span(literal_prefix.start, tuple(tokens[left:right]), hint[1], literal_prefix,
                         tokens[left].folded)
            # Each joined marker offers an alternative body view within the
            # component. Literal spans and their ordinary recovery remain viable.
            alternatives = {}
            for pos in range(body, right):
                if tokens[pos].folded[:1] not in JOINED_MARKER_PATTERNS:
                    continue
                for marker in joined_markers(tokens, pos, address):
                    marker_pos = pos if marker.start == tokens[pos].start else pos - 1
                    if marker_pos >= body:
                        alternatives.setdefault(marker_pos, []).append((pos, marker))
            for offset in (body,):
                words = tuple(tokens[offset:right])
                split_forms = tuple(
                    " ".join((marker.body.folded, *(token.folded for token in tokens[pos + 1:right])))
                    for pos, marker in alternatives.get(offset, ())
                )
                inferred = inferred_fields.get(group_start) if inferred_fields and right == group_end else None
                add_span(start, words, hint[1] if hint else inferred, prefix,
                         tokens[left].folded if hint else None,
                         literal_alternatives=split_forms)
            joined_cuts = [*sorted(alternatives), right]
            for marker_pos, stop in zip(joined_cuts, joined_cuts[1:]):
                for pos, marker in alternatives[marker_pos]:
                    if pos >= stop:
                        continue
                    joined_end = tokens[stop - 1].end
                    matching = candidates_by_start.get(marker.start, ())
                    if any(c.field == marker.field and c.end >= joined_end for c in matching):
                        continue
                    matching = incomplete_candidates(marker.start, joined_end, marker.field)
                    joined_prefix = next(iter(matching), None)
                    if joined_prefix is not None:
                        suspicious.extend(matching)
                    words = (marker.body, *tokens[pos + 1:stop])
                    add_span(marker.start, words, marker.field, joined_prefix, marker.word, joined=True)
    spans.sort(key=lambda span: (span.is_extension_of is None, span.start, -(span.end-span.start), span.folded_text))
    return spans, exhausted, suspicious


def recover_fuzzy_candidates(
    span_data: tuple[list[CandidateSpan], bool, list[Candidate]],
    config: MatcherConfig,
    approx_index: ApproximateIndex,
) -> tuple[
    list[Candidate],
    list[Candidate],
    dict[str, Any],
    set[str],
    list[Candidate],
]:
    """Execute bounded approximate recovery using trigrams and thresholded OSA.

    Returns:
        (retrieved_fuzzy, verified_fuzzy, budget_trace, exhausted_fields, suspicious_exact_to_abstain)
    """
    postings_count = 0
    verifications_count = 0
    max_cands_in_span = 0

    postings_exhausted = False
    verifications_exhausted = False
    candidates_per_span_exhausted = False
    exhausted_fields: set[str] = set()

    spans, spans_exhausted, suspicious_exact = span_data
    if spans_exhausted:
        # If spans budget is hit, mark all fields evaluated as potentially truncated
        exhausted_fields.update({"street", "ward", "province"})

    retrieved_fuzzy: list[Candidate] = []
    verified_fuzzy: list[Candidate] = []
    verify_cache: dict[tuple[str, str, int], int] = {}
    max_postings = config.max_postings
    use_fast_bits = hasattr(approx_index, "field_length_buckets")

    for span in spans:
        span_folded = span.folded_text
        span_len = len(span_folded)

        if span_len > approx_index.max_length + config.max_edits:
            continue
        signature = protected_tokens(t.folded for t in span.words)
        if span_len == 3 and span.field_hint == "province" and span_folded.isalpha():
            signature = ("short_province",)
        if not signature and span_len < 5:
            continue
        guarded = approx_index.guarded.get(signature, ()) if signature else ()
        if signature and not guarded:
            continue

        # An intact partition is guaranteed for every form within the OSA
        # radius. Count every posting visited, including repeated form IDs;
        # inspect each distinct form only once before shortlisting.
        span_grams: set[str] | None = None
        observed_counts = Counter(span_folded)
        span_mask, span_count_bits, span_bits_exact = _encode_char_stats(observed_counts)
        form_gram_hits: dict[TargetForm, int] = {}
        radius = min(config.max_edits, 1 if span_len < 9 or signature else 2)
        field_hint = span.field_hint
        marker_word = span.marker_word
        span_joined = span.joined
        fields = (field_hint,) if field_hint else ("street", "ward", "province")
        lengths = (span_len,) if signature else range(max(5, span_len - radius), span_len + radius + 1)
        for length in lengths:
            allowed = min(radius, 1 if length < 9 else 2)
            delta = length - span_len
            abs_delta = -delta if delta < 0 else delta
            if abs_delta > allowed:
                continue
            groups = (guarded,) if signature else candidate_groups(approx_index, span_folded, length, allowed, fields)
            if not groups:
                continue
            max_l1 = 2 * allowed - abs_delta
            need_dedup = len(groups) > 1 or bool(signature)
            seen_forms = set() if need_dedup else None
            for group in groups:
                group_len = len(group)
                if not group_len:
                    continue
                remaining = max_postings - postings_count
                if remaining <= 0:
                    postings_exhausted = True
                    exhausted_fields.update(fields)
                    break
                if group_len > remaining:
                    chunk = group[:remaining] if isinstance(group, tuple) else islice(group, remaining)
                    postings_count = max_postings
                    exhausted_here = True
                else:
                    chunk = group
                    postings_count += group_len
                    exhausted_here = False

                if use_fast_bits and not signature:
                    if not need_dedup:
                        for tf in chunk:
                            if (span_mask ^ tf.char_mask).bit_count() > max_l1:
                                continue
                            l1 = (span_count_bits ^ tf.count_bits).bit_count()
                            if l1 > max_l1:
                                continue
                            if ((field_hint is not None and tf.entry.field != field_hint)
                                    or (span_joined and tf.entry.has_prefix and tf.form_type != "body")
                                    or (marker_word is not None and not accepts_marker(tf.entry, marker_word))):
                                continue
                            if span_bits_exact and tf.count_bits_exact:
                                req = (l1 + abs_delta) >> 1
                                if not (_passes_positional_bound(span_folded, tf.trigrams, 3, delta, allowed, req)
                                        and _passes_positional_bound(span_folded, tf.folded_text, 1, delta, allowed, req)):
                                    continue
                            elif not passes_edit_bounds(span_folded, observed_counts, tf, allowed):
                                continue
                            if span_grams is None:
                                span_grams = set(extract_trigrams(span_folded))
                            form_gram_hits[tf] = len(span_grams.intersection(tf.trigrams))
                    else:
                        seen_add = seen_forms.add
                        for tf in chunk:
                            if (span_mask ^ tf.char_mask).bit_count() > max_l1:
                                continue
                            l1 = (span_count_bits ^ tf.count_bits).bit_count()
                            if l1 > max_l1:
                                continue
                            fid = tf.form_id
                            if fid in seen_forms:
                                continue
                            seen_add(fid)
                            if ((field_hint is not None and tf.entry.field != field_hint)
                                    or (span_joined and tf.entry.has_prefix and tf.form_type != "body")
                                    or (marker_word is not None and not accepts_marker(tf.entry, marker_word))):
                                continue
                            if span_bits_exact and tf.count_bits_exact:
                                req = (l1 + abs_delta) >> 1
                                if not (_passes_positional_bound(span_folded, tf.trigrams, 3, delta, allowed, req)
                                        and _passes_positional_bound(span_folded, tf.folded_text, 1, delta, allowed, req)):
                                    continue
                            elif not passes_edit_bounds(span_folded, observed_counts, tf, allowed):
                                continue
                            if span_grams is None:
                                span_grams = set(extract_trigrams(span_folded))
                            form_gram_hits[tf] = len(span_grams.intersection(tf.trigrams))
                else:
                    for tf in chunk:
                        if seen_forms is not None:
                            if tf.form_id in seen_forms:
                                continue
                            seen_forms.add(tf.form_id)
                        if signature:
                            if abs(tf.length - span_len) > 1:
                                continue
                            if (sum(c.isalpha() for c in tf.folded_text) < 4
                                    and tf.folded_text not in adjacent_swaps(span_folded)
                                    and not (tf.entry.field == "street" and tf.entry.body_nfc_tokens[0].startswith("đ")
                                             and tf.folded_text == "d" + span_folded)):
                                continue
                        if ((field_hint is not None and tf.entry.field != field_hint)
                                or (span_joined and tf.entry.has_prefix and tf.form_type != "body")
                                or not accepts_marker(tf.entry, marker_word)
                                or not passes_edit_bounds(span_folded, observed_counts, tf, allowed)):
                            continue
                        if span_grams is None:
                            span_grams = set(extract_trigrams(span_folded))
                        form_gram_hits[tf] = len(span_grams.intersection(tf.trigrams))

                if exhausted_here:
                    postings_exhausted = True
                    exhausted_fields.update(fields)
                    break
            if postings_exhausted:
                break

        if not form_gram_hits:
            continue

        # 3. Shortlist candidates deterministically
        sorted_forms = sorted(
            form_gram_hits.keys(),
            key=lambda f: (
                -form_gram_hits[f],
                abs(f.length - span_len),
                f.entry.entry_id,
                f.form_type,
            ),
        )

        cand_count = len(sorted_forms)
        if cand_count > config.max_candidates_per_span:
            candidates_per_span_exhausted = True
            exhausted_fields.update(form.entry.field for form in sorted_forms)
            sorted_forms = sorted_forms[: config.max_candidates_per_span]

        retained_count = len(sorted_forms)
        if retained_count > max_cands_in_span:
            max_cands_in_span = retained_count

        # 4. Record retrieved candidates BEFORE distance rejection for retrieval recall
        span_retrieved: list[Candidate] = []
        for form in sorted_forms:
            cand = Candidate(
                entry=form.entry,
                start=span.start,
                end=span.end,
                path="fuzzy",
                cost=0,
                score=0.0,
                context_marker=span.has_marker,
                reasons=("retrieved_fuzzy",),
            )
            span_retrieved.append(cand)
            retrieved_fuzzy.append(cand)

        # 5. Verification with thresholded OSA
        for form in sorted_forms:
            if verifications_count >= config.max_verifications:
                verifications_exhausted = True
                exhausted_fields.update((span.field_hint,) if span.field_hint else ("street", "ward", "province"))
                break

            target_len = form.length
            # Acceptance rules: max1 edit for <9 letters, max2 for longer
            allowed_edits = (
                1
                if signature or target_len < 9 or span_len < 9
                else min(2, config.max_edits)
            )

            cache_key = (span_folded, form.folded_text, allowed_edits)
            if cache_key in verify_cache:
                dist = verify_cache[cache_key]
            else:
                verifications_count += 1
                dist = thresholded_osa_distance(
                    span_folded, form.folded_text, limit=allowed_edits
                )
                verify_cache[cache_key] = dist

            # Acceptance checks
            if 0 < dist <= allowed_edits and (signature or max(target_len, span_len) - dist >= 4):
                # A missing space is also an edit. Do not let that path
                # override explicit accents rejected by compact verification.
                if (span_folded.replace(" ", "") == form.folded_text.replace(" ", "")
                        and any(t.nfc != t.folded for t in span.words)):
                    target_words = (form.entry.nfc_tokens if form.form_type == "full"
                                    else form.entry.body_nfc_tokens)
                    if not preserves_compact_accents("".join(t.nfc for t in span.words), "".join(target_words)):
                        continue
                # A closer explicit split belongs to the marker-aware path.
                # This also prevents a contradictory type from reappearing as
                # an ordinary deletion of the marker in the literal path.
                closer_split = False
                for alternative in span.literal_alternatives:
                    if abs(len(alternative) - target_len) >= dist:
                        continue
                    if alternative == form.folded_text:
                        closer_split = True
                        break
                    if verifications_count >= config.max_verifications:
                        verifications_exhausted = True
                        exhausted_fields.add(form.entry.field)
                        break
                    verifications_count += 1
                    if thresholded_osa_distance(alternative, form.folded_text, dist - 1) < dist:
                        closer_split = True
                        break
                if closer_split or verifications_exhausted:
                    continue
                # Guard against fuzzy hallucinations when explicit Vietnamese
                # diacritics contradict the target or two edits rewrite one
                # short word (<= 3 chars). Words typed without diacritics are
                # compared folded so omitted accents on a typo word still pass.
                observed = " ".join(word.nfc for word in span.words)
                target_nfc_tokens = (
                    form.entry.nfc_tokens if form.form_type == "full"
                    else form.entry.body_nfc_tokens
                )
                target = " ".join(target_nfc_tokens)
                accent_bonus = False
                if observed != span_folded and target != form.folded_text:
                    target_folded_tokens = (
                        form.entry.folded_tokens if form.form_type == "full"
                        else form.entry.body_folded_tokens
                    )
                    if len(span.words) == len(target_nfc_tokens):
                        if dist == 2:
                            diffs = [
                                (w, tf_w)
                                for w, tf_w in zip(span.words, target_folded_tokens)
                                if w.folded != tf_w
                            ]
                            if (len(diffs) == 1
                                    and diffs[0][0].nfc != diffs[0][0].folded
                                    and min(len(diffs[0][0].folded), len(diffs[0][1])) <= 3):
                                continue
                        obs_parts = []
                        tgt_parts = []
                        for w, tn, tf_w in zip(span.words, target_nfc_tokens, target_folded_tokens):
                            if w.nfc == w.folded:
                                obs_parts.append(w.folded)
                                tgt_parts.append(tf_w)
                            else:
                                obs_tones = _word_tones(w.nfc)
                                if not obs_tones:
                                    obs_parts.append(w.nfc)
                                    tgt_parts.append(_strip_tones(tn))
                                elif w.folded != tf_w and obs_tones == _word_tones(tn):
                                    # Same explicit tone on a differing syllable (e.g. vowel
                                    # transposition after TY14 tone normalization: đọa vs đạo,
                                    # thỷu vs thủy): keep vowel shapes/đ, allow carrier shift.
                                    obs_parts.append(_strip_tones(w.nfc))
                                    tgt_parts.append(_strip_tones(tn))
                                else:
                                    obs_parts.append(w.nfc)
                                    tgt_parts.append(tn)
                        eff_obs = " ".join(obs_parts)
                        eff_tgt = " ".join(tgt_parts)
                    else:
                        eff_obs, eff_tgt = observed, target
                    nfc_limit = 1 if dist == 1 else dist + 1
                    nfc_dist = thresholded_osa_distance(eff_obs, eff_tgt, nfc_limit)
                    if (dist == 1 and nfc_dist >= 2) or nfc_dist >= dist + 2:
                        continue
                    if dist == 1 and cand_count > 1:
                        accent_bonus = (
                            (eff_obs == observed and eff_tgt == target)
                            or thresholded_osa_distance(observed, target, 1) == 1
                        )
                has_marker = span.has_marker or (
                    form.form_type == "full" and form.entry.has_prefix
                )
                if form.form_type == "full":
                    base_score = (
                        70.0 if has_marker else 50.0
                    ) + (5.0 if form.entry.has_prefix else 0.0)
                else:
                    base_score = 65.0 if has_marker else 50.0

                score = base_score - dist * 10.0 + (1.0 if accent_bonus else 0.0)
                reasons = (
                    "fuzzy_verified",
                    f"dist_{dist}",
                ) + (("marker",) if has_marker else ())
                if span.is_extension_of is not None:
                    reasons = reasons + ("extension_recovery",)

                v_cand = Candidate(
                    entry=form.entry,
                    start=span.start,
                    end=span.end,
                    path="fuzzy",
                    cost=dist,
                    score=score,
                    context_marker=has_marker,
                    reasons=reasons,
                    body_start=span.words[0].start if span.joined else None,
                )
                verified_fuzzy.append(v_cand)

        if verifications_exhausted:
            break

    # Build budget trace
    any_exhausted = bool(
        spans_exhausted
        or postings_exhausted
        or verifications_exhausted
        or candidates_per_span_exhausted
    )

    exhausted_map = ExhaustedDict(
        {
            "fuzzy_spans": spans_exhausted,
            "postings": postings_exhausted,
            "verifications": verifications_exhausted,
            "candidates_per_span": candidates_per_span_exhausted,
        }
    )

    budget_trace: dict[str, Any] = {
        "counts": {
            "fuzzy_spans": len(spans),
            "postings": postings_count,
            "verifications": verifications_count,
            "candidates_per_span": max_cands_in_span,
        },
        "limits": {
            "fuzzy_spans": config.max_fuzzy_spans,
            "postings": config.max_postings,
            "verifications": config.max_verifications,
            "candidates_per_span": config.max_candidates_per_span,
        },
        "exhausted": any_exhausted,
        "exhaustion_flags": dict(exhausted_map),
    }

    # If search was truncated, determine suspicious exact prefixes to abstain
    suspicious_to_abstain: list[Candidate] = []
    if any_exhausted:
        # If budget was exhausted, any exact candidate with an unexplained tail
        # could not be resolved against longer competitors and must be abstained
        suspicious_to_abstain = [c for c in suspicious_exact if c.field in exhausted_fields]

    return (
        retrieved_fuzzy,
        verified_fuzzy,
        budget_trace,
        exhausted_fields,
        suspicious_to_abstain,
    )
