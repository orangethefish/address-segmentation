"""Dictionary-constrained typing hypotheses; never rewrite the original address.

Decode only supported Telex/VNI shapes and tone placements. Tone and shape evidence
must agree with the candidate; absent accents remain unspecified. Compact matching
removes whitespace only, never punctuation or numeric separators. These paths use
hash lookups and share the recovery span, postings, and verification budgets.
"""
from bisect import bisect_left
from dataclasses import dataclass
import re
import unicodedata
from typing import Any

from address_segmentation.catalog import Catalog

from address_segmentation.approximate import CandidateSpan
from address_segmentation.model import Candidate, MatcherConfig
from address_segmentation.normalize import Token, fold_accents, normalize_nfc, preserves_compact_accents
from address_segmentation.retrieve import accepts_marker

TONES = dict(zip('sfrxj', '\u0301\u0300\u0309\u0303\u0323'))
TONE_MARKS = frozenset(TONES.values())
VNI_TONES = dict(zip('12345', '\u0301\u0300\u0309\u0303\u0323'))
SHAPES = {'telex': {'dd': 'đ', 'aa': 'â', 'aw': 'ă', 'ee': 'ê',
                    'oo': 'ô', 'ow': 'ơ', 'uw': 'ư'},
          'vni': {'d9': 'đ', 'a6': 'â', 'a8': 'ă', 'e6': 'ê',
                  'o6': 'ô', 'o7': 'ơ', 'u7': 'ư'}}


@dataclass(frozen=True)
class Hypothesis:
    text: str
    tone: str | None
    changed: bool


NON_VIETNAMESE_ENDING = re.compile(r"(?:[bdfgjklqrsvwxz]|[bcdfghjklmnpqrstvwxyz][cmpt])$")
VNI_INNER_TONE = re.compile(r"(?<=[aeiouy])[1-5](?=(?:ch|ng|nh|[cmnpt])$)")
TELEX_INNER_TONE = re.compile(
    r"[aeiouy]w?([sfrxj])(?=(?:w?(?:ch|ng|nh|[cmnpt])|w|[aeiouy]{1,2}(?:ch|ng|nh|[cmnpt])?)$)"
    r"|[aeiouy]w?n([sfrxj])(?=[gh]$)"
    r"|[aeiouy]w?c([sfrxj])(?=h$)"
)


def decode_token(text: str, mode: str) -> Hypothesis:
    text = unicodedata.normalize('NFC', text).casefold()
    changed = False
    tone = None
    table = TONES if mode == 'telex' else VNI_TONES
    if len(text) > 2 and text[-1] in table:
        prefix = text[:-1]
        folded_prefix = prefix if prefix.isascii() else fold_accents(prefix)
        if any(c in folded_prefix for c in 'aeiouy'):
            tone = table[text[-1]]
            text = prefix
            changed = True
    elif mode == "vni" and (inner := VNI_INNER_TONE.search(text)):
        tone = table[inner[0]]
        text = text[:inner.start()] + text[inner.end():]
        changed = True
    elif mode == "telex" and len(text) > 2:
        folded = text if text.isascii() else fold_accents(text)
        if len(folded) == len(text) and (inner := TELEX_INNER_TONE.search(folded)):
            group_idx = inner.lastindex
            tone = table[inner.group(group_idx)]
            text = text[:inner.start(group_idx)] + text[inner.end(group_idx):]
            changed = True
    for raw, composed in SHAPES[mode].items():
        if raw in text:
            text = text.replace(raw, composed)
            changed = True
    return Hypothesis(text, tone, changed)


