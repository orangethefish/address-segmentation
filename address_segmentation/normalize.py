"""Text normalization, accent folding, and tokenization with source offsets."""

from collections.abc import Iterator
from dataclasses import dataclass
import re
import unicodedata


@dataclass(frozen=True, slots=True)
class Token:
    """A token with raw text, normalized forms, and character offsets in the source string."""

    text: str
    nfc: str
    folded: str
    start: int
    end: int


def is_base_alnum(c: str) -> bool:
    """Check if character is an alphanumeric base letter or digit, excluding underscore."""
    return c.isalnum() and c != "_"


def is_combining_mark(c: str) -> bool:
    """Check if character is a Unicode combining diacritical mark (category Mn, Mc, Me)."""
    return unicodedata.category(c).startswith("M")


def fold_accents(text: str) -> str:
    """Casefold and fold all Vietnamese and Latin diacritics, including đ/Đ -> d."""
    # Step 1: Normalize to NFC and casefold
    cf = unicodedata.normalize("NFC", text).casefold()
    if cf.isascii():
        return cf
    # Step 2: Replace Vietnamese d-stroke (đ -> d)
    cf = cf.replace("đ", "d")
    # Step 3: Decompose with NFD so combining diacritical marks separate
    nfd = unicodedata.normalize("NFD", cf)
    # Step 4: Filter out all combining diacritical marks (Unicode general category Mn)
    if len(nfd) >= 256:
        marks = {c for c in set(nfd) if unicodedata.category(c) == "Mn"}
        # A few vectorized replacements avoid a dictionary lookup for every
        # code point in a long string. Bound the number of passes.
        if len(marks) <= 8:
            stripped = nfd
            for mark in marks:
                stripped = stripped.replace(mark, "")
        else:
            stripped = nfd.translate(dict.fromkeys(map(ord, marks)))
    else:
        stripped = "".join(c for c in nfd if unicodedata.category(c) != "Mn")
    # Step 5: Return precomposed NFC form of the accent-stripped string
    return unicodedata.normalize("NFC", stripped)


def preserves_compact_accents(observed: str, target: str) -> bool:
    """Keep explicit accents at their character positions when spaces change."""
    def clusters(text: str) -> list[str]:
        result = []
        for char in unicodedata.normalize('NFD', text):
            if unicodedata.combining(char) and result:
                result[-1] += char
            else:
                result.append(char)
        return result

    left, right = clusters(observed), clusters(target)
    return len(left) == len(right) and all(
        fold_accents(a) == fold_accents(b) and set(a[1:]) <= set(b[1:])
        and (a[0] != 'đ' or b[0] == 'đ')
        for a, b in zip(left, right)
    )


_OLD_TONE_RE = re.compile(
    r"([oO])([àáảãạÀÁẢÃẠèéẻẽẹÈÉẺẼẸ])|(?<![qQ])([uU])([ỳýỷỹỵỲÝỶỸỴ])"
)
_OLD_TONE_MAP = {
    (first, second): toned_first + out_second
    for (base_first, base_second), toned_pairs in (
        (("o", "a"), (("à", "ò"), ("á", "ó"), ("ả", "ỏ"), ("ã", "õ"), ("ạ", "ọ"))),
        (("o", "e"), (("è", "ò"), ("é", "ó"), ("ẻ", "ỏ"), ("ẽ", "õ"), ("ẹ", "ọ"))),
        (("u", "y"), (("ỳ", "ù"), ("ý", "ú"), ("ỷ", "ủ"), ("ỹ", "ũ"), ("ỵ", "ụ"))),
    )
    for second_lower, toned_lower in toned_pairs
    for first in (base_first, base_first.upper())
    for second, out_second in ((second_lower, base_second), (second_lower.upper(), base_second.upper()))
    for toned_first in (toned_lower if first.islower() else toned_lower.upper(),)
}


def normalize_nfc(text: str) -> str:
    """Normalize string to Unicode NFC form with new-style Vietnamese tone placement."""
    nfc = unicodedata.normalize("NFC", text)
    if nfc.isascii():
        return nfc

    def replace(match: re.Match[str]) -> str:
        second = match.group(2) or match.group(4)
        if match.end() < len(nfc):
            nxt = nfc[match.end()]
            if nxt.islower() if second.islower() else nxt.isalpha():
                return match.group(0)
        first = match.group(1) or match.group(3)
        return _OLD_TONE_MAP[(first, second)]

    return _OLD_TONE_RE.sub(replace, nfc)


