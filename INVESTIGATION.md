# Codebase & Test-Coverage Investigation

- **Date:** 2026-11-30
- **Scope:** Read-only audit of `address_segmentation/`, `tests/`, `benchmarks/generate.py`, `tools/`, `testcases/1/`, and `teacher-info/v2_2_level_address/`. No matcher code or tests were modified.
- **Question:** Did the codebase and test suite prepare for as many possible user inputs as possible, and what cases might they miss?

## Executive Summary

The implementation cleanly handles canonical addresses, Unicode NFC/NFD composition, accent folding (`đ`/`Đ` → `d`), explicit administrative prefixes (`Đường`, `Đ.`, `Phường`, `P.`, `Xã`, `X.`, `Thị trấn`, `TT.`, `Thành phố`, `TP.`, `Tỉnh`, `T.`), separated and TitleCase joined markers, slash street names vs. numeric house numbers, basic abbreviations/initials, non-overlapping cross-field conflict resolution, and conservative ambiguity abstention. All **170 existing unit tests pass** (`python3 -m unittest discover -s tests -q`), and all **200 cases** in [teacher-info/v2_2_level_address/public.json](teacher-info/v2_2_level_address/public.json) match cleanly.

However, **probes against the codebase's own dictionaries and pipeline trace reveal concrete user-input gaps, scaling blind spots, and internal logic bugs**:

1. **Unrecognized prefixes, 3-level administrative terms, and house/alley formats** (`Phố`, `Hẻm`, `Ngõ`, `Ngách`, `Kiệt`, `Đại lộ`, `Quốc lộ`, `Quận`/`Huyện`/`TX.`, alphanumeric house numbers like `12A` or `103/4/2A`, and attached digits like `123Lê Lợi`) fail recovery whenever typos, compact words, or cross-field homonyms appear.
2. **Cross-field leakage past explicit markers**: Exact/folded bare lookups do not suppress matches that immediately follow an explicit marker belonging to a *different* field (e.g., `"Phường An"` returns `street: "An"` when `"An"` is in `streets`).
3. **`TPHCM`-style joined initials and non-TitleCase joined markers**: Joined markers followed by initials (`TPHCM`, `TPHN`, `TPĐN`, `PBT`) are never checked in `_retrieve_joined`, and lowercase/ALL-CAPS single-letter joined markers (`pMinh Ahn`, `PMINH AHN`, `ĐLE LOJ`, `ĐLÊLỢI`) are blocked from recovery.
4. **Numeric streets colliding with house numbers**: Because bare numeric `street` candidates are permitted without `Đường` while `public_list_street.txt` contains `"1"`, `"12"`, and `"Số 1"`, natural addresses like `"12 Lê Duẩn"` or `"Số 1 Lê Duẩn"` tie at score `100.0` and return `street: None`, while `"12 Phố Huế"` returns a false positive `"12"`.
5. **Scale-dictionary trigram heuristic & budget exhaustion (`23,800` streets)**: The `unique_grams[:3]` heuristic misses valid 2-edit typos (`"Đường Nguyne Tria"`) with zero budget exhaustion, while common Vietnamese surname prefixes trigger `candidates_per_span` (`32` when `enable_typing=True`) or `postings` (`12,000`) exhaustion on single-edit typos (`"Đường Nguyen Tria"`, `"Đường Nguyen Trau"`).
6. **Test suite blind spots**: The scale generator (`benchmarks/generate.py`) creates zero fuzzy, Telex/VNI, compact, or joined-marker cases, so scale recall and budget interactions on typos were never tested.

---

## 1. Baseline Checks Performed

| Check | Command / Method | Result |
| --- | --- | --- |
| Existing unit tests | `python3 -m unittest discover -s tests -q` | Passed: 170 tests in 5.572s |
| Tokenizer fast path vs. loop parity | Python sweep across Unicode `0x0..0x10FFFF` comparing `BASIC_TOKEN_PATTERN` vs. manual loop in `_token_spans` | Passed: 0 single-character discrepancies (plus verified short vs. `>=256`-char padded slices) |
| Teacher v2 public set | Evaluated all 200 addresses in `teacher-info/v2_2_level_address/public.json` with `AddressMatcher` | Passed: 200/200 complete matches |
| Diagnostic probes | 7 read-only Python probe runs against `AddressMatcher` using public, 23.8k-synthetic, and targeted minimal dictionaries | Confirmed all misses and bugs detailed in Sections 3–5 |

