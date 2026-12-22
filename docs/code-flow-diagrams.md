# Lược Đồ Kiến Trúc & Luồng Thực Thi Step-by-Step (`main` @ `c8287af`)

Tài liệu này giải thích chi tiết cơ chế hoạt động từng bước của bộ phân đoạn địa chỉ tiếng Việt ([`address_segmentation/`](../address_segmentation/matcher.py) và [`Group_01/Group_01.py`](../Group_01/Group_01.py)) tại commit `c8287af` thông qua **7 lược đồ Mermaid** và **1 ví dụ chạy tay xuyên suốt**.

---

## 1. Đóng Gói Bài Nộp & Chu Trình Sống (`Solution` ↔ `AddressMatcher`)

Script [`tools/build_submission.py`](../tools/build_submission.py) dùng AST (`SolutionScope`) để gom 9 module lõi thành **duy nhất 1 class `Solution`** (không phụ thuộc ngoài Python Standard Library), loại bỏ các hàm dev-only và `identify_with_trace`, rồi xuất ra [`Group_01/Group_01.py`](../Group_01/Group_01.py) và [`Group_01/Group_01.ipynb`](../Group_01/Group_01.ipynb) (7 code cells).

```mermaid
flowchart LR
    MODS["9 module lõi: normalize, model, catalog, retrieve, verify, select, approximate, typing, matcher"] --> BUILD["tools/build_submission.py (AST SolutionScope)"]
    BUILD --> OUT1["Group_01/Group_01.py"]
    BUILD --> OUT2["Group_01/Group_01.ipynb (7 code cells)"]
    OUT2 --> INIT["Cell 6 grader: Solution(list_province, list_ward, list_street)"]
    INIT --> AM["AddressMatcher(streets, wards, provinces)"]
    OUT2 --> CALL["Cell 6 grader: sol.process(s)"]
    CALL --> ID["AddressMatcher.identify(s)"]
    ID --> NORM_RET["Đổi None -> '' cho 3 key: street, ward, province"]
```

- **Lưu ý hợp đồng**: `Solution.__init__` chạy **ngoài** `try...except` của Cell 6 trong notebook chấm bài, nên bất kỳ exception nào khi nạp từ điển đều làm sập toàn bộ bài (`0/10`). Khi `process(s)` chạy, giá trị `None` nội bộ của `AddressMatcher` được chuyển thành `""`.

---

## 2. Pha Khởi Tạo 3 Bộ Chỉ Mục Trong `__init__`