def compatible(hypothesis: Hypothesis, target: str) -> bool:
    observed = unicodedata.normalize('NFD', hypothesis.text)
    target_nfd = unicodedata.normalize('NFD', target)
    # Both an already composed tone and a residual tone must agree with the label.
    required = {c for c in observed if c in TONE_MARKS}
    if hypothesis.tone:
        required.add(hypothesis.tone)
    if required and required != {c for c in target_nfd if c in TONE_MARKS}:
        return False
    # Explicit shape/stroke evidence must exist in the canonical syllable.
    for shape in ('\u0302', '\u0306', '\u031b', 'đ'):
        if observed.count(shape) > target_nfd.count(shape):
            return False
    return fold_accents(hypothesis.text) == fold_accents(target)


def _exact_typing_match(hypotheses: list[Hypothesis], target: tuple[str, ...]) -> bool:
    """Return True when every decoded word matches target tones and shapes with none omitted."""
    for h, canonical in zip(hypotheses, target):
        obs_nfd = unicodedata.normalize('NFD', h.text)
        tgt_nfd = unicodedata.normalize('NFD', canonical)
        obs_tones = {c for c in obs_nfd if c in TONE_MARKS}
        if h.tone:
            obs_tones.add(h.tone)
        if obs_tones != {c for c in tgt_nfd if c in TONE_MARKS}:
            return False
        for shape in ('\u0302', '\u0306', '\u031b', 'đ'):
            if obs_nfd.count(shape) != tgt_nfd.count(shape):
                return False
    return True


# Raw keystrokes for structural words only. Label spelling is still verified
# against the inventory, and a literal dictionary word wins over an alias.
TYPED_MARKERS = {
    "phuwowngf": "phường", "phuongf": "phường", "dduwowngf": "đường",
    "duwowngf": "đường", "thanhf": "thành", "phoos": "phố", "tinhr": "tỉnh",
    "xax": "xã", "ngox": "ngõ", "ngachs": "ngách", "kieetj": "kiệt", "hemr": "hẻm",
    "phu7o7ng2": "phường", "d9u7o7ng2": "đường", "thanh2": "thành",
    "pho61": "phố", "tinh3": "tỉnh", "xa4": "xã",
    "ngo4": "ngõ", "ngach1": "ngách", "kie6t5": "kiệt", "hem3": "hẻm",
    # Common mid-word Telex marker variants
    "phuwownfg": "phường", "phuwowfng": "phường", "phuowngf": "phường",
    "phuownfg": "phường", "phuowfng": "phường", "phuonfg": "phường", "phuofng": "phường",
    "dduwownfg": "đường", "dduwowfng": "đường", "dduowngf": "đường",
    "dduownfg": "đường", "dduowfng": "đường", "duwownfg": "đường", "duwowfng": "đường",
    "thanfh": "thành", "thafnh": "thành", "phoso": "phố",
    "tinrh": "tỉnh", "tirnh": "tỉnh",
    "ngacsh": "ngách", "ngasch": "ngách", "kieejt": "kiệt", "herm": "hẻm",
}

FUSED_TELEX_MARKERS = (
    ("phuwowng", "f", "phường"),
    ("phuowng", "f", "phường"),
    ("phuong", "f", "phường"),
    ("dduwowng", "f", "đường"),
    ("dduowng", "f", "đường"),
    ("duwowng", "f", "đường"),
    ("tinh", "r", "tỉnh"),
    ("phoo", "s", "phố"),
    ("xa", "x", "xã"),
)

TYPING_JOINED_PREFIXES = (
    ("p", "ward", "p"),
    ("x", "ward", "x"),
    ("t", "province", "t"),
    ("dd", "street", "d"),
    ("d", "street", "d"),
)