---

## 2. What Is Well Covered

- **API contracts & dictionary invariants** (`tests/test_foundation.py`, `tests/test_construction.py`, `tests/test_prepared.py`): Rejects non-string inputs, scalar strings passed as label lists, non-alphanumeric/blank labels, and corrupt prepared indexes; deduplicates entries; remains invariant to dictionary ordering; always returns a fresh 3-field result dictionary; maintains parity across `AddressMatcher`, `PreparedMatcher`, and exported `Group_01` standalone runtime.
- **Unicode & diacritic handling** (`address_segmentation/normalize.py`, `tests/test_foundation.py`, `tests/test_construction.py`): Correctly maps `đ`/`Đ` → `d`, handles both NFC and NFD decomposed combining marks in input and dictionaries, preserves character offsets back to raw input, and separates slash-joined numbers (`53/2` does not falsely match `3/2`).
- **Basic markers, abbreviations, and initials** (`address_segmentation/retrieve.py`, `tests/test_teacher_v2.py`, `tests/test_dataset_review.py`): Supports `Đường`/`Đ.`, `Phường`/`P.`, `Xã`/`X.`, `Thị trấn`/`TT.`, `Thành phố`/`TP.`, `Tỉnh`/`T.`; enforces ward/province administrative type compatibility; recognizes dictionary-derived province initials (`HN`, `HCM`, `TP.HCM`) and multi-word prefix abbreviations (`76 Pham V Chanh PCam L TPDa N`, `76 PVC P CL TP DN`).
- **Controlled recovery & ambiguity controls** (`tests/test_recovery.py`, `tests/test_typing.py`, `tests/test_selection.py`, `tests/test_dataset_review.py`): Recovers single-field OSA edits (`max_edits <= 2`), Telex/VNI terminal tone + contiguous shape pairs (`cungx`, `cung4`, `dduowcj`, `du7o7c5`), and whitespace splits/joins (`LeLoi`, `Le Lo i`) while keeping explicit literal and tone evidence intact; abstains on same-field ties, cross-field unmarked overlaps (`Hòa Bình`), and budget exhaustion while preserving independent exact fields.

---

## 3. Input Formats Missed by the Codebase

### 3.1 Markers, Prefixes, and 3-Level Administrative Structures

- **Unrecognized street and sub-unit prefixes (`Phố`, `Đại lộ`, `Quốc lộ`, `Ngõ`, `Hẻm`, `Ngách`, `Kiệt`, `Số nhà`, `Lô`, `Tầng`)**:
  - `STREET_PREFIX_PATTERNS` (`address_segmentation/catalog.py#L52-L57`) and `MARKER_ENDINGS["street"]` (`address_segmentation/retrieve.py#L43`) only include `đường`/`duong`/`đ`/`d`. Yet `public.json` and `public_list_street.txt` frequently use `Phố`, `Hẻm`, `Ngõ`, `Ngách`, `Kiệt`, `Đại lộ`, and `Quốc Lộ`.
  - When a user includes a typo, compact spacing, numeric body, or cross-field homonym after these prefixes without an additional `Đường` token, identification fails or becomes ambiguous:
    - `AddressMatcher(streets=["Lê Lợi"]).identify("Phố Le Loj")` → `street: None`
    - `AddressMatcher(streets=["Đường Số 8"]).identify("Phố Số 8")` → `street: None` (body `số 8` requires a recognized street marker per `retrieve.py#L403-L404`)
    - `AddressMatcher(streets=["Hòa Bình"], provinces=["Hòa Bình"]).identify("Phố Hòa Bình")` → `{'street': None, 'ward': None, 'province': None}`
    - `AddressMatcher(streets=["Yên Phụ"]).identify("PhốYên Phụ")` → `street: None`
    - `AddressMatcher(streets=public_streets, wards=public_wards, provinces=public_provinces).identify("Phố Ngco Khánh, P. Giảng Võ, TP Hà Nội")` → `street: None`
    - `"Kiệt 74 Vo Van Keit, Phường An Hải, Thành phố Đà Nẵng"` (against public dictionary) → `street: None`
    - `"Số nhà 56 Le Loj, Phường Bến Thành"`, `"Lô A Le Loj, Phường Bến Thành"`, `"Tầng 2 số 56 Le Loj, Phường Bến Thành"` → `street: None`
