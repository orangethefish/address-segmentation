# Báo Cáo Review Code, Đánh Giá Testcase Thực Tế & Chỉ Dẫn Sửa Lỗi (`main` @ `c8287af`)

> **Cập nhật hoàn tất @ `b7cddfc` (`Group_01.ipynb` trực tiếp)**: Toàn bộ lỗi **Tầng 1 & Tầng 2** và các điểm nghẽn hiệu năng nêu trong tài liệu này đã được sửa hoàn chỉnh trên nhánh `main` (`b7cddfc`), rebuild [`Group_01.py`](../Group_01/Group_01.py) / [`Group_01.ipynb`](../Group_01/Group_01.ipynb) (thêm `gc.collect()` cuối `Solution.__init__` & gộp import Cell 4), và đồng bộ chi tiết tại [`code-flow-diagrams.md`](./code-flow-diagrams.md) và [`qa-testing-guide.md`](./qa-testing-guide.md).
>
> | Mốc commit | QA Corner Cases | Ảo giác phường ngoài từ điển | `probe_teacher_v2` (100%) | `scale_23.8k_exact` (avg/max) | `scale_23.8k_recovery` (avg/max) |
> |---|---:|---:|---:|---:|---:|
> | `0a73556` (Baseline cũ) | `24/103` | `80/200` | — | `47.21 / 148.70 ms` | `68.37 / 215.46 ms` |
> | `c8287af` (Snapshot review) | `81/103` | `80/200` | `27/35` | `10.30 / 68.70 ms` | `47.07 / 134.99 ms` |
> | **`b7cddfc` (`.ipynb` hiện tại)** | **`97/103` (100% Tầng 1–2)** | **`0/200`** | **`30/35` (+ `10/10` boundaries)** | **`0.63 / 2.58 ms` (PASS)** | **`2.99 / 5.44 ms` (PASS)** |
>
> Chạy trực tiếp `Group_01.ipynb` qua `qa_release_checker` (`6/6` workloads, max tổng thể **`6.496 ms`**), `benchmark_solution` (`public 0.30/1.53 ms`, `scale 0.60/4.23 ms`, `noisy 1.69/9.81 ms`), và mô phỏng Cell 7 cô lập (`/tmp`, 3 lượt: `600/600`, `avg = 0.296–0.316 ms`, `max = 0.776–1.444 ms`) đều đạt 100% yêu cầu, **`0` GC spike**.

---

Tài liệu này tổng hợp kết quả kiểm định lại toàn bộ bộ testcase trên nhánh `main` tại commit `c8287af` (gồm 2 đợt vá lỗi `f7bc876` và `c8287af`), đối chiếu trực tiếp với baseline `0a73556` trong [`qa-pre-release-discussion.md`](./qa-pre-release-discussion.md), kèm kết quả review code, phân tích tính hợp lý thực tế cho từng testcase còn fail, và lộ trình ưu tiên sửa lỗi (`P0 → P1 → P2 → Bỏ qua`) cho Dev.

> **Tóm tắt điều hành (Executive Summary)**
> - **Tiến bộ vượt bậc**: Bộ 103 corner cases QA tăng từ **`24/103`** lên **`81/103`** (**+57 ca đã sửa, 0 hồi quy**); toàn bộ `Cat2` (mẫu sinh đề của thầy) đạt **`15/15` (100%)**; `hyphen_delim_and_slash_sep` và `parenthetical_delivery_note` đạt **`600/600` (10.00/10)**; **`27/35`** kịch bản trên [`probe_teacher_v2.py`](../tools/probe_teacher_v2.py) đạt **100%** (kể cả `mixed_fields 600/600` theo luật mới ngày 22/12/2026 bỏ ràng buộc phân cấp địa lý).
> - **Tốc độ cải thiện rõ rệt**: `public` mean giảm từ `1.329 ms` → **`0.404 ms`** (max `3.166 ms`); `noisy_long` (tới 41k ký tự) max giảm từ `33.010 ms` → **`8.065 ms`**; `scale_23.8k_exact` mean giảm từ `47.207 ms` → **`10.299 ms`**.
> - **Rủi ro thực tế còn lại cần vá trước khi nộp**: Crash `Solution.__init__` khi danh sách từ điển có dòng trống/rác (`INIT01–04`), chuẩn hóa dấu thanh cũ/mới (`Hoà` vs `Hòa` — `TY14`), ưu tiên `street` sau `Hẻm/Ngõ/Ngách/Kiệt <số>` hoặc số nhà đầu chuỗi (`MF09`, `missing_ward_removed`), và chặn ảo giác Stage D trên phường ngoài từ điển (`MF01`, `MF02`, `MF08`, `80` ca ở `missing_ward_unlisted_replaced`).

---

## 1. Kết Quả Chạy Lại Toàn Bộ Bộ Testcase (`0a73556` vs `c8287af`, Python 3.12.3)

### 1.1. 103 QA Corner Cases ([`qa_release_checker.py`](../tools/qa_release_checker.py))

Tổng hợp từ `reports/qa-release-latest/qa_report.json`:
- Baseline `0a73556`: **`24/103` PASS** (`77 BUG`, `2 SUSPECT_FAILED`)
- Hiện tại `c8287af`: **`81/103` PASS** (`20 BUG`, `2 SUSPECT_FAILED`, `0 AMBIGUOUS_FAILED`) — **+57 ca đã sửa, 0 hồi quy (`PASS → FAIL = 0`)**.