BASIC_TOKEN_PATTERN = re.compile(r"[^\W_]+(?:/[^\W_]+)*")


def _token_spans(text: str) -> Iterator[tuple[int, int]]:
    """Scan shared address/label boundaries without allocating normalized tokens."""
    n = len(text)
    if n >= 256 and (text.isascii() or not any(is_combining_mark(c) for c in set(text))):
        # The regex covers the same alphanumeric and slash boundaries when
        # every character is already a standalone letter, digit or delimiter.
        for match in BASIC_TOKEN_PATTERN.finditer(text):
            yield match.span()
        return
    i = 0

    while i < n:
        # Advance until we find a base alphanumeric character
        if not text[i].isalnum():
            i += 1
            continue

        token_start = i

        while i < n:
            # Consume segment: base alphanumeric characters and combining marks
            while i < n and (text[i].isalnum() or is_combining_mark(text[i])):
                i += 1

            # Check if followed by '/' and another base alphanumeric character
            if i < n and text[i] == "/" and i + 1 < n and text[i + 1].isalnum():
                i += 1  # consume slash and continue consuming next segment
            else:
                break

        yield token_start, i


def tokenize(text: str) -> list[Token]:
    """Tokenize original text with accurate source offsets, including NFD marks.

    Slash-connected forms remain whole (3/2 cannot match inside 53/2).
    """
    tokens: list[Token] = []
    forms: dict[str, tuple[str, str]] = {}
    for token_start, token_end in _token_spans(text):
        raw = text[token_start:token_end]
        if raw not in forms:
            nfc = normalize_nfc(raw).casefold()
            forms[raw] = nfc, fold_accents(nfc)
        nfc, folded = forms[raw]
        tokens.append(Token(raw, nfc, folded, token_start, token_end))
    return tokens