- **Multi-dot abbreviations (`T.P.`, `T.T.`, `Ph.`, `Phg`) and slash-joined markers (`P/1`, `Đ/Lê Lợi`, `TP/HCM`)**:
  - `_token_spans` splits at `.`, turning `"T.P."` into `("t", "p")` and `"T.T."` into `("t", "t")`. `find_preceding_marker` (`retrieve.py#L213-L270`) only inspects 2-token markers `("thành", "phố")` and `("thị", "trấn")`, so `"T.P."` falls back to 1-token `"p"` (a **ward** marker) and `"T.T."` falls back to 1-token `"t"` (a **province** marker). Thus `"T.P. Hồ Chí Mnh"` returns `province: None`, and `"Ph. Hải Tân"` / `"Phg Hải Tân"` fail to carry ward evidence (`None`).
  - `_token_spans` (`normalize.py#L55-L88`) retains `/` between alphanumerics, making `"TP/HCM"`, `"P/1"`, and `"Đ/Lê Lợi"` single indivisible tokens that return all `None` (and `"P/Bến Thành"` only works if bare `"Bến Thành"` is unambiguous without a marker).
- **Cross-field leakage past explicit markers**:
  - `retrieve_candidates` (`retrieve.py#L337-L440`) calls `find_preceding_marker(tokens, i, entry.field, address)` only for `entry.field`. If the preceding token is an explicit marker for a *different* field, `find_preceding_marker` returns `None`, so the bare entry is still retrieved with score `100.0`:
    - `AddressMatcher(provinces=["An Phú"]).identify("duong an phu")` → `province: "An Phú"`
    - `AddressMatcher(provinces=["Huế"], wards=["Phường Mỹ"], streets=["Hòa", "An"]).identify("Phường An")` → `street: "An"`
    - `AddressMatcher(streets=["Lê Lợi", "An"], wards=["Phường Bến Thành"], provinces=["Hà Nội"]).identify("Lê Lợi, Phường An, Hà Nội")` → `street: None` (bare `"An"` at `100.0` ties `"Lê Lợi"` at `100.0`, destroying the valid street)
    - `AddressMatcher(streets=["Lê Lợi"], wards=["Phường Hòa Bình"], provinces=["Hà Nội"]).identify("Lê Lợi, Đường Hòa Bình, Hà Nội")` → `ward: "Phường Hòa Bình"`
- **Legacy 3-level addresses containing `Quận` / `Huyện` / `Thị xã` / `Thành phố` districts**:
  - Many new 2-level wards in `teacher-info/v2_2_level_address/public_list_ward.txt` share names with former districts/cities (`Hoàn Kiếm`, `Ba Đình`, `Tây Hồ`, `Hải Châu`, `Sơn Trà`, `Nha Trang`, `Quy Nhơn`, `Long Xuyên`, `Thủ Dầu Một`, `Lào Cai`). Because district markers are ignored and cross-field markers do not suppress bare ward matches:
    - `AddressMatcher(wards=["Hoàn Kiếm"], provinces=["Hà Nội"]).identify("Quận Hoàn Kiếm, Thành phố Hà Nội")` → `ward: "Hoàn Kiếm"`
    - `AddressMatcher(wards=["Nha Trang"], provinces=["Khánh Hòa"]).identify("Thành phố Nha Trang, Tỉnh Khánh Hòa")` → `ward: "Nha Trang"`
- **Street or ward names beginning with marker words**:
  - Real names such as `"Xã Đàn"` (in `testcases/1/list_street.txt#L139`) or `"Xã Đường Lâm"` contain `Xã` or `Đường`. `extract_spans` (`approximate.py#L223-L233`) cuts unconditionally at `MARKER_FIELD_BY_ENDING` tokens within a segment, assigning the tail to the embedded token's field:
    - `AddressMatcher(streets=["Xã Đàn"], provinces=["Hà Nội"]).identify("123 Xa Dna, Hà Nội")` → `street: None`
    - `"123 Đường Xa Dna, Hà Nội"` → `street: None`
    - `AddressMatcher(wards=["Xã Đường Lâm"], provinces=["Hà Nội"]).identify("Xã Đường Lma, Hà Nội")` → `ward: None`

