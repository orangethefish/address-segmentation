# Lược Đồ Kiến Trúc & Luồng Thực Thi Step-by-Step (`main` @ `b5d593a`)

Tài liệu này giải thích chi tiết cơ chế hoạt động từng bước của bộ phân đoạn địa chỉ tiếng Việt ([`address_segmentation/`](../address_segmentation/matcher.py) và [`Group_01/Group_01.py`](../Group_01/Group_01.py) / [`Group_01/Group_01.ipynb`](../Group_01/Group_01.ipynb)) tại commit **`b5d593a`** (đã tích hợp toàn bộ bản vá Tầng 1 & Tầng 2 + tối ưu tốc độ lossless) thông qua **7 lược đồ Mermaid** và **1 ví dụ chạy tay xuyên suốt**.

---

## 1. Đóng Gói Bài Nộp & Chu Trình Sống (`Solution` ↔ `AddressMatcher`)

Script [`tools/build_submission.py`](../tools/build_submission.py) dùng AST (`SolutionScope`) để gom 9 module lõi thành **duy nhất 1 class `Solution`** (100% Python Standard Library), loại bỏ các hàm dev-only và `identify_with_trace`, rồi xuất ra [`Group_01/Group_01.py`](../Group_01/Group_01.py) và [`Group_01/Group_01.ipynb`](../Group_01/Group_01.ipynb) (7 code cells).

```mermaid
flowchart LR
    MODS["9 module lõi: normalize, model, catalog, retrieve, verify, select, approximate, typing, matcher"] --> BUILD["tools/build_submission.py (AST SolutionScope)"]
    BUILD --> OUT1["Group_01/Group_01.py"]
    BUILD --> OUT2["Group_01/Group_01.ipynb (7 code cells)"]
    OUT2 --> INIT["Cell 7 grader: Solution(list_province, list_ward, list_street)"]
    INIT --> SAN["sanitize(items): bỏ non-str, rỗng/rác, khử trùng NFC"]
    SAN --> AM["AddressMatcher(streets, wards, provinces)"]
    OUT2 --> CALL["Cell 7 grader: sol.process(s)"]
    CALL --> ID["AddressMatcher.identify(s)"]
    ID --> NORM_RET["Đổi None -> '' cho 3 key: street, ward, province"]
```