def typed_markers(tokens, catalog):
    result = []
    for token in tokens:
        marker = TYPED_MARKERS.get(token.nfc)
        if marker and not catalog.window_lengths(token.folded):
            token = Token(token.text, marker, fold_accents(marker), token.start, token.end)
        elif not marker and len(token.text) > 5 and token.text.isascii() and not catalog.window_lengths(token.folded):
            split_done = False
            if not token.text.islower():
                # A raw marker can be joined to a capitalized compact name.
                for raw, canonical in TYPED_MARKERS.items():
                    n = len(raw)
                    if token.nfc.startswith(raw) and len(token.text) > n and token.text[n].isupper():
                        cut = token.start + n
                        result.append(Token(token.text[:n], canonical, fold_accents(canonical), token.start, cut))
                        token = Token(token.text[n:], token.nfc[n:], token.folded[n:], cut, token.end)
                        split_done = True
                        break
            if not split_done:
                # Fused Telex marker where marker + level-tone body pushed the
                # marker tone to the end (e.g. phuwowngsownf, tinhhuwngr, tinhgiar).
                for prefix, tone_ch, canonical in FUSED_TELEX_MARKERS:
                    n = len(prefix)
                    if (len(token.nfc) > n + 2 and token.nfc.startswith(prefix)
                            and token.nfc.endswith(tone_ch)):
                        stem = token.nfc[n:-1]
                        if stem.isalpha():
                            decoded = decode_token(stem, "telex")
                            if decoded.tone is None and catalog.window_lengths(fold_accents(decoded.text)):
                                cut = token.start + n
                                result.append(Token(token.text[:n], canonical, fold_accents(canonical), token.start, cut))
                                token = Token(token.text[n:], stem, stem, cut, token.end)
                                split_done = True
                                break
            if not split_done:
                # Lowercase raw marker joined to a Telex/literal body word.
                for raw, canonical in TYPED_MARKERS.items():
                    n = len(raw)
                    if n >= 4 and len(token.nfc) > n + 1 and token.nfc.startswith(raw):
                        rest = token.nfc[n:]
                        if rest.isalpha():
                            decoded = decode_token(rest, "telex")
                            if catalog.window_lengths(fold_accents(decoded.text)):
                                cut = token.start + n
                                result.append(Token(token.text[:n], canonical, fold_accents(canonical), token.start, cut))
                                token = Token(token.text[n:], rest, rest, cut, token.end)
                                break
        result.append(token)
    return result


class TypingIndex:
    def __init__(self, catalog: Catalog) -> None:
        self.compact = {}
        self.words = {}
        self.max_length = 0
        for entry in catalog.entries:
            forms = {entry.nfc_tokens: entry.folded_tokens,
                     entry.body_nfc_tokens: entry.body_folded_tokens}
            for words, folded_words in forms.items():
                if not words:
                    continue
                key = ''.join(folded_words)
                # Include mixed names, but never compact an all-numeric
                # label or a slash code. Short provinces need a verified tone.
                if not key.isalnum() or not any(c.isalpha() for c in key):
                    continue
                if len(key) < 4 and not (len(key) == 3 and
                        (entry.field == "province" or any(c.isdigit() for c in key))):
                    continue
                self.max_length = max(self.max_length, len(key))
                record = (entry, words)
                if len(words) > 1 or len(key) >= 4:
                    self.compact.setdefault(key, []).append(record)
                self.words.setdefault(folded_words, []).append(record)