### 3.2 Joined Markers, Casing, Abbreviations, and Initials

- **`TPHCM`, `TPHN`, `TPĐN`, `PBT` (joined marker immediately before initials)**:
  - `_retrieve_joined` (`retrieve.py#L139-L194`) resolves joined markers against `lookup_body_folded` and `lookup_abbreviation_starts` (`retrieve.py#L515-L537`), **never** calling `lookup_province_initials` or `lookup_body_initials`.
  - While `"TP.HCM"` and `"TP HCM"` succeed, `"TPHCM"`, `"TPHN"`, `"TPĐN"`, `"PBT"`, and `"76 Pham V Chanh, P Ben T, TPHCM"` all return `None` for the joined-initial field.
- **Single-letter joined markers with non-TitleCase casing during recovery**:
  - `joined_markers` (`retrieve.py#L83, L112-L115`) requires `prefix.isupper() and suffix[0].isupper() and any(c.islower() for c in suffix[1:])` whenever `catalog is None` (used during `extract_spans`).
  - Consequently, lowercase or ALL-CAPS single-letter joined markers fail fuzzy/compact/typing recovery:
    - `"pMinh Ahn"`, `"PMINH AHN"`, `"ĐLE LOJ"`, `"Đle Loj"`, `"ĐLÊLỢI"`, `"Đlêlợi"` → all `None` (exact `"TPĐÀNẴNG"` passes via `compact` because `"tp"` has length 2).
- **Abbreviation limitations and false-positive noise matches**:
  - `Catalog.__init__` (`catalog.py#L220-L230`) restricts `abbreviation_starts` and `body_initials` to entries where `all(word.isalpha() for word in entry.body_folded_tokens)`. Thus alphanumeric abbreviations common in Vietnam (`"QL 13"`, `"QL13"`, `"Đường Q.L. 13"` for `"Quốc Lộ 13"`; `"CMT8"`, `"Đường Cách Mạng T8"` for `"Cách Mạng Tháng 8"`) fail (`None`).
  - Multi-word abbreviations require exact token count (`"Đường Nguyễn Minh Khai"` omitting `"Thị"` from `"Nguyễn Thị Minh Khai"` returns `None`).
  - Conversely, `lookup_body_initials` (`retrieve.py#L500-L512`) triggers on *any* alphabetic `token.folded` with `len >= 3` regardless of lowercase or accents. On the 23,800-street synthetic dictionary (`benchmarks/generate.py`), ordinary words like `"nha"` (`"Nhà"`) matched 8 street entries (`Nguyễn Hùng An`, `Nguyễn Hải An`, etc.); any dictionary with a single unique 3-word street matching `"nha"`, `"nam"`, `"cho"`, `"ngo"`, `"pho"`, etc. will produce false positives on noise text.

### 3.3 House Numbers, Numeric Streets, and Numeric Formatting

- **Attached house numbers (`"123Lê Lợi"`, `"56/33Nam Kỳ Khởi Nghĩa"`)**:
  - `_token_spans` merges adjacent digits and letters into single tokens (`"123lê"`, `"56/33nam"`), preventing exact, compact, and fuzzy matching (`None`).
- **Alphanumeric house numbers without `Đường` before street typos (`"12A Le Loj"`)**:
  - `extract_spans` (`approximate.py#L238-L242`) only skips tokens matching `token.folded.replace("/", "").isdigit()` or `"so"` followed by digits. `"12A Le Loj"` keeps `"12a"` inside the span, and `recover_fuzzy_candidates` (`approximate.py#L334`) aborts any span containing digits (`street: None`).