def tokenize_label(
    label: str, *, token_cache: dict[str, tuple[str, str]] | None = None,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Normalize labels without allocating source-offset Token objects.

    A catalog-local cache reuses repeated words while building one dictionary;
    it is discarded after construction and never caches request results.
    """
    nfc_words, folded_words = [], []
    for start, end in _token_spans(label):
        raw = label[start:end]
        forms = token_cache.get(raw) if token_cache is not None else None
        if forms is None:
            nfc = normalize_nfc(raw).casefold()
            forms = (nfc, fold_accents(nfc))
            if token_cache is not None:
                token_cache[raw] = forms
        nfc_words.append(forms[0])
        folded_words.append(forms[1])
    return tuple(nfc_words), tuple(folded_words)


HOUSE_NUMBER = re.compile(r"[0-9]+[a-z]?(?:/[0-9]+[a-z]?)*")
ATTACHED_NUMBER = re.compile(r"[0-9]+(?:/[0-9]+)*(?=[^\W\d_][^\W_])")
ATTACHED_LOT = re.compile(r"[a-zA-Z][0-9]+(?=[^\W\d_][^\W_])")
# Only replace punctuation in the matching view. Keep every source offset intact.
FIELD_SLASH = re.compile(r"(?<!\d)/|/(?!\d)")
FIELD_DASH = re.compile(r"(?<=\s)[–—-](?=\s)(?!\s*\d)")
DOTTED_CITY = re.compile(r"\b[tT]\.[pP]\.")
HOUSE_PREFIXES = frozenset(("so", "ngo", "ngach", "hem", "kiet"))


# Consume one required space. The body also accepts whitespace, so a second
# greedy run here would rescan it for every possible split if ')' is missing.
DELIVERY_NOTE = re.compile(r"\(\s*(?:gần|gửi từ|đối diện|cạnh)\s[^()]*\)\s*$", re.IGNORECASE)
LANDMARK = re.compile(r"(?<=[,;\n])[ \t]*(?:gần|đối diện|cạnh)[ \t][^,;\n]*(?=[,;\n])", re.IGNORECASE)
AFTER_LANDMARK = re.compile(r"\b(?:phường|phuong|xã|xa|tỉnh|tinh|thành phố|thanh pho|tp)\b|\bp\.", re.IGNORECASE)
CYRILLIC_INITIALS = re.compile(r"\b[A-ZАВЕКМНОРСТХ]{2,5}\b")
INITIAL_TRANSLATION = str.maketrans("АВЕКМНОРСТХ", "ABEKMHOPCTX")
REPEATED_BLOCK = re.compile(r"(?<![^\s,;])([^\s,;][^\n]{0,62}?[\s,;])\1{11,}")

# Bound the input before regex matching or Unicode normalization. Pasted
# noise can precede or follow an address, so preserve both ends.
INPUT_EDGE = 384
MAX_INPUT_CHARS = 2 * INPUT_EDGE + 1
MAX_RECOVERY_WORD_CHARS = 96
MAX_RECOVERY_TOKENS = 40
MAX_LITERAL_TOKENS = 60


def input_edges(address):
    """Keep whole words and prefer nearby component boundaries at both cuts."""
    head, tail = address[:INPUT_EDGE], address[-INPUT_EDGE:]

    def boundary(text):
        for i, ch in enumerate(text[:48]):
            if ch in ",;\n|":
                return i
        return next((i for i, ch in enumerate(text) if ch.isspace() or ch in ",;|"), len(text))

    left, right = boundary(head[::-1]), boundary(tail)
    # Fixed positions let diagnostics map suffix offsets back to the source.
    return head[:INPUT_EDGE-left] + " " * left + "," + " " * right + tail[right:]


def bound_repetitions(address, keep):
    """Bound work on pasted runs of identical, delimiter-terminated text.

    Keep enough copies to expose every dictionary window and top-K overflow.
    Blank the middle in place so offsets and both outer contexts survive.
    """
    def shorten(match):
        unit = match[1]
        removed = len(match[0]) - keep * len(unit)
        if removed <= 0:
            return match[0]
        return unit * (keep - 1) + " " * removed + unit

    return REPEATED_BLOCK.sub(shorten, address)


def split_house_prefix(address, tokens, catalog):
    # Only split a leading number or a number immediately after a house
    # prefix. Leave dictionary codes and single-letter house suffixes intact.
    for i in range(min(3, len(tokens))):
        first = tokens[i]
        lot = i > 0 and tokens[i-1].folded == "lo"
        if not lot and not first.text[0].isdigit():
            continue
        if (i and not lot and tokens[i-1].folded not in HOUSE_PREFIXES
                and not (i == 2 and tokens[0].folded == "so" and tokens[1].folded == "nha")):
            continue
        hit = (ATTACHED_LOT if lot else ATTACHED_NUMBER).match(first.text)
        if not hit or catalog.window_lengths(first.folded):
            continue
        suffix = first.text[hit.end():]
        folded_suffix = fold_accents(suffix)
        if (not catalog.window_lengths(folded_suffix) and suffix[0].isascii()
                and suffix[0].isalpha() and suffix[1].isupper()
                and (catalog.window_lengths(folded_suffix[1:]) or folded_suffix[1:] in ("duong", "pho"))):
            suffix, folded_suffix = suffix[1:], folded_suffix[1:]
        if not folded_suffix.isalpha() and not catalog.window_lengths(folded_suffix):
            continue
        cut = first.end - len(suffix)
        number = address[first.start:cut]
        tokens[i:i+1] = [
            Token(number, number.casefold(), number.casefold(), first.start, cut),
            Token(suffix, normalize_nfc(suffix).casefold(), folded_suffix, cut, first.end),
        ]
        break


def literal_edges(address, tokens):
    """Separate two bounded token windows without shifting character offsets."""
    half = MAX_LITERAL_TOKENS // 2
    cut = tokens[half].start
    return address[:cut] + "," + address[cut+1:], tokens[:half] + tokens[-half:]


# A capitalized marker can be glued to the preceding name, even a code
# ending in an uppercase letter ("Số 4CPhường ..."). Split before retrieval
# so a shorter literal such as "Quy Nhơn" cannot mask "Quy Nhơn Tây".
GLUED_MARKER = re.compile(r"(?:Phường|Phuong|Tỉnh|Tinh|Đường|Xã|Xa|Thành|Thanh|TP|P|Đ)$")


def split_trailing_markers(address, tokens, catalog):
    result = []
    for i, token in enumerate(tokens):
        if len(token.text) < 2 or not token.folded.endswith(("phuong", "tinh", "duong", "xa", "thanh", "p", "d")):
            result.append(token)
            continue
        hit = GLUED_MARKER.search(unicodedata.normalize("NFC", token.text))
        if (not hit or not hit.start() or catalog.window_lengths(token.folded)
                or (hit[0] in ("TP", "P", "Đ") and not address.startswith(".", token.end))
                or (hit[0] in ("Thành", "Thanh") and
                    (i + 1 >= len(tokens) or tokens[i+1].folded != "pho"
                     or not address[token.end:tokens[i+1].start].isspace()))):
            result.append(token)
            continue
        # Marker initials are single code points even in NFD. Locate the
        # capital in the original token to retain decomposed accent offsets.
        cut = token.start + token.text.rfind(hit[0][0])
        if cut <= token.start or address[cut-1] == "/":
            result.append(token)
            continue
        for start, end in ((token.start, cut), (cut, token.end)):
            text = address[start:end]
            nfc = normalize_nfc(text).casefold()
            result.append(Token(text, nfc, fold_accents(nfc), start, end))
    return result


def adjacent_swaps(word):
    for i in range(1, len(word)):
        if word[i-1] != word[i]:
            yield word[:i-1] + word[i] + word[i-1] + word[i+1:]


def has_dashed_swap(words, catalog):
    """Keep a literal internal dash available for subsequent edit verification."""
    for i, word in enumerate(words):
        if word.isalpha() and 2 <= len(word) <= 20:
            for swap in adjacent_swaps(word):
                entries = catalog.lookup_body_folded(words[:i] + (swap,) + words[i+1:])
                if any(any(mark in e.canonical_label for mark in "-–—") for e in entries):
                    return True
    return False


def address_view(address: str, catalog):
    """Separate components without changing label tokenization or source positions."""
    address = address.replace("\u00d0", "Đ").replace("\u00f0", "đ")
    if "(" in address and address.count(",") >= 2:
        address = DELIVERY_NOTE.sub("", address)
    if "|" in address:
        address = address.replace("|", ",")
    # An explicitly delimited landmark is a reference, not another field.
    # Blank it without moving the remaining source spans.
    def blank_landmark(match):
        marker = AFTER_LANDMARK.search(match[0])
        end = marker.start() if marker else len(match[0])
        return " " * end + match[0][end:]

    address = LANDMARK.sub(blank_landmark, address)
    if any("А" <= c <= "Я" for c in address):
        # OCR sometimes mixes scripts in initials ("ТP. НN"). Preserve
        # literal dictionary keys and avoid transliterating arbitrary names.
        address = CYRILLIC_INITIALS.sub(
            lambda m: m[0] if catalog.window_lengths(m[0].casefold()) else m[0].translate(INITIAL_TRANSLATION),
            address)
    if "." in address:
        address = DOTTED_CITY.sub("TP. ", address)
    # Keep literal labels that contain punctuation, e.g. Bà Rịa - Vũng Tàu.
    cuts = {m.start() for m in FIELD_DASH.finditer(address)}
    if "/" in address:
        cuts.update(m.start() for m in FIELD_SLASH.finditer(address))
    tokens = split_trailing_markers(address, tokenize(address), catalog)
    split_house_prefix(address, tokens, catalog)
    if cuts:
        for i, token in enumerate(tokens):
            if "/" in token.folded:
                # "12A/5" is a house number. Keep "Le/Loi" available to
                # the ordinary one-edit path if it spells a catalog name.
                at_end = i+1 == len(tokens) or any(c in address[token.end:tokens[i+1].start] for c in ",;\n")
                if HOUSE_NUMBER.fullmatch(token.folded) or (
                        at_end and token.folded.count("/") == 1
                        and catalog.lookup_body_folded(tuple(token.folded.split("/")))):
                    cuts.difference_update(range(token.start, token.end))
            # Check the body of a joined street marker before treating a
            # dash in its literal name as a field boundary.
            starts = [token.folded]
            if token.folded.startswith("duong"):
                starts.append(token.folded[5:])
            for word in starts:
                for size in catalog.window_lengths(word):
                    if i + size > len(tokens):
                        continue
                    window = tokens[i:i+size]
                    words = (word, *(t.folded for t in window[1:]))
                    entries = catalog.lookup_body_folded(words)
                    if any(any(mark in e.canonical_label for mark in "/-–—") for e in entries):
                        cuts.difference_update(range(token.start, window[-1].end))
                    elif (2 <= size <= 8 and len(tokens) <= MAX_RECOVERY_TOKENS
                          and FIELD_DASH.search(address, token.end, window[-1].end)
                          and not any(c in address[token.end:window[-1].start] for c in ",;\n/")
                          and has_dashed_swap(words, catalog)):
                        cuts.difference_update(range(token.start, window[-1].end))
        if cuts:
            address = "".join("," if pos in cuts else c for pos, c in enumerate(address))
            tokens = split_trailing_markers(address, tokenize(address), catalog)
            split_house_prefix(address, tokens, catalog)
    return address, tokens