- **Phòng thủ khởi tạo & Triệt tiêu GC spike (`INIT01–05`, [`tools/build_submission.py#L18-L62`](../tools/build_submission.py#L18-L62))**: Vì `Solution(...)` chạy **ngoài** `try...except` của Cell 7 trong notebook chấm bài, `Solution.__init__` lọc trước `list_province`, `list_ward`, `list_street` bằng `sanitize(items)` (bỏ qua phần tử không phải `str`, chuỗi rỗng/khoảng trắng, chuỗi không có token chữ-số, và khử trùng theo `unicodedata.normalize("NFC", item)` giữ nguyên phần tử đầu tiên), đồng thời gọi `gc.collect()` ở cuối `__init__` để dọn rác xây dựng chỉ mục, giúp `process()` không bị giật Gen-2 GC. Cell 4 được `merge_imports()` gộp trùng sạch sẽ (10 dòng import stdlib).

---

## 2. Pha Khởi Tạo 3 Bộ Chỉ Mục Trong `__init__`

Khi khởi tạo `AddressMatcher` ([`matcher.py#L47-L63`](../address_segmentation/matcher.py#L47-L63)), hệ thống xây dựng bất biến (immutable) 3 cấu trúc chỉ mục dùng chung cho mọi truy vấn: `Catalog`, `ApproximateIndex`, và `TypingIndex`.

```mermaid
flowchart TD
    IN["Đầu vào: streets, wards, provinces"] --> VAL["_validated_field_forms (catalog.py#L121): kiểm tra str, không rỗng, có token"]
    VAL --> SORT["Sắp xếp theo ('province', 'street', 'ward') và gán entry_id ổn định"]
    SORT --> PB["extract_prefix_body: tách prefix_tokens & body_tokens (Phường, Xã, Đặc khu, ĐK, TT, TP, Tỉnh, Đường...)"]
    PB --> CAT_IDX["Catalog: 9 bảng tra cứu nhanh (kèm _abbreviation_starts_2)"]
    CAT_IDX --> APP["ApproximateIndex.__init__ (approximate.py#L312)"]
    APP --> TF["Tạo TargetForm (kèm _encode_char_stats: char_mask 27-bit, space_count, count_bits)"]
    TF --> GUARD{"Có chữ số hoặc Tỉnh 3 chữ?"}
    GUARD -- Có --> G_MAP["Lưu vào guarded (protected_tokens / short_province)"]
    GUARD -- Không --> REG["Lưu vào length_buckets, field_length_buckets, postings, và partitions (5 khối hoặc 7 khối khi len>=18, radius=2)"]
    TF --> BND["Xây bảng boundaries (mặt nạ #length) cho infer_components"]
    CAT_IDX --> TYP["TypingIndex.__init__ (typing.py#L200)"]
    TYP --> T_IDX["Xây hash compact (ghép liền không dấu cách) và words (chuỗi từ folded)"]
```

### Bảng tóm tắt các chỉ mục được dựng sẵn trong `__init__`
| Lớp | Thuộc tính chỉ mục | Khóa (Key) | Mục đích sử dụng |
|---|---|---|---|
| `Catalog` | `_exact_index` / `_body_exact_index` | `tuple[str, ...]` (NFC casefolded) | Khớp chính xác có dấu đầy đủ hoặc phần thân (`Bến Thành`) |
| `Catalog` | `_folded_index` / `_body_folded_index` | `tuple[str, ...]` (bỏ dấu, `đ→d`) | Khớp không dấu đầy đủ hoặc phần thân |
| `Catalog` | `_province_initials` | Chuỗi viết tắt chữ đầu (`"hn"`, `"hcm"`) | Nhận diện tỉnh/thành viết tắt chữ cái đầu |
| `Catalog` | `_abbreviation_starts` / `_abbreviation_starts_2` | `(số_từ, prefix 1 hoặc 2 ký tự)` | Chỉ mục viết tắt (backwards-compatible cho `PreparedCatalog`) |
| `Catalog` | `_body_initials` | Chữ đầu phần thân (`"ntmk"`, `"ql13"`, `"nvl"`) | Nhận diện viết tắt liền, mã đường chữ-số & lọc lossless tên nhiều từ |
| `Catalog` | `_unpadded_codes` | `(mã_chữ_hoa, số_bỏ_0_đầu)` | Khớp mã đường duy nhất bị mất số 0 (`ĐCD 5 → ĐCD 05`) |
| `ApproximateIndex` | `partitions` | `(field, len, radius, block_idx, substr)` | Truy xuất không mất nghiệm (`2k+1` khối; 7 khối khi `radius=2, len>=18`) |
| `ApproximateIndex` | `field_length_buckets` & `guarded` | `(field, len)` / `("0:30/4", ...)` | Khoanh vùng bucket theo từng trường & cách ly tên có số / tỉnh 3 chữ |
| `TargetForm` | `char_mask`, `space_count`, `count_bits` | Bitmask 27-bit + đếm khoảng trắng + unary 6-bit | Cắt tỉa lossless `O(1)` trước khi chạy `_passes_positional_bound` |
| `TypingIndex` | `compact` / `words` | Chuỗi liền không dấu cách / tuple từ folded | Khôi phục dính khoảng trắng, Telex và VNI trong `O(1)` |

---

## 3. Luồng Tổng Thể `AddressMatcher._execute_pipeline(address)`

Hàm điều phối trung tâm [`_execute_pipeline`](../address_segmentation/matcher.py#L117-L299) chạy tuần tự qua 7 bước từ chuỗi thô tới kết quả 3 trường:

```mermaid
flowchart TD
    S0["Input address (str)"] --> LEN{"len(address) >= 512?"}
    LEN -- Có --> BR["bound_repetitions (normalize.py#L200): nén khối lặp >= 12 lần bằng khoảng trắng"]
    LEN -- Không --> AV["Bước 1: address_view (normalize.py#L247) + chuẩn hóa dấu cũ/mới âm tiết mở"]
    BR --> AV
    AV --> EMPTY{"tokens rỗng hoặc max_tokens == 0?"}
    EMPTY -- Có --> RET0["Trả về None, None, None"]
    EMPTY -- Không --> TM["Bước 2: typed_markers (typing.py#L148) chuẩn hóa marker gõ Telex/VNI rời & dính"]
    TM --> IC["Bước 3: infer_components (approximate.py#L424) chèn dấu phẩy ảo cho no_comma"]
    IC --> SC["Bước 4 (Stage C): retrieve_candidates (retrieve.py#L384)"]
    SC --> FP{"Fast-Path? _is_full_exact_fast_path OR len(tokens) > 160 OR tắt fuzzy/typing"}
    FP -- Có --> SE["Bước 7 (Stage E): select_candidates (select.py#L144)"]
    FP -- Không --> ES["Bước 6a: extract_spans (approximate.py#L604)"]
    ES --> RF["Bước 6b: recover_fuzzy_candidates (dành 7/8 max_candidates_per_span)"]
    RF --> RT["Bước 6c: recover_typing (dùng ngân sách còn lại)"]
    RT --> CT["Lọc contradicts_tone (typing.py#L347) & chính sách cạn ngân sách (abstain)"]
    CT --> SE
    SE --> OUT["Trả về dict tươi: street, ward, province"]
```

### Diễn giải chi tiết từng bước trước Stage C
- **Bước 0 — `bound_repetitions`** ([`normalize.py#L200`](../address_segmentation/normalize.py#L200)): Khi chuỗi `>= 512` ký tự, các khối lặp `>= 12` lần liên tiếp được thay phần giữa bằng dấu cách để giữ nguyên character offset của phần đầu và cuối, chặn treo CPU trên input rác dài hàng chục nghìn ký tự.
- **Bước 1 — `address_view` & Chuẩn hóa dấu thanh cũ/mới (`TY14`)** ([`normalize.py#L76-L108,L247`](../address_segmentation/normalize.py#L76-L108)):
  - `normalize_nfc` (`L93`) chuyển dấu thanh kiểu cũ sang kiểu mới chỉ trên **âm tiết mở** (`Hoà→Hòa`, `Thuỷ→Thủy`, `ĐặngThuỳTrâm→ĐặngThùyTrâm`), đồng thời bảo vệ nghiêm ngặt âm tiết đóng (`Hoàn`, `Hoàng`, `Toản`, `Đoàn`) và `quỳ`/`quý`, giữ nguyên `Token.text`, offset và `CatalogEntry.canonical_label`.
  - Xóa cụm ghi chú giao hàng cuối chuỗi (`DELIVERY_NOTE`) nếu `count(",") >= 2`; đổi `|` → `,`; đổi `T.P.` (`DOTTED_CITY`) → `TP. `; cắt `FIELD_DASH` & `FIELD_SLASH` có bảo vệ nhãn từ điển (`Bà Rịa - Vũng Tàu`), số nhà (`12A/5`), cặp `Le/Loi`; gọi `tokenize` và `split_house_prefix` (`123Lê` → `123` + `Lê`).
- **Bước 2 — `typed_markers`** ([`typing.py#L148`](../address_segmentation/typing.py#L148)): Chuẩn hóa marker gõ Telex/VNI thô (`TYPED_MARKERS`), marker gõ dính/lệch (`FUSED_TELEX_MARKERS` như `phuwowngsownf`, `tinhhuwngr`, `phuwowngphanf`), và marker dính tên viết hoa (`PhuongfCamLe`).
- **Bước 3 — `infer_components`** ([`approximate.py#L424`](../address_segmentation/approximate.py#L424)): Khi `3 <= len(tokens) <= 18` và địa chỉ có tối đa 1 dấu tách thành phần, thử toàn bộ cách chia 3 trường khác nhau (`street`, `ward`, `province`). Bản cập nhật `b5d593a` nhận diện thêm marker tách rời (`Phường`, `P.`, `Tỉnh`, `TP.`) và marker dính (`PBình`, `PQuy`, `TPHồ`) trong `choices(left, right)` kèm bảo vệ 1 dấu phẩy để không xé đôi boundary match (`no_comma` đạt `600/600`).
- **Bước 5 — Fast-Path Gate (`FP02`)** ([`matcher.py#L74-L115`](../address_segmentation/matcher.py#L74-L115)): `_is_full_exact_fast_path` chạy thử `select_candidates` và **chỉ** tính độ phủ từ những ứng viên thực sự thắng chọn lọc (hoặc ứng viên không bị đè khi trường trả `None`), ngăn các mảnh thua cuộc khác trường (`Phường An` + `Phường Hà` phủ `123 An Ha`) chặn nhầm Stage D.

---

## 4. Chi Tiết Stage C: Truy Xuất Chính Xác, Không Dấu & Viết Tắt (`retrieve.py`)

Stage C ([`retrieve_candidates`](../address_segmentation/retrieve.py#L384-L862)) quét cửa sổ token trên toàn địa chỉ để tạo tập ứng viên nền tảng:

```mermaid
flowchart TD
    TOK["Duyệt từng vị trí token i và size trong catalog.window_lengths"] --> PI{"Len == 1 và là province_initials?"}
    PI -- Có --> GRD_PI{"Trần + sau 'Khu' hoặc trước >=7 chữ số (MF11-13)?"}
    GRD_PI -- Có --> SKIP_PI["Bỏ qua (chặn Đồng Tháp ảo)"]
    GRD_PI -- Không --> ADD_PI["Thêm province_initials (60 có marker / 30 trần)"]
    PI -- Không --> GRD{"Bị chặn bởi numeric_continuation hoặc Số 4A / Lô A5?"}
    GRD -- Có --> SKIP["Bỏ qua cửa sổ này"]
    GRD -- Không --> HYPH{"Đường số gạch nối 3-2 (NM02) hoặc ĐCD 5 (unpadded)?"}
    HYPH -- Có --> ADD_HY["Thêm candidate 3/2 hoặc ĐCD 05 (55 có marker / 40 trần)"]
    HYPH -- Không --> EX["Tra cứu 4 nhánh chính + embedded_marker + thưởng +5.0 follows_leading_house_or_alley (MF09)"]
    EX --> JND["Gọi _retrieve_joined: tách marker dính (ThànhphốĐà Nẵng, PHương An, ĐK, Đường3/2)"]
    JND --> LIM{"num_tokens <= 160?"}
    LIM -- Có --> ABB["Quét viết tắt lossless qua lookup_body_initials: name_abbreviation (55/40), body_initials (45/30), joined"]
    LIM -- Không --> CONJ
    ABB --> CONJ["Lan truyền marker qua liên từ và / & (conjunction_marker)"]
    CONJ --> DEDUP["Khử trùng theo (entry_id, start, end): ưu tiên exact > folded, giữ score cao nhất"]
```

### Cập nhật nổi bật ở Stage C (`b5d593a`)
- **Ưu tiên ngữ cảnh đường (`MF09`, `without_ward`)**: [`follows_leading_house_or_alley`](../address_segmentation/retrieve.py#L358) thưởng **`+5.0`** (`105.0` exact / `55.0` folded) cho ứng viên `street` trần đứng ngay sau số nhà đầu câu (`50 Quang Trung`) hoặc tiền tố hẻm/ngõ/ngách/kiệt (`Hẻm 50 Quang Trung`, `Kiệt 19 Điện Biên Phủ`), phá thế hòa với `ward` đồng âm.
- **Chống bẫy `Khu ĐT` / `ĐT <sđt>` (`MF11–13`)**: Bỏ qua `province_initials` 2 ký tự không marker (`ĐT`) khi đứng ngay sau `khu` hoặc ngay trước dãy số `>= 7` chữ số.
- **Mở rộng marker (`MK07`, `MK08`) & đường số (`NM02`)**: Hỗ trợ `Đặc khu` / `ĐK.` (chỉ nhận cặp `"đặc khu"`, không nhận `"khu"` đứng một mình), cho phép marker `Tỉnh` khớp `Thành phố Huế`, và map đường gạch nối `3-2` → `3/2` (hoặc `3 Tháng 2` khi có marker).
- **Tối ưu `scale_23.8k_exact` (`10.299 ms → 0.608 ms`)**: Tra cứu viết tắt qua `catalog.lookup_body_initials("".join(w[0] for w in observed))` (lossless 100%, thu hẹp bucket lớn nhất trên 23.8k đường từ `10,374` xuống `210`).

---

## 5. Chi Tiết Stage D1: Trích Span & Khôi Phục Typo OSA (`approximate.py` + `verify.py`)

```mermaid
flowchart TD
    ES["extract_spans (approximate.py#L604)"] --> SEG["Tách đoạn tại dấu , ; newline"]
    SEG --> NS["name_start: bỏ Số nhà, Hẻm, Ngõ, Ngách, Kiệt, Tầng, Lô, Ấp, KP + số + 1 chữ hoa"]
    NS --> CUT["Cắt theo marker + phát outer literal span cho 'xa'/'phuong' sau số nhà (MK12) + incomplete_candidates"]
    CUT --> RF["recover_fuzzy_candidates (approximate.py#L799)"]
    SIG -- Có --> GRD["Tra thẳng bảng guarded (radius = 1)"]
    RF --> SIG{"Có chữ số (protected_tokens) hoặc Tỉnh 3 chữ?"}
    SIG -- Không --> REG{"len >= 5?"}
    REG -- Không --> SKIP["Bỏ qua span quá ngắn"]
    REG -- Có --> GRP["candidate_groups: chọn nhỏ nhất giữa (2k - |delta| + 1) khối (5 hoặc 7 khối) và field_length_buckets"]
    GRD --> BND
    GRP --> BND["Lọc O(1) bitmask (_encode_char_stats) -> passes_edit_bounds -> shortlist <= max_candidates_per_span"]
    BND --> OSA["Xác minh thresholded_osa_distance (verify.py#L65: cắt tiền/hậu tố, limit=1 fast path, 3-row)"]
    OSA --> ACC["Kiểm tra preserves_compact_accents, closer_split & bộ lọc chống ảo giác dấu NFC (_word_tones / _strip_tones)"]
```

- **Bộ lọc chống ảo giác dấu NFC (`MF01`, `MF02`, `MF08`, `80 → 0` ảo giác)**: Khi cả `observed` và `target` đều có dấu tiếng Việt rõ ràng:
  1. Từ chối nếu `nfc_dist >= dist + 2` (chặn `Hà Đông → Hạ Long`).
  2. Từ chối nếu `dist == 1 and nfc_dist >= 2` (chặn `Tân Định → Tân Ninh`), **ngoại trừ** trường hợp hai từ khác nhau có cùng thanh điệu và chỉ dịch vị trí dấu trên cùng âm tiết gốc (`đọa↔đạo`, `lõa↔lão`, `khóe↔khéo`, `thỷu↔thủy` — kiểm tra bằng `_word_tones` và `_strip_tones`).
  3. Từ chối nếu `dist == 2` nhưng toàn bộ 2 lỗi dồn vào 1 âm tiết có dấu dài `<= 3` ký tự (chặn `Bến Thành → Tiến Thành`).
- **Tối ưu lossless `scale_23.8k_recovery` (`47.072 ms → 2.957 ms`)**: Kết hợp `field_length_buckets`, lọc bitmask O(1) `char_mask`/`space_count`/`count_bits`, phân mảnh 7 khối cho `radius == 2 and length >= 18`, và `thresholded_osa_distance` cắt tiền/hậu tố chung + tái sử dụng 3 hàng.

---

## 6. Chi Tiết Stage D2: Khôi Phục Compact / Telex / VNI & Ngân Sách (`typing.py`)

Trên cùng tập `spans` của `extract_spans`, [`recover_typing`](../address_segmentation/typing.py#L225-L344) chạy nối tiếp bằng phần ngân sách còn dư sau Stage D1:

```mermaid
flowchart TD
    SP["Từng CandidateSpan từ extract_spans"] --> M1["Chế độ compact: xóa dấu cách, tra index.compact -> điểm 95/85 hoặc 60/45"]
    SP --> M2["Chế độ telex / vni: decode_token (cuối âm + TELEX_INNER_TONE giữa âm)"]
    M2 --> PREF{"Marker 1 chữ thường dính Telex (plaof, tquangr) hoặc mất Đ Telex?"}
    PREF -- Có --> J_REC["Thử tách TYPING_JOINED_PREFIXES / phục hồi tiền tố Đ -> tra index.words"]
    PREF -- Không --> OO{"Mode telex và có từ chứa 'oo'?"}
    OO -- Có --> MIX["Thử thêm 1 biến thể giữ nguyên 'oo' (muwowngf toong)"]
    OO -- Không --> CMP["Kiểm tra compatible: dấu thanh và dấu mũ phải khớp canonical target"]
    MIX --> CMP
    J_REC --> CMP
    CMP --> SC2["Cấp điểm 60.0 (có marker) / 45.0 (trần) + 2.0 nếu _exact_typing_match, cost = 1"]
    SC2 --> CT["Hậu lọc contradicts_tone (typing.py#L347): chặn fuzzy xóa dấu Telex/VNI (trừ NON_VIETNAMESE_ENDING + 's')"]
    CT --> POL["Chính sách cạn ngân sách: hủy trường thuộc exhausted_fields và suspicious_to_abstain"]
```

### Bảng 4 Giới Hạn Ngân Sách Mặc Định (`MatcherConfig`)
| Tham số | Mặc định | Ý nghĩa & Hành vi khi chạm trần (`exhausted`) |
|---|---:|---|
| `max_fuzzy_spans` | `128` | Số span tối đa đưa vào Stage D; vượt trần sẽ đánh dấu toàn bộ 3 trường vào `exhausted_fields`. |
| `max_candidates_per_span` | `64` | Số ứng viên shortlist tối đa mỗi span (Stage D1 giữ tối đa `56`, Stage D2 dùng phần dư). |
| `max_postings` | `12,000` | Tổng số postings duyệt qua trên Stage D1 + D2; chạm trần sẽ dừng duyệt và abstain trường đang xét. |
| `max_verifications` | `2,048` | Tổng số lần gọi OSA / xác minh compact-telex-vni; chạm trần sẽ dừng và abstain trường bị ảnh hưởng. |
| `max_edits` | `2` | Bán kính chỉnh sửa tối đa cho OSA. |

---

## 7. Chi Tiết Stage E: Chọn Lọc Khớp Đồng Thời 3 Trường (`select.py`)

Stage E ([`select_candidates`](../address_segmentation/select.py#L144-L287)) phối hợp toàn cục các ứng viên sống sót qua 4 bước:

```mermaid
flowchart TD
    IN["Tất cả ứng viên verified có score >= min_score (10.0)"] --> SUP["supersede_contained_prefixes (select.py#L69): kiểm tra _has_conflicting_accents (SL05) trước khi cho folded dài xóa exact ngắn"]
    SUP --> TOPK{"Số ứng viên của 1 trường > top_k (8)?"}
    TOPK -- Không --> KEEP["Giữ nguyên tối đa 8 ứng viên/trường"]
    TOPK -- Có --> DOM{"Ứng viên #1 thắng rõ (> #2 + margin) hoặc lặp đồng nhất và không chồng lấn trường khác?"}
    DOM -- Có --> KEEP1["Chỉ giữ lại top 1 ứng viên"]
    DOM -- Không --> PRUNE["Hủy bảo thủ cả trường đó -> ghi vào pruned_fields"]
    KEEP --> COMBO["Duyệt tổ hợp (street, ward, province) không chồng lấn span (tối đa 9^3 = 729 tổ hợp)"]
    KEEP1 --> COMBO
    PRUNE --> COMBO
    COMBO --> BEST["Tính best_score và label_max_score cho từng (field, label hoặc None)"]
    BEST --> DEC{"None không nằm trong biên [best_score - margin, best_score] và có đúng 1 nhãn?"}
    DEC -- Có --> EMIT["Phát nhãn chiến thắng cho trường"]
    DEC -- Không --> ABST["Trả về None -> ghi vào ambiguous_fields"]
```

---

## 8. Ví Dụ Chạy Tay Xuyên Suốt (End-to-End Walkthrough Trace @ `b5d593a`)

Xét địa chỉ đầu vào thực tế trên từ điển `public`:
> **`"74/59 B Lê Laj, Phường Hồng Hà, T.P. Hà Nội"`**

```mermaid
sequenceDiagram
    participant U as Input
    participant N as normalize.py
    participant C as Stage C (retrieve)
    participant D as Stage D (approx + typing)
    participant E as Stage E (select)

    U->>N: "74/59 B Lê Laj, Phường Hồng Hà, T.P. Hà Nội"
    N-->>C: address_view đổi "T.P." -> "TP. ", tách token giữ nguyên offset
    C-->>C: Khớp exact "Phường Hồng Hà" [16,30]=120.0 và "TP. Hà Nội" [32,43]=120.0
    C-->>D: _is_full_exact_fast_path = False (vì còn "74/59 B Lê Laj" chưa phủ)
    D->>D: extract_spans: name_start bỏ "74/59 B", trích 1 span "lê laj" [8,14]
    D->>D: Stage D1 (1 posting/7, 1 OSA): "lê laj" -> "lê lai" (dist=1), score=40.0
    D->>D: contradicts_tone=False (vì fold("la") != fold("lai"))
    D-->>E: 3 ứng viên verified: Lê Lai (40.0), Hồng Hà (120.0), Hà Nội (120.0)
    E-->>U: best_score=280.0 -> street="Lê Lai", ward="Hồng Hà", province="Hà Nội"
```

1. **Chuẩn hóa (`address_view`)**: `T.P.` được chuẩn hóa thành `TP. `; dấu `/` trong `74/59` được bảo vệ vì là `HOUSE_NUMBER`.
2. **Stage C**: Tìm được 2 ứng viên `exact`: `ward="Hồng Hà"` (`[16, 30]`, `120.0`) và `province="Hà Nội"` (`[32, 43]`, `120.0`).
3. **Fast-Path Gate**: Token `B` và `Lê`, `Laj` chưa được phủ → nhảy vào Stage D.
4. **Stage D (`extract_spans` + `recover_fuzzy_candidates`)**: `name_start` nhận diện số nhà `74/59` kèm hậu tố 1 chữ cái hoa `B`, bỏ qua chúng để lấy đúng span `"lê laj"` (`[8, 14]`). Fuzzy kiểm tra `7` postings, chạy `1` lần OSA cho `dist = 1` (`j → i`) ra `street="Lê Lai"` với `score = 50.0 - 10.0 = 40.0`. `contradicts_tone` không loại vì bỏ dấu `"la"` khác `"lai"`.
5. **Stage E (`select_candidates`)**: Tổ hợp 3 trường không chồng lấn đạt `best_score = 40.0 + 120.0 + 120.0 = 280.0`, không có đối thủ hòa điểm → trả về kết quả chính xác 3/3 trường.