- **Bare numeric street names colliding with house numbers or district numbers**:
  - `public_list_street.txt` includes bare numeric entries `"1"` (L2), `"12"` (L3), and `"Số 1"`..`"Số 99"` (L266–284). Because `retrieve.py#L343-L344, L374` exempts `field == "street"` from requiring a marker on numeric names, bare house/district numbers tie with or override actual street names when testing against the public dictionary:
    - `"12 Lê Duẩn, Phường Bồ Đề, Thành phố Hà Nội"` → `street: None` (`"12"` ties `"Lê Duẩn"` at `100.0`)
    - `"Số 1 Lê Duẩn, Phường Bồ Đề, Thành phố Hà Nội"` → `street: None` (`"Số 1"` ties `"Lê Duẩn"`)
    - `"Ngõ 12 Lê Duẩn, Phường Bồ Đề, Thành phố Hà Nội"` → `street: None`
    - `"123 Lê Duẩn, Quận 1, Thành phố Hồ Chí Minh"` → `street: None` (`"1"` in `"Quận 1"` ties `"Lê Duẩn"`)
    - `"12 Phố Huế, Phường Bồ Đề, Thành phố Hà Nội"` → `street: "12"` (false positive)
    - `"Số 1 Đường Le Loj, Phường Bồ Đề, Thành phố Hà Nội"` → `street: "Số 1"` (exact `100.0` house number beats fuzzy `60.0` street)
- **Numeric formatting variations**:
  - Hyphen vs. slash (`"Đường 3-2"` for `"3/2"`), leading zero differences (`"Đường 03/02"`, `"P01"`, `"Phường 01"`, `"Số 461 ĐCD 5"` for `"ĐCD 05"`), number-word equivalence (`"Đường 3 Tháng 2"` vs. `"3/2"`), and trailing digits merged without space (`"ĐườngSố8"`, `"PhườngHàGiang1"`) all return `None`.

### 3.4 Separators, Punctuation, Comma-Less Multi-Field Inputs, and Noise

- **Non-comma delimiters (`-`, `/`, `|`, full-width `，`)**:
  - `COMPONENT_SEPARATOR` (`approximate.py#L39`) and exact window guards (`retrieve.py#L305`) only split on `,`, `;`, `\n`.
  - When combined with typos or compact names without explicit markers, recovery spans cross delimiters and fail:
    - `"56/33 Nam Ky Khoi Ngiha - Ben Thnah - Ho Chi Minh"` → `street: None, ward: None`
    - `"56/33 Nam Ky Khoi Ngiha | Ben Thnah | Ho Chi Minh"` → `street: None, ward: None`
    - `"56/33 Nam Ky Khoi Ngiha / Ben Thnah / Ho Chi Minh"` → `street: None, ward: None`
- **Comma-less, marker-less segments with typos or noise**:
  - `extract_spans` (`approximate.py#L245-L288`) only splits at `MARKER_FIELD_BY_ENDING` markers (and splits joined markers only among themselves), never cutting before exact bare matches, joined markers (`words = tokens[offset:right]`), or trailing parenthetical noise:
    - `"nguyen tria ben thanh ha noi"` (`wards=["Bến Thành"]` or with `"Phường Bến Thành"`) → `street: None`
    - `"phuong ben thanh ha noj"` → `province: None`
    - `"123 le loj ho chi minh"` → `street: None`
    - `"123 Le Loj PAn Phú"` → `street: None, ward: "Phường An Phú"`
    - `"56/33 Nam Ky Khoi Ngiha (gan cho), Ben Thanh"` → `street: None`
- **Invisible Unicode formatting characters inside words**:
  - Zero-width space (`\u200b`) is neither `isalnum()` nor combining mark (`M`), splitting tokens. By code inspection, placing `\u200b` inside a word (e.g., `Bến\u200bThành`) causes `recover_typing` (`typing.py#L162`) to reject the `compact` span because `\u200b` is neither `isalpha()`, `isspace()`, nor category `M`.

### 3.5 Telex, VNI, Loanwords, and Vietnamese Tone Placement