def recover_typing(
    address: str, span_data: tuple[list[CandidateSpan], bool, list[Candidate]],
    index: TypingIndex, config: MatcherConfig,
) -> tuple[list[Candidate], list[Candidate], dict[str, Any], set[str], list[Candidate]]:
    """Return retrieved, verified, budgets, exhausted fields, suspicious prefixes."""
    spans, exhausted, suspicious = span_data
    counts = dict(fuzzy_spans=len(spans), postings=0, verifications=0, candidates_per_span=0)
    limits = dict(fuzzy_spans=config.max_fuzzy_spans, postings=config.max_postings,
                  verifications=config.max_verifications, candidates_per_span=config.max_candidates_per_span)
    flags = {key: False for key in limits}
    flags['fuzzy_spans'] = exhausted
    fields = set(('street', 'ward', 'province')) if exhausted else set()
    retrieved, verified = [], []
    for span in spans:
        # A typing transformation compresses pairs and can remove at most
        # one terminal tone character per word. Anything longer cannot match.
        if len(span.folded_text) > 2 * index.max_length + 2 * len(span.words) - 1:
            continue
        words = [token.nfc for token in span.words]
        # Each mode tuple: (mode, records, hypotheses, field_hint, marker_word, joined, has_marker, dropped_d)
        modes = []
        compact = ''.join(token.folded for token in span.words)
        if config.enable_compact and 3 <= len(compact) <= index.max_length:
            modes.append(('compact', index.compact.get(compact, ()), None,
                          span.field_hint, span.marker_word, span.joined, span.has_marker, False))
        if config.enable_typing:
            for mode in ('telex', 'vni'):
                hypotheses = [decode_token(w, mode) for w in words]
                if any(h.changed for h in hypotheses):
                    key = tuple(fold_accents(h.text) for h in hypotheses)
                    records = index.words.get(key, ())
                    modes.append((mode, records, hypotheses,
                                  span.field_hint, span.marker_word, span.joined, span.has_marker, False))
                    # Dropped leading 'Đ' before a Telex/VNI street (e.g. 'awngj dung' -> 'Đặng Dung').
                    if (not records and not span.has_marker and not span.joined
                            and (span.field_hint is None or span.field_hint == "street")
                            and len(words) >= 2 and key[0][:1] in "aeiouy"):
                        dropped_records = index.words.get(("d" + key[0], *key[1:]), ())
                        if dropped_records:
                            dropped_h = [Hypothesis("đ" + hypotheses[0].text, hypotheses[0].tone, True), *hypotheses[1:]]
                            modes.append((mode, dropped_records, dropped_h,
                                          "street", None, False, False, True))
                    # One additional reading for literal doubled vowels mixed
                    # with encoded syllables. Do not enumerate all subsets.
                    if mode == "telex" and len(words) > 1 and any("oo" in w for w in words):
                        mixed = [Hypothesis(w, None, False) if "oo" in w and not h.tone else h
                                 for w, h in zip(words, hypotheses)]
                        if mixed != hypotheses and any(h.changed for h in mixed):
                            literal_key = tuple(fold_accents(h.text) for h in mixed)
                            modes.append((mode, index.words.get(literal_key, ()), mixed,
                                          span.field_hint, span.marker_word, span.joined, span.has_marker, False))
                # Lowercase 1-letter joined marker before Telex/VNI body (e.g. plaof cai, tquangr trij).
                if (not span.has_marker and not span.joined
                        and words[0].isascii() and len(words[0]) >= 3):
                    tail_hyps = hypotheses[1:]
                    tail_keys = tuple(fold_accents(h.text) for h in tail_hyps)
                    for m_prefix, m_field, m_word in TYPING_JOINED_PREFIXES:
                        if span.field_hint and span.field_hint != m_field:
                            continue
                        if len(words[0]) > len(m_prefix) + 1 and words[0].startswith(m_prefix):
                            head_h = decode_token(words[0][len(m_prefix):], mode)
                            split_hyps = [head_h, *tail_hyps]
                            if any(h.changed for h in split_hyps):
                                split_key = (fold_accents(head_h.text), *tail_keys)
                                split_records = index.words.get(split_key, ())
                                if split_records:
                                    modes.append((mode, split_records, split_hyps,
                                                  m_field, m_word, True, True, False))
        span_visited = 0
        for mode, records, hypotheses, m_field, m_word, m_joined, m_has_marker, is_dropped_d in modes:
            for entry, target in records:
                if counts['postings'] >= limits['postings'] or span_visited >= limits['candidates_per_span']:
                    flags['postings' if counts['postings'] >= limits['postings'] else 'candidates_per_span'] = True
                    fields.update((span.field_hint,) if span.field_hint else ('street', 'ward', 'province'))
                    break
                counts['postings'] += 1
                span_visited += 1
                counts['candidates_per_span'] = max(counts['candidates_per_span'], span_visited)
                if m_field and entry.field != m_field:
                    continue
                if not accepts_marker(entry, m_word):
                    continue
                if m_joined and target != entry.body_nfc_tokens:
                    continue
                if is_dropped_d and not target[0].startswith("đ"):
                    continue
                candidate = Candidate(entry, span.start, span.end, mode, score=0)
                retrieved.append(candidate)
                if counts['verifications'] >= limits['verifications']:
                    flags['verifications'] = True
                    fields.add(entry.field)
                    continue
                counts['verifications'] += 1
                if mode == 'compact':
                    # Must actually explain a changed word boundary, with no punctuation.
                    source = address[span.words[0].start:span.end]
                    if any(not (c.isalnum() or c.isspace() or unicodedata.category(c).startswith('M')) for c in source):
                        continue
                    # Never merge two distinct number groups (e.g. 1 2 -> 12).
                    if any(a[-1].isdigit() and b[0].isdigit()
                           for seq in (words, target) for a, b in zip(seq, seq[1:])):
                        continue
                    if tuple(fold_accents(w) for w in words) == tuple(fold_accents(w) for w in target):
                        continue
                    if not preserves_compact_accents(''.join(words), ''.join(target)):
                        continue
                elif len(target) != len(hypotheses) or not all(compatible(h, w) for h, w in zip(hypotheses, target)):
                    continue
                elif len(compact) < 5 and len(target) == 1 and len(target[0]) < 4 and not m_has_marker:
                    continue
                score = 60.0 if m_has_marker else 45.0
                if mode == 'compact' and ''.join(words) == ''.join(target):
                    score = 95.0 if m_has_marker else 85.0
                elif mode in ('telex', 'vni') and _exact_typing_match(hypotheses, target):
                    score += 2.0
                verified.append(Candidate(entry, span.start, span.end, mode, cost=1,
                    score=score, context_marker=m_has_marker,
                    reasons=(mode + '_verified',) + (('extension_recovery',) if span.is_extension_of else ())))
    return retrieved, verified, {'counts': counts, 'limits': limits, 'exhausted': any(flags.values()),
                                'exhaustion_flags': flags}, fields, [c for c in suspicious if c.field in fields]