| Nhóm Test (`Category`) | Baseline `0a73556` | Latest `c8287af` | Tiến bộ | Trạng thái còn lại |
|---|---:|---:|---:|---|
| `Cat1_MissingField_Traps` | 9/18 | 9/18 | +0 | Còn ảo giác phường ngoài từ điển, `MF09`, `Khu ĐT`, nhiễu `MF10`/`MF15` |
| `Cat2_Teacher_Generator_Patterns` | 0/15 | **15/15** | **+15** | **100% PASS** (mất `'Đ'` + đường số, hậu tố chữ, số nhà dính) |
| `Cat3_SubAddress_Prefixes` | 0/9 | 7/9 | +7 | Còn `Ấp 3` (`SA08`), `KP 2` (`SA09`) |
| `Cat4_Markers_And_Embedded` | 1/13 | 10/13 | +9 | Còn `Đặc khu`/`ĐK.` (`MK07`), `Tỉnh Huế` (`MK08`), `Xã Đànn` (`MK12`) |
| `Cat5_Delimiters_And_Unicode` | 4/12 | 11/12 | +7 | Chỉ còn Cyrillic `ТP. НN` (`DL11`) |
| `Cat6_Numeric_And_Ethnic` | 2/9 | 8/9 | +6 | Chỉ còn `3-2` vs `3/2` (`NM02`) |
| `Cat7_Typing_And_Loanwords` | 4/15 | 11/15 | +7 | Còn `Yersins`, `Ys Yeen`, `Boooongf`, `Hoà` (`TY14`) |
| `Cat8_Selection_And_Legacy` | 2/8 | 7/8 | +5 | Chỉ còn `Phường An Bình Đống` (`SL05`) |
| `Cat9_FastPath_And_Budgets` | 2/4 | 3/4 | +1 | Chỉ còn `123 An Ha` (`FP02`) |
| **Tổng cộng** | **24/103** | **81/103** | **+57** | **0 hồi quy** |

### 1.2. 11 Kịch Bản Perturbation trên `public.json` (200 địa chỉ × 3 trường = 600 trường/kịch bản)

| Kịch bản Perturbation | `0a73556` (Điểm) | `c8287af` (Đúng/600) | Điểm / 10 | Ảo giác / Sai / Sót | Mean (ms) | Max (ms) |
|---|---:|---:|---:|---|---:|---:|
| `clean_public` | 600/600 (10.00) | **600/600** | **10.00** | 0 / 0 / 0 | 1.310 | 23.757 |
| `missing_street_removed` | 600/600 (10.00) | **600/600** | **10.00** | 0 / 0 / 0 | 1.238 | 14.838 |
| `missing_province_removed` | 600/600 (10.00) | **600/600** | **10.00** | 0 / 0 / 0 | 0.284 | 4.977 |
| `legacy_3tier_district_inserted` | 600/600 (10.00) | **600/600** | **10.00** | 0 / 0 / 0 | 0.737 | 1.487 |
| `hyphen_delim_and_slash_sep` | 353/600 (5.88) | **600/600** | **10.00** | 0 / 0 / 0 | 0.385 | 1.954 |
| `parenthetical_delivery_note` | 402/600 (6.70) | **600/600** | **10.00** | 0 / 0 / 0 | 0.351 | 1.504 |
| `alley_12A_plus_street_typo` | 400/600 (6.67) | **567/600** | **9.45** | 0 / 1 / 32 | 0.715 | 1.894 |
| `telex_terminal_all` *(1)* | 231/600 (3.85) | **544/600** | **9.07** | 0 / 1 / 55 | 1.599 | 4.141 |
| `missing_ward_removed` *(2)* | 588/600 (9.80) | **588/600** | **9.80** | 0 / 0 / 12 | 1.123 | 16.425 |
| `missing_ward_unlisted_replaced` | 515/600 (8.58) | **515/600** | **8.58** | **80** / 0 / 5 | 1.808 | 17.498 |
| `telex_midword_all` | 114/600 (1.90) | **123/600** | **2.05** | 0 / 1 / 476 | 1.410 | 11.655 |

- *(1)* `telex_terminal_all` trong `qa_release_checker.py` có nhiễu đo đạc do gắn ký tự dấu ra sau dấu phẩy (ví dụ `Linh,x`, `Toan,r`, `Chay,s`); trên [`probe_teacher_v2.py`](../tools/probe_teacher_v2.py) kịch bản `telex_original` đạt **`573/600`**.
- *(2)* `missing_ward_removed` trong `qa_release_checker.py` xóa cả phần tỉnh nếu tên trùng phường (ví dụ `Lào Cai`), gây 5 ca miss giả; thực tế trên `probe_teacher_v2.py` kịch bản `without_ward` đạt **`593/600`** (7 ca miss thật đều là `Hẻm/Kiệt <số> <đường trùng tên phường>`).

### 1.3. 35 Kịch Bản [`probe_teacher_v2.py`](../tools/probe_teacher_v2.py) trên `c8287af`