- **Non-final Telex/VNI keystrokes and short syllables**:
  - `decode_token` (`typing.py#L35-L48`) only peels a tone character from `text[-1]` and checks contiguous pairs in `SHAPES`. Typing variations supported by standard IMEs (Unikey/IBus) fail when they exceed fuzzy thresholds or hit short-name limits:
    - Probed failures: `"Đường Truongwf Sown"`, `"Đường D9u7o7ng2 Truowngf Son"`, `"Đường D9o46 Quyeen"`, `"Đường Le64 Loi5"`, `"Đường Lee Vanw Luowng"`, `"dduocwj"`, `"nguoiwf"` → `None`
    - By code inspection, standalone Telex `w` → `ư` (e.g., `hwng`, `tw`) is not in `SHAPES["telex"]`.
  - `TypingIndex.__init__` (`typing.py#L99`) skips entries with `len(key) < 4` or non-alphabetic tokens, leaving short words and alphanumeric bodies uncovered by typing recovery:
    - Probed failures: `"TP. Hues"`, `"Huếs"`, `"Đường Hoaf"` (bare `"Hòa"`) → `None`
  - `recover_typing` (`typing.py#L159-L169`) separates `compact` and `typing` into mutually exclusive branches, so by code inspection combined compact+typing (e.g., `"Le6Lo7i5"`, `"PhuongfBenThanh"`) is not decoded in a single pass.
- **English/loanword plural-`s` or double-letter typos blocked by `contradicts_tone`**:
  - `public_list_street.txt` includes foreign/English entries (`"UNIS Road"`, `"Export"`), and Vietnamese street dictionaries commonly contain `"Pasteur"`, `"Yersin"`, `"Calmette"`.
  - `contradicts_tone` (`typing.py#L180-L205`) rejects fuzzy candidates whenever a trailing `s`/`f`/`r`/`x`/`j` matches a different Telex tone than the canonical syllable's tone set (empty):
    - `"UNIS Roads"` → `None`
    - `"Pasteurr"` → `None`
    - `"Exports"` → `None`
- **Old vs. new Vietnamese tone placement (`Hòa`/`Hoà`, `Thủy`/`Thuỷ`)**:
  - `public_list_ward.txt` mixes new-style (`"Thủy Xuân"`, `"Hòa Bình"`) and old-style (`"Phú Thuỷ"`), and `public_list_street.txt` mixes `"Hòa Liên 9"` and `"Hoà Mỹ 6"`, `"Đặng Thuỳ Trâm"`.
  - Under a tone collision (`streets=["Hòa Bình", "Hóa Bình"]`), input `"Hoà Bình"` (explicit grave accent on `a`) fails `lookup_exact` (`"hoà" != "hòa"`), ties via `lookup_folded` (`"hoa binh"`), and abstains (`None`). Under `enable_fuzzy=False`, `preserves_compact_accents` (`typing.py#L68-L84`) would by inspection also reject `"PhúThủy"` against `"Phú Thuỷ"` because tone clusters sit on different base vowels.

---

## 4. Bugs & Algorithmic Edge Cases Found in the Implementation

1. **Scale trigram `[:3]` miss and `candidates_per_span` / `postings` exhaustion on 23,800 streets** (`address_segmentation/approximate.py#L339-L396`, `address_segmentation/matcher.py#L180-L185`):
   - Using `dicts = generate_synthetic_dictionaries(23800, 340, 34, random.Random(42))`:
     - **`"Đường Nguyne Tria"`** (2 edits from `"Nguyễn Trãi"`): `unique_grams[:3]` selects three noisy trigrams that exist in other dictionary entries (`exhausted: False`, `retrieved count: 2`), completely missing `"Nguyễn Trãi"` → `street: None`.
     - **`"Đường Nguyen Tria"`** (1-edit transposition): `"Nguyễn Trãi"` is retrieved and verified, **but** because `enable_typing=True` halves `max_candidates_per_span` to `32`, 32+ length-compatible `Nguyễn ...` entries saturate the span cap (`candidates_per_span_exhausted: True`), forcing `street: None`.
     - **`"Đường Nguyen Trau"`** (1-edit substitution): saturates `postings` (`12,000`) and `candidates_per_span` (`32`), forcing `street: None`.
2. **Incomplete `suspicious` prefix abstention** (`address_segmentation/approximate.py#L251-L254`):
   - `prefix = next((c for c in candidates_by_start.get(start, ()) if c.end < end ...), None)` only adds the *first* exact match at `start` to `suspicious`.
   - Verified probe: `AddressMatcher(streets=["An Phú", "An Phú Đông"], wards=["An Phú"], provinces=["Hà Nội"], config=MatcherConfig(max_postings=1)).identify("An Phú Dnog")` returns **`{'street': None, 'ward': 'An Phú', 'province': None}`** — `"An Phú"` in `wards` survives budget exhaustion because only `streets`' `"An Phú"` was recorded as suspicious.