def contradicts_tone(candidate: Candidate, tokens: list[Token]) -> bool:
    """Prevent ordinary edit deletion from overriding an explicit residual tone."""
    start = bisect_left(tokens, candidate.start, key=lambda token: token.start)
    end = bisect_left(tokens, candidate.end, lo=start, key=lambda token: token.start)
    window = tokens[start:end]
    words = [token.nfc for token in window if token.end <= candidate.end]
    targets = (candidate.entry.nfc_tokens, candidate.entry.body_nfc_tokens)
    if candidate.body_start is not None:
        for index, token in enumerate(window):
            if token.start <= candidate.body_start < token.end:
                words = words[index:]
                words[0] = normalize_nfc(token.text[candidate.body_start-token.start:]).casefold()
                break
        targets = (candidate.entry.body_nfc_tokens,)
    for target in targets:
        if len(target) > len(words):
            continue
        observed = words[-len(target):]
        for mode in ('telex', 'vni'):
            for word, canonical in zip(observed, target):
                h = decode_token(word, mode)
                if h.tone and fold_accents(h.text) == fold_accents(canonical):
                    # English plurals may be a literal final s. Restrict the
                    # exception to ASCII street names with a non-Vietnamese coda.
                    if (candidate.field == "street" and candidate.label.isascii()
                            and word == canonical + "s" and NON_VIETNAMESE_ENDING.search(canonical)):
                        continue
                    tones = {c for c in unicodedata.normalize('NFD', canonical) if c in TONES.values()}
                    if tones != {h.tone}:
                        return True
    return False