- **27/35 kịch bản đạt 100%**: `public` (`600/600`), `dash` (`600/600`), `slash` (`600/600`), `bare` (`600/600`), `bare_no_comma` (`600/600`), `compact_names` (`600/600`), `joined_city` (`195/195`), `dotted_city` (`195/195`), `house_control` (`597/597`), `attached_house` (`597/597`), `house_slash_fields` (`597/597`), `bare_street_typo` (`594/594`), `bare_ward_typo` (`600/600`), `bare_province_typo` (`600/600`), `typos_no_comma` (`600/600`), `number_clean` (`594/594`), `number_typo` (`594/594`), `alley_clean` (`594/594`), `alley_typo` (`594/594`), `suffix_clean` (`594/594`), `suffix_typo` (`594/594`), `ward_typo` (`600/600`), `province_typo` (`600/600`), `original_alley_typo` (`90/90`), `initial_control` (`66/66`), `lost_initial` (`66/66`), và **`mixed_fields` (`600/600`)** (khớp với luật cập nhật ngày 22/12/2026 bỏ ràng buộc phân cấp địa lý).
- **8 kịch bản còn < 100%**: `telex_original` (`573/600` — sót 6 street, 13 ward, 8 province), `typos_folded` (`587/600` — sót 6 street, 7 province), `no_comma` (`591/600` — sót 5 street, 2 ward, 2 province), `three_typos` (`593/600` — sót 7 province), `without_ward` (`593/600` — sót 4 street, 3 province), `folded` (`594/600` — sót 6 street), `typos_folded_no_comma` (`594/600` — sót 6 street), `telex_names` (`599/600` — sót 1 street).

### 1.4. Bộ `unittest` Toàn Repo (`python3 -m unittest discover -s tests -p 'test_*.py'`)

- Chạy **228 tests** trong **26.512s**:
  - Toàn bộ unit test core/v2/probe của repo đều **PASS**.
  - Còn **`20 failures`** (từ [`test_qa_corner_cases.py`](../tests/test_qa_corner_cases.py)) và **`4 errors`**: `3` error từ `TestFatalConstructorCrashes` trong `test_qa_corner_cases.py` và `1` error từ [`test_prepared.py`](../tests/test_prepared.py) (do `marshal.dumps(..., allow_code=False)` chỉ hỗ trợ từ Python 3.13+, không ảnh hưởng bài nộp `Group_01`).

### 1.5. Runtime trên Python 3.12.3 (`Avg <= 10 ms`, `Max <= 100 ms`)

| Workload | Số mẫu (`n`) | Mean `0a73556` → `c8287af` (ms) | Avg (`<= 10 ms`) | Max `0a73556` → `c8287af` (ms) | Max (`<= 100 ms`) |
|---|---:|---:|:---:|---:|:---:|
| `public` | 600 | `1.329` → **`0.404`** | **PASS** | `10.860` → **`3.166`** | **PASS** |
| `qa_corner_cases` | 103 | `2.068` → **`0.709`** | **PASS** | `36.592` → **`1.898`** | **PASS** |
| `public_perturbed` | 2,200 | `1.384` → **`0.996`** | **PASS** | `16.181` → **`23.757`** | **PASS** |
| `noisy_long` (tới 41k chars) | 16 | `8.570` → **`2.840`** | **PASS** | `33.010` → **`8.065`** | **PASS** |
| `scale_23.8k_exact` | 200 | `47.207` → **`10.299`** | **VIOLATE** *(sát ngưỡng)* | `148.701` → **`68.703`** | **PASS** |
| `scale_23.8k_recovery` | 60 | `68.366` → **`47.072`** | **VIOLATE** | `215.463` → **`134.988`** | **VIOLATE** |

- **Bối cảnh thực tế ([`private-trial-review.md`](./private-trial-review.md))**: Ở lần chấm thử private trial (100 địa chỉ = 300 trường) trước bản vá, thời gian chạy đo được là **`1.4 ms` avg / `2.3 ms` max** (`187/300` = `62.33%`). Điều này cho thấy kích thước từ điển private của giảng viên ở mức vừa phải, không phình tới 23.8k đường; vì vậy **ưu tiên độ chính xác thực tế quan trọng hơn tối ưu scale 23.8k**.

---

## 2. Kết Quả Review Code Bản Vá (`f7bc876` & `c8287af`)