3. **Cross-field & non-prefix-aligned fuzzy supersession gap** (`address_segmentation/select.py#L64-L82`):
   - `supersede_contained_prefixes` only allows recovered (`fuzzy`/`compact`/`telex`/`vni`) candidates to supersede strictly contained exact matches when `short.field == longer.field and short.start == longer.start`:
     - Typos in the *first* word when the suffix is also an entry (`AddressMatcher(streets=["Nguyễn Thị Minh Khai", "Minh Khai"]).identify("Nguyne Thi Minh Khai")`) return **`"Minh Khai"`** (`100.0`) instead of `"Nguyễn Thị Minh Khai"` (`60.0`).
     - Cross-field prefixes (`AddressMatcher(streets=["An Phú"], wards=["Phường An Phú Đông"]).identify("An Phú Dnog")`) return **`street: "An Phú"`** (`100.0`) instead of `ward: "Phường An Phú Đông"` (`55.0`).
     - Against the public dictionary (`"Bình Dương"` is in `public_list_ward.txt`), **`"461 ại lộ Bình Dương, Thành phố Hồ Chí Minh"`** returns **`ward: "Bình Dương"`** (`100.0`) instead of `street: "Đại lộ Bình Dương"` (`40.0`).
4. **Over-conservative `top_k` field nulling** (`address_segmentation/select.py#L120-L127`):
   - When `len(sorted_f) > config.top_k` (default `8`), `select_candidates` zeroes the entire field (`pruned_fields`) even when the top candidate scores `120.0` (exact + marker) and candidates #2–#9 are weak `30.0` `body_initials` noise hits. Verified probe: `"ABC BAN CAD DAD EAG GAH HAK KAL LAM, Đường Lê Lợi, Hà Nội"` returns `street: None` with `pruned_fields: ["street"]`.
5. **Conjunction ambiguity outside `và`** (`address_segmentation/retrieve.py#L542-L570`):
   - Marker propagation checks `conj_tok.nfc in ("và", "va")`, so intersections written with `&`, `-`, or `,` (`"Góc đường Lê Lợi & Trần Hưng Đạo, Phường 1"`, `"Ngã tư đường Lê Lợi - Trần Hưng Đạo, Phường 1"`, `"Đường Lê Lợi, Trần Hưng Đạo, Phường 1"`) score `120.0` vs `100.0` and return `"Lê Lợi"` instead of abstaining.

---

## 5. Gaps in the Existing Test Cases