Khi khởi tạo `AddressMatcher` ([`matcher.py#L46-L67`](../address_segmentation/matcher.py#L46-L67)), hệ thống xây dựng bất biến (immutable) 3 cấu trúc chỉ mục dùng chung cho mọi truy vấn: `Catalog`, `ApproximateIndex`, và `TypingIndex`.

```mermaid
flowchart TD
    IN["Đầu vào: streets, wards, provinces"] --> VAL["_validated_field_forms (catalog.py): kiểm tra str, không rỗng, có token chữ/số"]
    VAL --> SORT["Sắp xếp theo ('province', 'street', 'ward') và gán entry_id ổn định"]
    SORT --> PB["extract_prefix_body: tách prefix_tokens & body_tokens (Phường, Xã, TT, TP, Tỉnh, Đường...)"]
    PB --> CAT_IDX["Catalog: 8 bảng tra cứu nhanh"]
    CAT_IDX --> APP["ApproximateIndex.__init__ (approximate.py)"]
    APP --> TF["Tạo TargetForm (full + body) cho từng entry"]
    TF --> GUARD{"Có chữ số hoặc Tỉnh 3 chữ?"}
    GUARD -- Có --> G_MAP["Lưu vào guarded (protected_tokens / short_province)"]
    GUARD -- Không --> REG["Lưu vào length_buckets, postings trigram, và partitions (2k+1 khối cho radius 1,2)"]
    TF --> BND["Xây bảng boundaries (mặt nạ #length) cho infer_components"]
    CAT_IDX --> TYP["TypingIndex.__init__ (typing.py)"]
    TYP --> T_IDX["Xây hash compact (ghép liền không dấu cách) và words (chuỗi từ folded)"]
```

### Bảng tóm tắt các chỉ mục được dựng sẵn trong `__init__`
| Lớp | Thuộc tính chỉ mục | Khóa (Key) | Mục đích sử dụng |
|---|---|---|---|
| `Catalog` | `_exact_index` / `_body_exact_index` | `tuple[str, ...]` (NFC casefolded) | Khớp chính xác có dấu đầy đủ hoặc phần thân (`Bến Thành`) |
| `Catalog` | `_folded_index` / `_body_folded_index` | `tuple[str, ...]` (bỏ dấu, `đ→d`) | Khớp không dấu đầy đủ hoặc phần thân |
| `Catalog` | `_province_initials` | Chuỗi viết tắt chữ đầu (`"hn"`, `"hcm"`) | Nhận diện tỉnh/thành viết tắt chữ cái đầu |
| `Catalog` | `_abbreviation_starts` | `(số_từ, chữ_cái_đầu_từ_1)` | Gợi ý các tên nhiều từ bị viết rút gọn (`Ng V Linh`) |
| `Catalog` | `_body_initials` | Chữ đầu phần thân (`"ntmk"`, `"ql13"`) | Nhận diện viết tắt liền hoặc mã đường chữ-số |
| `Catalog` | `_unpadded_codes` | `(mã_chữ_hoa, số_bỏ_0_đầu)` | Khớp mã đường duy nhất bị mất số 0 (`ĐCD 5 → ĐCD 05`) |
| `ApproximateIndex` | `partitions` | `(field, len, radius, block_idx, substr)` | Truy xuất không mất nghiệm (recall guarantee `2k+1` khối) |
| `ApproximateIndex` | `guarded` | `("0:30/4", ...)` hoặc `("short_province",)` | Cách ly tên đường có số & tỉnh 3 chữ khỏi bucket typo thường |
| `TypingIndex` | `compact` / `words` | Chuỗi liền không dấu cách / tuple từ folded | Khôi phục dính khoảng trắng, Telex và VNI trong `O(1)` |

---

## 3. Luồng Tổng Thể `AddressMatcher._execute_pipeline(address)`

Hàm điều phối trung tâm [`_execute_pipeline`](../address_segmentation/matcher.py#L94-L266) chạy tuần tự qua 7 bước từ chuỗi thô tới kết quả 3 trường:

```mermaid
flowchart TD
    S0["Input address (str)"] --> LEN{"len(address) >= 512?"}
    LEN -- Có --> BR["bound_repetitions (normalize.py#L170): nén khối lặp >= 12 lần bằng khoảng trắng"]
    LEN -- Không --> AV["Bước 1: address_view (normalize.py#L217)"]
    BR --> AV
    AV --> EMPTY{"tokens rỗng hoặc max_tokens == 0?"}
    EMPTY -- Có --> RET0["Trả về None, None, None"]
    EMPTY -- Không --> TM["Bước 2: typed_markers (typing.py#L89) chuẩn hóa marker gõ Telex/VNI"]
    TM --> IC["Bước 3: infer_components (approximate.py#L324) chèn dấu phẩy ảo cho no_comma"]
    IC --> SC["Bước 4 (Stage C): retrieve_candidates (retrieve.py#L344)"]
    SC --> FP{"Fast-Path? fully_covered OR len(tokens) > 160 OR tắt fuzzy/typing"}
    FP -- Có --> SE["Bước 7 (Stage E): select_candidates (select.py#L109)"]
    FP -- Không --> ES["Bước 6a: extract_spans (approximate.py#L472)"]
    ES --> RF["Bước 6b: recover_fuzzy_candidates (dành 7/8 max_candidates_per_span)"]
    RF --> RT["Bước 6c: recover_typing (dùng ngân sách còn lại)"]
    RT --> CT["Lọc contradicts_tone (typing.py#L222) & chính sách cạn ngân sách (abstain)"]
    CT --> SE
    SE --> OUT["Trả về dict tươi: street, ward, province"]
```

### Diễn giải chi tiết từng bước trước Stage C
- **Bước 0 — `bound_repetitions`** ([`normalize.py#L170`](../address_segmentation/normalize.py#L170)): Khi chuỗi `>= 512` ký tự, các khối lặp `>= 12` lần liên tiếp được thay phần giữa bằng dấu cách để giữ nguyên character offset của phần đầu và cuối, chặn đứng treo CPU trên input rác dài hàng chục nghìn ký tự.
- **Bước 1 — `address_view`** ([`normalize.py#L217`](../address_segmentation/normalize.py#L217)):
  - Nếu có `(` và `count(",") >= 2`: xóa cụm ghi chú giao hàng cuối chuỗi (`DELIVERY_NOTE`: `gần`, `gửi từ`, `đối diện`, `cạnh`).
  - Đổi `|` → `,`; đổi `T.P.` (`DOTTED_CITY`) → `TP. `.
  - Tìm các dấu `-` có khoảng trắng 2 bên (`FIELD_DASH`, trừ trước số) và dấu `/` không kẹp giữa 2 chữ số (`FIELD_SLASH`), **giữ lại** các dấu nằm trong số nhà (`12A/5`), cặp `Le/Loi` cuối đoạn hoặc nhãn từ điển có sẵn `-`/`/` (`Bà Rịa - Vũng Tàu`), phần còn lại chuyển thành `,`.
  - Gọi `tokenize` (tính `nfc` & `folded` kèm offset gốc) và `split_house_prefix` (`123Lê` → `123` + `Lê`, `Lô A5Phạm` → `A5` + `Phạm`).
- **Bước 2 — `typed_markers`** ([`typing.py#L89`](../address_segmentation/typing.py#L89)): Chuyển các marker gõ Telex/VNI thô (`Phuwowngf`, `Dduwowngf`, `Pho61`, kể cả dính vào tên viết hoa như `PhuongfCamLe`) thành token chuẩn trước khi Stage C chạy.
- **Bước 3 — `infer_components`** ([`approximate.py#L324`](../address_segmentation/approximate.py#L324)): Khi `3 <= len(tokens) <= 18` và địa chỉ có tối đa 1 dấu tách thành phần, thử toàn bộ cách chia 3 trường khác nhau (`street`, `ward`, `province`) bằng điểm neo (`4`: khớp catalog, `3`: compact, `2`: đảo 2 chữ liền kề, `1`: boundary key). Chỉ chèn `,` nếu phương án đạt điểm cao nhất là duy nhất và không cắt ngang tên hợp lệ.

---

## 4. Chi Tiết Stage C: Truy Xuất Chính Xác, Không Dấu & Viết Tắt (`retrieve.py`)

Stage C ([`retrieve_candidates`](../address_segmentation/retrieve.py#L344-L746)) quét cửa sổ token trên toàn địa chỉ để tạo tập ứng viên nền tảng:

```mermaid
flowchart TD
    TOK["Duyệt từng vị trí token i và size trong catalog.window_lengths"] --> PI{"Len == 1 và là province_initials?"}
    PI -- Có --> ADD_PI["Thêm candidate province_initials (60 có marker / 30 trần)"]
    PI -- Không --> GRD{"Bị chặn bởi numeric_continuation hoặc Số 4A / Lô A5?"}
    GRD -- Có --> SKIP["Bỏ qua cửa sổ này"]
    GRD -- Không --> UPC{"Len == 2 và khớp unpadded_codes (ĐCD 5)?"}
    UPC -- Có --> ADD_UPC["Thêm candidate unpadded_code (55/40)"]
    UPC -- Không --> EX["Tra cứu 4 nhánh chính + embedded_marker (Ngõ Số 177 Đ. Quang Trung)"]
    EX --> JND["Gọi _retrieve_joined: tách marker dính (ThànhphốĐà Nẵng, PHương An, Đường3/2)"]
    JND --> LIM{"num_tokens <= 160?"}
    LIM -- Có --> ABB["Quét viết tắt: name_abbreviation (55/40), body_initials (45/30), joined_abbreviation (55)"]
    LIM -- Không --> CONJ
    ABB --> CONJ["Lan truyền marker qua liên từ và / & (conjunction_marker)"]
    CONJ --> DEDUP["Khử trùng theo (entry_id, start, end): ưu tiên exact > folded, giữ score cao nhất"]
```

### Bảng thang điểm Stage C (cơ sở để Stage E phân thắng bại)
| Đường khớp (`path` / `reasons`) | Điều kiện | Điểm (`score`) |
|---|---|---:|
| `exact` + `exact_full` (`has_prefix=True`) | Khớp nguyên nhãn có dấu và có tiền tố (`Phường Hồng Hà`) | **125.0** |
| `exact` + `exact_full` (`has_prefix=False`) + marker | Khớp nhãn trần có dấu kèm marker (`Đường Lê Duẩn`) | **120.0** |
| `exact` + `exact_body` + marker | Khớp phần thân có dấu kèm marker (`P. Hồng Hà`) | **115.0** |
| `exact` + `exact_full` / `exact_body` (trần) | Khớp có dấu không có marker (`Lê Duẩn`, `Hồng Hà`) | **100.0** |
| `folded` + `folded_full` (`has_prefix=True`) | Khớp nguyên nhãn không dấu có tiền tố | **75.0** |
| `folded` + `folded_full` (`has_prefix=False`) + marker | Khớp nhãn trần không dấu kèm marker | **70.0** |
| `folded` + `folded_body` + marker | Khớp phần thân không dấu kèm marker | **65.0** |
| `folded` + `province_initials` + marker | `TP. HCM`, `T. HN` | **60.0** |
| `abbreviation` (`name_abbreviation` / `unpadded_code` / `month_abbreviation` / `embedded_marker`) + marker | Viết tắt, `ĐCD 5`, `3/2`, `Đ. Quang Trung` kèm marker | **55.0** |
| `folded` (trần) | Khớp không dấu không marker | **50.0** |
| `abbreviation` + `body_initials` + marker | `TP. HCM` / mã viết hoa 2+ chữ kèm marker | **45.0** |
| `abbreviation` (`name_abbreviation` / `unpadded_code`) trần | Không có marker đứng trước | **40.0** |
| `folded` + `province_initials` trần / `body_initials` trần | `HN`, `HCM` đứng trơ (len >= 3 cho `body_initials`) | **30.0** |

---

## 5. Chi Tiết Stage D1: Trích Span & Khôi Phục Typo OSA (`approximate.py` + `verify.py`)

Khi Fast-Path trả về `False`, hệ thống bước vào Stage D1:

```mermaid
flowchart TD
    ES["extract_spans (approximate.py#L472)"] --> SEG["Tách đoạn tại dấu , ; newline"]
    SEG --> NS["name_start: bỏ Số nhà, Hẻm, Ngõ, Ngách, Kiệt, Tầng, Lô + số + 1 chữ hoa"]
    NS --> CUT["Cắt theo vị trí marker & tạo thêm span mở rộng (incomplete_candidates) + marker dính"]
    CUT --> RF["recover_fuzzy_candidates (approximate.py#L663)"]
    RF --> SIG{"Có chữ số (protected_tokens) hoặc Tỉnh 3 chữ?"}
    SIG -- Có --> GRD["Tra thẳng bảng guarded (radius = 1)"]
    SIG -- Không --> REG{"len >= 5?"}
    REG -- Không --> SKIP["Bỏ qua span quá ngắn"]
    REG -- Có --> GRP["candidate_groups: chọn tối thiểu giữa (2k - |delta| + 1) khối ít postings nhất và length_buckets"]
    GRD --> BND
    GRP --> BND["Lọc nhanh passes_edit_bounds (tần suất ký tự + _passes_positional_bound)"]
    BND --> RANK["Xếp hạng shortlist <= max_candidates_per_span theo số trigram trùng"]
    RANK --> OSA["Xác minh thresholded_osa_distance (verify.py#L65, có verify_cache)"]
    OSA --> ACC["Kiểm tra preserves_compact_accents & closer_split -> tính score = base - 10*dist (+1.0 nếu dist=1, cand_count>1 khớp dấu NFC)"]
```

- **Quy tắc bán kính lỗi (`allowed_edits`)**: Tối đa `1` edit nếu span hoặc target có `< 9` ký tự (hoặc thuộc nhóm `protected_tokens`); tối đa `2` edits nếu cả hai đều `>= 9` ký tự và phần không đổi còn lại `>= 4` ký tự.
- **Điểm số Fuzzy**: `full` có marker `70` (`+5` nếu `has_prefix`), `full` trần `50`; `body` có marker `65`, `body` trần `50`; sau đó trừ `10 * dist` (tức `dist=1` đạt `40.0–65.0`, `dist=2` đạt `30.0–55.0`).

---

## 6. Chi Tiết Stage D2: Khôi Phục Compact / Telex / VNI & Ngân Sách (`typing.py`)

Trên cùng tập `spans` của `extract_spans`, [`recover_typing`](../address_segmentation/typing.py#L135-L220) chạy nối tiếp bằng phần ngân sách còn dư sau Stage D1:

```mermaid
flowchart TD
    SP["Từng CandidateSpan từ extract_spans"] --> M1["Chế độ compact: xóa toàn bộ dấu cách, tra index.compact"]
    M1 --> C1["Kiểm tra: không dấu câu, không gộp 2 nhóm số, preserves_compact_accents -> score 95/85 (khớp dấu) hoặc 60/45"]
    SP --> M2["Chế độ telex / vni: decode_token từng từ, tra index.words"]
    M2 --> OO{"Mode telex và có từ chứa 'oo'?"}
    OO -- Có --> MIX["Thử thêm 1 biến thể giữ nguyên 'oo' (tránh hỏng 'muwowngf toong')"]
    OO -- Không --> CMP["Kiểm tra compatible: dấu thanh và dấu mũ phải khớp canonical target"]
    MIX --> CMP
    CMP --> SC2["Cấp điểm 60.0 (có marker) / 45.0 (trần), cost = 1"]
    SC2 --> CT["Hậu lọc contradicts_tone (typing.py#L222): loại candidate fuzzy xóa bừa ký tự dấu Telex/VNI (trừ ASCII + 's' với NON_VIETNAMESE_ENDING)"]
    CT --> POL["Chính sách cạn ngân sách: hủy trường thuộc exhausted_fields và suspicious_to_abstain"]
```

### Bảng 4 Giới Hạn Ngân Sách Mặc Định (`MatcherConfig`)
| Tham số | Mặc định | Ý nghĩa & Hành vi khi chạm trần (`exhausted`) |
|---|---:|---|
| `max_fuzzy_spans` | `128` | Số span tối đa đưa vào Stage D; vượt trần sẽ đánh dấu toàn bộ 3 trường vào `exhausted_fields` (vẫn giữ kết quả exact độc lập). |
| `max_candidates_per_span` | `64` | Số ứng viên shortlist tối đa mỗi span (Stage D1 giữ tối đa `56`, Stage D2 dùng phần dư); chạm trần sẽ abstain các trường có trong shortlist. |
| `max_postings` | `12,000` | Tổng số postings duyệt qua trên Stage D1 + D2; chạm trần sẽ dừng duyệt và abstain trường đang xét + `suspicious_to_abstain`. |
| `max_verifications` | `2,048` | Tổng số lần gọi OSA / xác minh compact-telex-vni; chạm trần sẽ dừng và abstain trường bị ảnh hưởng. |
| `max_edits` | `2` | Bán kính chỉnh sửa tối đa cho OSA. |

---

## 7. Chi Tiết Stage E: Chọn Lọc Khớp Đồng Thời 3 Trường (`select.py`)

Stage E ([`select_candidates`](../address_segmentation/select.py#L109-L247)) phối hợp toàn cục các ứng viên sống sót qua 4 bước:

```mermaid
flowchart TD
    IN["Tất cả ứng viên verified có score >= min_score (10.0)"] --> SUP["supersede_contained_prefixes: tên dài hơn đè mảnh nằm gọn bên trong cùng vị trí; exact_full đè exact_body"]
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

## 8. Ví Dụ Chạy Tay Xuyên Suốt (End-to-End Walkthrough Trace)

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