### 2.1. Những điểm Dev làm rất tốt (Nên giữ nguyên kiến trúc)
1. **Non-destructive `address_view` & chặn chuỗi lặp dài** ([`normalize.py#L161-L230`](../address_segmentation/normalize.py#L161-L230)):
   - `address_view` (`L217`), `DOTTED_CITY` (`T.P.`, `L162`/`L224`), `FIELD_DASH` (`L161`/`L226`), và xử lý `/` vừa tách trường tốt vừa bảo vệ nhãn gốc có `-` hoặc `/` như `Bà Rịa - Vũng Tàu`, `12A/5`.
   - `bound_repetitions` (`L170`, kích hoạt khi `len >= 512`) cùng `MAX_RECOVERY_TOKENS = 160` ([`matcher.py#L39,L146`](../address_segmentation/matcher.py#L39)) kéo max latency của `noisy_long` từ `33.01 ms` xuống `8.065 ms`.
2. **Bảo vệ chữ số & tie-break dấu NFC ở Stage D** ([`approximate.py#L218-L324,L863`](../address_segmentation/approximate.py#L218-L324)):
   - `infer_components` (`L324`) có giới hạn token rõ ràng; `protected_tokens` (`L218`) kết hợp thưởng `+1.0` ở `dist == 1` khi giữ đúng dấu NFC (`L863`) đã giải quyết dứt điểm **`15/15`** ca `Cat2` (mất `'Đ'` đầu đường có số & cặp gần dấu).
3. **Đảo thứ tự kiểm tra `conflicts_with_marker` & mở rộng marker** ([`retrieve.py#L429-L680`](../address_segmentation/retrieve.py#L429-L680)):
   - Dời `conflicts_with_marker` xuống **sau** `all(name.startswith(short) ...)` tại `L624–L634` đã giảm ~4.6 lần latency trung bình của `scale_23.8k_exact` (`47.207 → 10.299 ms`).
   - Hỗ trợ gọn `unpadded_code` (`ĐCD 5 → ĐCD 05`, `L429`), `embedded_marker` (`Ngõ Số 177 Đ. Quang Trung`, `L444`), `joined_markers` (`PHương An`, `L667`), và đối xứng `&`/`và`.
4. **Bảo vệ từ mượn tiếng Anh** ([`typing.py#L36,L247`](../address_segmentation/typing.py#L36)): `NON_VIETNAMESE_ENDING` giải quyết sạch `UNIS Roads` và `Exports` mà không làm tụt `probe_teacher_v2`.

### 2.2. 7 Lỗ hổng kỹ thuật còn tồn tại sau review code
1. **`Solution.__init__` dễ crash `0/10` với dữ liệu danh sách chưa làm sạch** ([`catalog.py#L133-L148,L172`](../address_segmentation/catalog.py#L133-L172)):
   - `GettingStarted_v2.ipynb` Cell 6 gọi `Solution(...)` **ngoài** `try...except`. Hiện `catalog.py` vẫn `raise ValueError`/`TypeError` khi gặp dòng trống (`""`), dòng chỉ có dấu câu (`"---"`), hoặc `None` — đáng chú ý là chính `public_list_street.txt` đang có 1 dòng trống ở ngay dòng đầu (`row 0`). Ngoài ra, 2 bản sao NFC và NFD của cùng 1 nhãn trong cùng danh sách tự hòa điểm và rơi về `""` (`INIT05`).
2. **Stage D thiếu bộ lọc độ lệch dấu NFC cho ứng viên đơn lẻ** ([`approximate.py#L863-L874`](../address_segmentation/approximate.py#L863-L874)):
   - Logic kiểm tra dấu NFC tại `L863` chỉ chạy khi `dist == 1 and cand_count > 1` (để phân thắng bại giữa 2 ứng viên hòa nhau). Khi chỉ có 1 ứng viên duy nhất khớp gần với **phường ngoài từ điển có dấu rõ ràng**, nó không bị chặn: `Phường Tân Định` → **`Tân Ninh`**, `Phường Bến Thành` → **`Tiến Thành`**, `Phường Hà Đông` → **`Hạ Long`** (gây **80 ca ảo giác** trong perturbation `missing_ward_unlisted_replaced`).
3. **Stage C thiếu tín hiệu ưu tiên `street` sau `Hẻm/Ngõ/Ngách/Kiệt <số>` hoặc số nhà đầu chuỗi** ([`retrieve.py`](../address_segmentation/retrieve.py)):
   - Khi thiếu phường, các tên trùng nhau ở cả từ điển đường và phường (`Quang Trung`, `Điện Biên Phủ`) đều nhận `100.0` ở cả 2 trường sau khi bỏ tiền tố, dẫn tới hòa điểm và rơi `street` về `""` (`'50 Quang Trung, Thành phố Đà Nẵng'`, `'Hẻm 50 Quang Trung, Thành phố Cần Thơ'`, `'Kiệt 19 Điện Biên Phủ, Thành phố Đà Nẵng'`).
4. **Chưa chuẩn hóa quy tắc đặt dấu thanh cũ vs mới** ([`normalize.py`](../address_segmentation/normalize.py)):
   - `Hoà` != `Hòa` ở mức `exact`, khiến `'Phường An Hoà'` trượt khỏi exact, rơi xuống `folded` rồi hòa điểm với `'Phường An Hóa'` → trả về `""` (`TY14`), dù chính `public_list_street.txt` và `public_list_ward.txt` của thầy đang trộn lẫn cả dấu cũ (`Phú Thuỷ`, `Hoà Mỹ 6`) và dấu mới (`Thủy Xuân`, `Hòa Bình`).
5. **`prune_subsumed` để ứng viên `folded` dài hơn xóa ứng viên `exact` cao điểm hơn** ([`select.py#L82-L92`](../address_segmentation/select.py#L82-L92)):
   - Kiểm tra chỉ xét `body_nfc_tokens` của `short` (`('an', 'bình')`) có nằm trong `longer` (`('an', 'bình', 'đồng')`) mà không kiểm tra phần token dư (`'đống'` vs `'đồng'`). Hệ quả: `'Phường An Bình Đồng'` (`folded`, `75.0`) vẫn xóa `'Phường An Bình'` (`exact`, `125.0`) (`SL05`).
6. **Fast-path chấp nhận độ phủ từ các mảnh thua cuộc khác trường** ([`matcher.py#L74-L95`](../address_segmentation/matcher.py#L74-L95)):
   - `_is_full_exact_fast_path` coi `'123 An Ha'` đã được phủ đầy đủ bởi `Phường An` + `Phường Hà`, từ đó bỏ qua bước recovery khôi phục `'An Hòa'` (`FP02`).
7. **Nghẽn cổ chai ở quy mô 23.8k đường** ([`retrieve.py#L624`](../address_segmentation/retrieve.py#L624) & [`approximate.py#L740-L750`](../address_segmentation/approximate.py#L740-L750)):
   - `lookup_abbreviation_starts(length, first)` chỉ lập chỉ mục theo **1 ký tự đầu** (`'n'` chứa hàng nghìn đường `"Nguyễn ..."` → `scale_23.8k_exact` vẫn `10.299 ms` avg). Ở Stage D, các bucket họ phổ biến quét `6,600–9,500` postings nên `scale_23.8k_recovery` mất `47.072 ms` avg / `134.988 ms` max.

### 2.3. Minh bạch 2 lỗi đo đạc trong [`tools/qa_release_checker.py`](../tools/qa_release_checker.py)
*(Giữ nguyên không sửa code theo yêu cầu; ghi chú lại để Dev đối chiếu đúng bản chất số liệu)*
1. **`telex_word` gắn ký tự thanh ra sau dấu phẩy**: Ví dụ `'Linh,x'`, `'Toan,r'`, `'Chay,s'`, làm kịch bản `telex_terminal_all` báo `544/600` trong khi thực tế `probe_teacher_v2.py` (`telex_original`) đạt `573/600`.
2. **`drop_component` xóa nhầm tỉnh khi trùng tên phường**: Ở `missing_ward_removed`, hàm cắt mọi segment chứa tên phường -> xóa luôn `'Tỉnh Lào Cai'` khi phường là `'Phường Lào Cai'`, gây 5 ca miss giả (`588/600` vs thực tế `593/600` ở `without_ward`).

---

## 3. Phân Tích Tính Hợp Lý Trong Thực Tế Cho Toàn Bộ Testcase Còn Fail

Đánh giá dựa trên **dữ liệu địa chỉ Việt Nam thực tế** và **quy định chấm bài Teacher v2** (gồm cập nhật ngày 22/12/2026: **bỏ ràng buộc phân cấp địa lý** giữa `street`, `ward`, `province`; có khả năng có **bẫy khuyết trường**).

### 3.1. Tầng 1 — Rất thực tế / Rủi ro điểm trực tiếp trên bộ Private (Nên sửa)

| Case / Nhóm | Input minh họa | Kỳ vọng vs Thực tế | Lý do hợp lý thực tế |
|---|---|---|---|
| `INIT01–04` | Dòng trống / `---` / `None` trong list | Crash `ValueError`/`TypeError` (`0/10`) | `public_list_street.txt` dòng 0 đang là dòng trống; `Solution(...)` nằm ngoài `try...except` ở Cell 6. |
| `INIT05` | Trùng nhãn NFC & NFD trong từ điển | `street: ''` | Dữ liệu text ghép từ nhiều nguồn rất dễ lẫn NFC/NFD. |
| `MF01`, `MF02`, `MF08` & `missing_ward_unlisted_replaced` (80 ca) | `'12 Lê Duẩn, Phường Bến Thành, Thành phố Hồ Chí Minh'` *(không có Bến Thành trong dict)* | Exp `ward: ''` vs Got **`'Tiến Thành'`** (tương tự `'Tân Ninh'`, `'Hạ Long'`) | Địa giới 2025 sáp nhập nhiều phường/xã; khi private test dùng phường ngoài từ điển hoặc khuyết trường, ảo giác làm mất trắng điểm trường đó. |
| `MF09` & `missing_ward_removed` (7 ca thật) | `'50 Quang Trung, Thành phố Đà Nẵng'`, `'Hẻm 50 Quang Trung, Thành phố Cần Thơ'` | Exp `street: 'Quang Trung'` vs Got `''` | Tên đường trùng tên phường (`Quang Trung`, `Điện Biên Phủ`) rất phổ biến; khi đứng ngay sau `Hẻm/Kiệt <số>` hoặc số nhà ở đầu câu, ngữ nghĩa chắc chắn là `street`. |
| `TY14` | `'10 Lê Lợi, Phường An Hoà, Khánh Hòa'` | Exp `ward: 'Phường An Hòa'` vs Got `''` | Ngay trong `public_list_street.txt` & `public_list_ward.txt` trộn lẫn dấu cũ (`Hoà`, `Thuỷ`) và dấu mới (`Hòa`, `Thủy`). |
| `SA08`, `SA09` | `'Ấp 3 Hòa Phuu, Cần Thơ'`, `'KP 2 Bến Thànhh, TP HCM'` | Exp `Xã Hòa Phú` / `Phường Bến Thành` vs Got `''` | Tiền tố `Ấp`, `KP` (Khu phố) cực kỳ phổ biến ở địa chỉ miền Nam và nông thôn. |
| `NM02` | `"120 Đường 3-2, Xã Ea H'leo, Đắk Lắk"` | Exp `street: '3/2'` vs Got `''` | Người dùng hay gõ `3-2` hoặc `3/2` thay thế nhau cho các tên đường ngày tháng. |
| `MK12` | `'123 Xã Đànn, Phường Bến Thành, Hà Nội'` | Exp `street: 'Xã Đàn'` vs Got `''` | Tên đường có chữ `Xã`/`Phường` thật (`Xã Đàn`, `Phường Cũ`) đứng sau số nhà đầu chuỗi. |
| `SL05` | `'123 Trần Hưng Đạo, Phường An Bình Đống, Hà Nội'` | Exp `Phường An Bình` vs Got `'Phường An Bình Đồng'` | Trường hợp tên phường mở rộng có hậu tố trùng từ điển nhưng khác hẳn thanh điệu. |
| `telex_original` (27 ca) & `no_comma` (9 ca) | Các biến thể từ `probe_teacher_v2.py` | Sót 27/600 (`telex_original`) & 9/600 (`no_comma`) | Đây là kịch bản probe sát với bộ sinh đề của thầy nhất. |
| Telex giữa âm thực tế (`telex_midword_all`) | `'Hoafng'`, `'Thajnh'`, `'Phuwownfg'` | Sót 476/600 trên kịch bản QA | Kịch bản QA ép 100% mọi từ đều gõ giữa âm là hơi gắt, nhưng thực tế người Việt dùng Unikey kiểu tự do rất hay bỏ dấu giữa âm (`Hoafng`, `Thajnh`) trên vài từ trong câu. |

### 3.2. Tầng 2 — Hợp lý có điều kiện / Rủi ro trung bình (Làm sau Tầng 1)

| Case / Nhóm | Input minh họa | Kỳ vọng vs Thực tế | Đánh giá thực tế |
|---|---|---|---|
| `MF11`, `MF12`, `MF13` | `'Số 10, Khu ĐT Dịch Vọng, Phường Dịch Vọng'`, `'... ĐT 0901234567'`, `'... HN'` | `'ĐT'` khớp nhầm **`'Đồng Tháp'`** (hoặc làm hòa mất `'Hà Nội'`) | Cụm `Khu ĐT` (đô thị) hoặc `ĐT <số điện thoại>` có thật trong địa chỉ thực tế nhưng tần suất trong bộ test hành chính chuẩn thấp hơn Tầng 1. |
| `MK07` | `'12 Lê Lợi, ĐK. Côn Đảo, TP. HCM'` | Exp `Đặc khu Côn Đảo` vs Got `''` | `Đặc khu` là loại hình mới năm 2025; đáng hỗ trợ nếu từ điển có `Đặc khu ...`. |
| `MK08` | `'10 Lê Lợi, Phường Thuận Hóa, Tỉnh Huế'` | Exp `Thành phố Huế` vs Got `''` | Huế mới lên Thành phố trực thuộc TW từ 2025 nên người dùng dễ gõ nhầm `Tỉnh Huế`; trên `public` dùng bare `'Huế'` nên đã PASS. |
| `FP02` | `'123 An Ha, Phường Bến Thành, Hà Nội'` | Exp `street: 'An Hòa'` vs Got `''` | Ít gặp nhưng là lỗi logic rõ ràng trong fast-path và cách sửa rất gọn. |
| `scale_23.8k` runtime | Từ điển 23.8k đường (`47.07 ms` avg recovery) | Vượt ngưỡng `10 ms` / `100 ms` | Thực tế private trial chỉ `1.4 ms` / `2.3 ms`; chỉ cần tối ưu nếu có nguy cơ thầy nâng size dict lên hàng chục nghìn đường. |
| `PROC08` | Trường khuyết trả về `""` hay `None` | Hiện trả `""` (`build_submission.py:30`) | Giữ nguyên `""` theo notebook mẫu, chỉ đổi nếu có thông báo chính thức từ giảng viên. |

### 3.3. Tầng 3 — Ít thực tế / Nhân tạo / Không phải lỗi (Đề xuất BỎ QUA hoặc GIỮ NGUYÊN)

| Case | Input minh họa | Lý do nên BỎ QUA / GIỮ NGUYÊN |
|---|---|---|
| `DL11` | `'12 Lê Duẩn, Phường Bồ Đề, ТP. НN'` (chữ Nga Cyrillic `Т`, `Н`) | Phi thực tế trong bài toán địa chỉ tiếng Việt. |
| `TY03` | `'123 Yersins, Phường Bến Thành, Hà Nội'` | `n` là phụ âm cuối tiếng Việt hợp lệ; nới lỏng sẽ phá bộ gõ Telex tiếng Việt (`Tans → Tán`). |
| `TY06` | `'123 Ys Yeen, Phường Ỷ La, Hà Nội'` | Hạ ngưỡng `len > 2` xuống `len >= 2` gây nhiều dương tính giả trên viết tắt 2 chữ cái. |
| `TY08` | `'10 Lê Lợi, Xã Boooongf, Lạng Sơn'` | Lỗi gõ lặp 4 chữ `o` cực kỳ phi thực tế. |
| `MF10` | `'123 Trần Hưng Đạo, gần Nguyễn Trãi, Hà Nội'` | Sau luật ngày 22/12/2026 bỏ phân cấp địa lý, chuỗi có 2 tên đường thì việc nhận `Nguyễn Trãi` vào `ward` là giới hạn mơ hồ tự nhiên; chặn bằng blacklist rất dễ hồi quy. |
| `MF15` | `'Nhà anh Nguyễn Văn B, Phường Cẩm Lệ, TP Đà Nẵng'` | Trùng khớp tên người với tên đường `'Nguyễn Văn Bé'` chỉ là ca gài nhân tạo. |
| `MK13` | `'76 Pham V Chanh, PC L, TPD N'` | Đã được phân loại **`AMBIGUOUS`** và không còn tính fail; hợp lý là trả rỗng dưới luật không phân cấp. |
| `PROC01/02`, `INIT06` | `process(None)`, `process(12345)`, `' Hà Nội '` | Harness chấm bài luôn truyền `str` từ JSON sạch. |
| `ENV01` | [`test_prepared.py`](../tests/test_prepared.py) lỗi trên Python 3.12 | Công cụ legacy không dùng cho bài nộp `Group_01` Teacher v2. |

---

## 4. Đề Xuất Thứ Tự Ưu Tiên & Chỉ Dẫn Kỹ Thuật Cho Dev

### Mức `P0` — Làm ngay (Rủi ro hồi quy gần 0, chặn lỗi `0/10` và sai rõ rệt)

1. **Làm sạch input khởi tạo & chống trùng NFC/NFD** (`INIT01–05`)
   - **Vị trí**: [`address_segmentation/catalog.py#L133-L175`](../address_segmentation/catalog.py#L133-L175)
   - **Cách sửa**: Thay vì `raise ValueError`/`TypeError` ở `_validate_entries`, bỏ qua các phần tử không phải `str`, chuỗi rỗng/khoảng trắng, hoặc chuỗi không có token chữ-số; đồng thời khử trùng các nhãn trùng `unicodedata.normalize("NFC", item)` trong cùng 1 trường trước khi đánh `entry_id`.

2. **Chuẩn hóa dấu thanh cũ/mới đồng nhất** (`TY14`)
   - **Vị trí**: [`address_segmentation/normalize.py`](../address_segmentation/normalize.py)
   - **Cách sửa**: Thêm hàm chuẩn hóa quy tắc đặt dấu thanh tiếng Việt (ví dụ quy về kiểu mới `oà→òa`, `oá→óa`, `oả→ỏa`, `oã→õa`, `oạ→ọa`, `uỳ→ùy`, `uý→úy`, `uỷ→ủy`, `uỹ→ũy`, `uỵ→ụy`, `oè→òe`, `oé→óe`, `oẻ→ỏe`, `oẽ→õe`, `oẹ→ọe`, giữ nguyên chữ hoa/thường) áp dụng ở `normalize_nfc` cho cả lúc nạp từ điển lẫn lúc nhận địa chỉ đầu vào. *Lưu ý*: Giữ nguyên chuỗi `canonical` gốc để trả kết quả khớp chính xác với danh sách đầu vào của thầy.

3. **Ưu tiên `street` khi đứng sau `Hẻm/Ngõ/Ngách/Kiệt <số>` hoặc số nhà đầu chuỗi** (`MF09`, 7 ca `without_ward` / `missing_ward_removed`)
   - **Vị trí**: [`address_segmentation/retrieve.py`](../address_segmentation/retrieve.py) (Stage C exact/folded)
   - **Cách sửa**: Khi một candidate `street` không có marker đứng ngay sau số nhà đầu chuỗi (trước dấu phẩy đầu tiên) hoặc ngay sau cụm `Hẻm/Ngõ/Ngách/Kiệt <số>`, cộng thêm một lượng điểm nhỏ (ví dụ `+5.0`) cho `street` (không cộng cho `ward` không marker), giúp phá thế hòa `100.0` giữa `street` và `ward` đồng âm khi địa chỉ khuyết phường.

4. **Không để `folded` dài hơn xóa `exact` cao điểm hơn khi mâu thuẫn dấu** (`SL05`)
   - **Vị trí**: [`address_segmentation/select.py#L82-L92`](../address_segmentation/select.py#L82-L92)
   - **Cách sửa**: Trong `prune_subsumed`, khi `short.path == "exact"` và `longer.path == "folded"` cùng trường, nếu `short.score > longer.score` hoặc các token dư của `longer` có sự xuất hiện tương ứng trên input nhưng thanh điệu NFC khác với `longer` (`'đống'` vs `'đồng'`), không thêm `short` vào `removed`.

5. **Siết `_is_full_exact_fast_path` theo các ứng viên thắng chọn lọc** (`FP02`)
   - **Vị trí**: [`address_segmentation/matcher.py#L74-L95`](../address_segmentation/matcher.py#L74-L95)
   - **Cách sửa**: Chỉ tính độ phủ token từ những ứng viên thực sự còn được giữ lại (hoặc cùng `field` và không bị các ứng viên mạnh hơn lấn át), tránh để 2 mảnh thua cuộc khác trường (`Phường An` + `Phường Hà`) chặn bước recovery của `'An Hòa'`.

### Mức `P1` — Ưu tiên cao (Bẫy khuyết trường, tiền tố phụ & Telex)

6. **Chặn ảo giác Stage D trên đầu vào có dấu rõ ràng** (`MF01`, `MF02`, `MF08`, 80 ảo giác `missing_ward_unlisted_replaced`)
   - **Vị trí**: [`address_segmentation/approximate.py#L850-L885`](../address_segmentation/approximate.py#L850-L885)
   - **Cách sửa**: Khi input của span có dấu (`observed != span_folded`) và không phải dạng Telex/VNI, tính `nfc_dist` giữa `observed` và `target`. Từ chối ứng viên Stage D nếu:
     - `nfc_dist >= dist + 2` (ví dụ `Hà Đông → Hạ Long` có `dist=2`, `nfc_dist=4`), hoặc
     - `dist == 1` và `nfc_dist >= 2` do vừa sai phụ âm/nguyên âm vừa sai thanh điệu ở vị trí khác (ví dụ `Tân Định → Tân Ninh`), hoặc
     - `dist == 2` nhưng toàn bộ 2 lỗi edit dồn vào một âm tiết ngắn `<= 3` ký tự (`Bến Thành → Tiến Thành`).
   - **Cảnh báo trade-off**: Bắt buộc chạy đối chứng `probe_teacher_v2.py` (đặc biệt `typos_folded`, `three_typos`, `ward_typo`) ngay sau khi thêm rule để đảm bảo không làm rớt recall các ca typo thật.

7. **Bổ sung `Ấp`/`KP`, đường `3-2`↔`3/2`, và tránh cắt nhầm `Xã` sau số nhà** (`SA08`, `SA09`, `NM02`, `MK12`)
   - **Vị trí**: [`address_segmentation/approximate.py#L455`](../address_segmentation/approximate.py#L455), [`address_segmentation/normalize.py`](../address_segmentation/normalize.py), [`address_segmentation/retrieve.py`](../address_segmentation/retrieve.py)
   - **Cách sửa**:
     - Thêm `"ap"`, `"kp"` vào danh sách tiền tố phụ có số đi kèm ở `approximate.py:455` (chỉ tách khi ở đầu đoạn trước tên riêng).
     - Khi gặp pattern `<số>-<số>` (như `3-2`) nằm ngay sau marker đường hoặc số nhà, thử sinh thêm biến thể `/` (`3/2`) trong retrieval/recovery.
     - Trong `infer_components`, nếu token `xã`/`phường` đứng ngay sau số nhà ở đầu chuỗi và nằm trong một tên đường hợp lệ (`Xã Đàn`), không cắt ranh giới thành phần tại `xã`.

8. **Xử lý nốt 27 ca `telex_original`, 9 ca `no_comma` & cân nhắc Telex giữa âm thông dụng**
   - **Vị trí**: [`address_segmentation/typing.py`](../address_segmentation/typing.py) và [`tools/probe_teacher_v2.py`](../tools/probe_teacher_v2.py)
   - **Cách sửa**: Chạy `probe_teacher_v2.py` in chi tiết 27 ca sót của `telex_original` và 9 ca của `no_comma` để vá đúng nguyên nhân gốc; đồng thời cân nhắc mở rộng decoder Telex cho phép dấu thanh đứng ngay sau nguyên âm chính trước phụ âm cuối đơn giản (`Hoafng`, `Thajnh`) với trần số biến thể chặt để không chậm runtime.

### Mức `P2` — Ưu tiên trung bình (Làm nếu còn thời gian)

9. **Chặn `province_initials` 2 chữ cái không marker trong ngữ cảnh `Khu ĐT` / số điện thoại** (`MF11–13`)
   - **Vị trí**: [`address_segmentation/retrieve.py#L385-L397`](../address_segmentation/retrieve.py#L385-L397)
   - **Cách sửa**: Khi `len(window_folded[0]) == 2` và không có marker tỉnh, bỏ qua nếu token liền trước là `khu` (`Khu ĐT`) hoặc token liền sau là dãy số `>= 7` chữ số (`ĐT 0901234567`).

10. **Hỗ trợ `Đặc khu` / `ĐK.` & cân nhắc `Tỉnh Huế`** (`MK07`, `MK08`)
    - **Vị trí**: [`address_segmentation/retrieve.py`](../address_segmentation/retrieve.py) / [`address_segmentation/catalog.py`](../address_segmentation/catalog.py)
    - **Cách sửa**: Thêm pattern `đặc khu` / `đk` cho ward nếu cần hỗ trợ danh sách hành chính 2025; cân nhắc nới `accepts_marker` cho `'tỉnh'` trước `'Thành phố Huế'` (hoặc giữ nguyên vì `public` đang dùng bare `'Huế'`).

11. **Tối ưu scale 23.8k đường** (chỉ cần nếu đề private mở rộng từ điển lên hàng chục nghìn tên)
    - **Vị trí**: [`address_segmentation/retrieve.py#L624`](../address_segmentation/retrieve.py#L624) & [`address_segmentation/approximate.py#L740-L750`](../address_segmentation/approximate.py#L740-L750)
    - **Cách sửa**: Lập chỉ mục viết tắt theo prefix 2 ký tự (thay vì 1 ký tự `'n'`) và lọc nhanh độ dài/ký tự đầu trước khi quét các bucket họ `"Nguyễn"` quá dày.

### Nhóm `Skip / Keep As-Is` (Không nên tốn công)
- `DL11` (Cyrillic), `TY03` (`Yersins`), `TY06` (`Ys Yeen`), `TY08` (`Boooongf`), `MF10` (`gần Nguyễn Trãi`), `MF15` (`Nhà anh Nguyễn Văn B`), `MK13` (`PC L, TPD N` — đã `AMBIGUOUS`), `PROC01/02`, `INIT06`, `ENV01` (`test_prepared.py` trên Python 3.12).

---

## 5. Lệnh Xác Minh Chuẩn Sau Mỗi Đợt Vá Của Dev

```bash
python3 -m tools.build_submission
python3 -m unittest discover -s tests -p 'test_*.py'
python3 -m tools.probe_teacher_v2
python3 -m tools.qa_release_checker --output-dir reports/qa-release-next
```