| Test Area | What Is Tested | What Is Missing |
| --- | --- | --- |
| Scale recovery (`benchmarks/generate.py`, `tests/test_recovery.py`) | Small 14-case recovery fixture (`tests/fixtures/recovery-cases.jsonl`) and scale exact/accentless/collision/repeated/long-noise cases | **Zero** typos, Telex/VNI, compact words, or joined markers exist in the 23,800-street scale generator (`benchmarks/generate.py#L410-L643`), leaving the `[:3]` trigram miss and `candidates_per_span=32` exhaustion untested |
| Real-world street prefixes (`tests/test_teacher_v2.py`) | Unperturbed `public.json` (where `Phố`/`Hẻm`/`Ngõ`/`Kiệt` entries happen to be exact and damaged-letter streets happen to have `Đường` or unambiguous bodies) | Perturbed `Phố`/`Hẻm`/`Ngõ`/`Kiệt`/`Đại lộ`/`Quốc lộ` + typo/compact/shared name (`"Phố Hòa Bình"`, `"Phố Số 8"`, `"Kiệt 74 Vo Van Keit"`, `"12A Le Loj"`) |
| Abbreviations & initials (`tests/test_teacher_v2.py`, `tests/test_dataset_review.py`) | `"TP.HCM"`, `"HCM"`, `"HN"`, `"TPDa N"`, `"PCam L"`, `"76 PVC P CL TP DN"` | `"TPHCM"`, `"TPHN"`, `"PBT"`, `"T.P. Hồ Chí Minh"`, `"P/1"`, `"QL 13"`, `"CMT8"`, and negative noise-word controls against `body_initials` |
| Joined marker casing (`tests/test_teacher_v2.py`) | Exact lowercase `"pAn Phú"` and TitleCase recovery `"PMinh Ahn"` | Lowercase and ALL-CAPS recovery (`"pMinh Ahn"`, `"PMINH AHN"`, `"ĐLE LOJ"`, `"ĐLÊLỢI"`) |
| Numeric streets (`tests/test_recovery_review.py`, `tests/test_dataset_review.py`) | `"1 Lê Lợi"` vs `Phường 1`; `"Số 123"` vs `Đường số 123`; `"Phường 1 2"` | Numeric streets (`"1"`, `"12"`, `"Số 1"`) in `streets` colliding with house numbers (`"12 Lê Duẩn"`, `"Số 1 Lê Duẩn"`, `"Quận 1"`), `"3-2"`, `"03/02"`, `"Phường 01"` |
| Separators & structure (`tests/test_dataset_review.py`, `tests/test_recovery_review.py`) | `,`, `;`, `\n` boundaries; no-comma with explicit `"phuong"` marker | `-`, `/`, `\|`, `，` separators with typos; comma-less marker-less strings (`"nguyen tria ben thanh ha noi"`); attached house numbers (`"123Lê Lợi"`); cross-field marker leakage (`"Phường An"`) |
| Supersession & budgets (`tests/test_selection.py`, `tests/test_recovery.py`) | Same-field exact/fuzzy prefix (`An Phú` vs `An Phú Đông`); 1-entry `max_postings=1` | Cross-field fuzzy supersession, first-word typo with suffix match (`"Nguyne Thi Minh Khai"`), multi-candidate `suspicious` prefix exhaustion |
| Typing & tone rules (`tests/test_typing.py`) | Canonical Telex/VNI (`cungx`, `cung4`, `dduowcj`, `du7o7c5`), compact accents | Unikey-style tone-before-consonant / trailing shape keys (`huongwf`, `dduocwj`, `d9o46`), short `<4`-char words (`TP. Hues`), old vs. new tone placement collisions (`Hoà` vs `Hòa`/`Hóa`), English loanword plural-`s` (`UNIS Roads`) |
| Teacher v2 constructor robustness (`tests/test_teacher_v2.py`) | Reordered lists, empty lists `([], [], [])`, mutated return dicts | Unstripped blank lines in input dictionary lists (`public_list_street.txt` starts with a leading blank newline `\n`, relying on the notebook cell's `.strip()`) |

---

## 6. Recommended Priority Next Steps (Not Yet Implemented)

1. **High-impact retrieval/selection fixes**:
   - Support initials lookup (`lookup_province_initials` / `lookup_body_initials`) inside `_retrieve_joined` so `"TPHCM"`, `"TPHN"`, `"PBT"` match.
   - Guard bare exact/folded candidates in `retrieve_candidates` when immediately preceded by an explicit marker of a *different* field (or district marker when handling 3-level inputs), stopping `"Phường An"` → `street: "An"` and `"Quận Hoàn Kiếm"` → `ward: "Hoàn Kiếm"`.
   - Fix `extract_spans` (`approximate.py#L251`) to collect *all* overlapping suspicious exact prefixes at `start`, and extend `supersede_contained_prefixes` (`select.py#L74`) to handle non-prefix-aligned and cross-field verified longer matches.
   - Recognize `Phố` (and optionally strip leading `Hẻm`/`Ngõ`/`Ngách`/`Kiệt`/`Lô`/`Số nhà` + alphanumeric house numbers like `12A`, `103/4/2A`) in span extraction for recovery, and treat ` - `, ` / `, ` | ` as component split boundaries in `extract_spans`.
2. **Scale fuzzy reliability**:
   - Benchmark increasing/adaptive trigram coverage beyond `unique_grams[:3]` and avoid aborting recovery when the `max_candidates_per_span` cap trims low-overlap postings while a verified edit-distance-1 candidate was found (or pre-filter by length before counting postings).
3. **Regression tests**:
   - Add targeted unit cases in `tests/test_teacher_v2.py`, `tests/test_recovery.py`, and `tests/test_typing.py`, and add typo/Telex/compact/joined-marker cases to `benchmarks/generate.py` so scale runs test recovery recall as well as exact latency.
