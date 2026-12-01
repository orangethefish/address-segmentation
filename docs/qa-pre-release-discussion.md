# Ghi Chú Kiểm Định Pre-Release QA & Nghẽn Thời Gian (`feat/Hinh` @ `0a73556`)

Tài liệu này tổng hợp toàn bộ **11 nhóm lỗi logic/corner case** (kèm ví dụ minh họa, đầu ra thực tế vs kỳ vọng, vị trí gốc `file:line`), **bẫy khuyết trường**, và **phân tích các ca treo/vi phạm ngưỡng thời gian** trên **Python 3.12.3** (môi trường Colab của giảng viên) để team dùng cho buổi discussion và sửa lỗi trước khi nộp bài cuối cùng.

- **Bộ công cụ & test tái hiện**: [`tools/qa_release_checker.py`](../tools/qa_release_checker.py) và [`tests/test_qa_corner_cases.py`](../tests/test_qa_corner_cases.py)
- **Đối tượng kiểm định**: [`Group_01/Group_01.py`](../Group_01/Group_01.py) (xuất từ `address_segmentation/` tại commit `0a73556`)

---

## 1. Tổng Hợp Vi Phạm Ngưỡng Thời Gian & Nghẽn CPU (`Avg <= 10 ms`, `Max <= 100 ms`)

Đo bằng `time.perf_counter_ns()` bọc trực tiếp quanh `Solution.process(s)` trên **Python 3.12.3**:

| Workload | Số mẫu (`n`) | Mean (ms) | Ngưỡng Avg (`<= 10 ms`) | p95 (ms) | Max (ms) | Ngưỡng Max (`<= 100 ms`) |
|---|---:|---:|:---:|---:|---:|:---:|
| `public` (3 passes) | 600 | 1.329 | PASS | 3.261 | 10.860 | PASS |
| `qa_corner_cases` | 103 | 2.068 | PASS | 4.797 | 36.592 | PASS |
| `public_perturbed` (11×200) | 2,200 | 1.384 | PASS | 3.743 | 16.181 | PASS |
| `noisy_long` (tới 41k ký tự) | 16 | 8.570 | PASS *(sát ngưỡng)* | 33.010 | 33.010 | PASS |
| **`scale_23.8k_exact`** (23.8k đường, khớp chuẩn) | 200 | **47.207** | **VIOLATE (4.7x)** | 117.127 | **148.701** | **VIOLATE** |
| **`scale_23.8k_recovery`** (23.8k đường, typo) | 60 | **68.366** | **VIOLATE (6.8x)** | 114.129 | **215.463** | **VIOLATE (2.2x)** |

### Top các ca chậm nhất & Nguyên nhân gốc (`cProfile`)
1. **Ca khớp chính xác dài chỉ 78–90 ký tự (`postings=0, verifications=0`) nhưng tốn `117–148.7 ms`**:
   - Ví dụ (`scale_182`, **148.70 ms**): `'Đường Phố Nguyễn Thu Thắng Nam Phố Nguyễn Thu Thắng Nam, Phường 56, Tỉnh Hưng Yên'` (`81` ký tự).
   - Kết quả `cProfile` (`0.467s` tổng thời gian profile): **75.6% CPU (`0.353s`)** nằm ở [`conflicts_with_marker()`](../address_segmentation/retrieve.py#L284-L292) bị gọi **44,326 lần** (kéo theo `88,657` lần `find_preceding_marker()` và `101,562` lần `is_valid_marker_delimiter()`) bên trong vòng lặp viết tắt tại [`retrieve.py:530-531`](../address_segmentation/retrieve.py#L530-L531):
     ```python
     for entry in catalog.lookup_abbreviation_starts(length, first):
         if conflicts_with_marker(tokens, i, entry.field, address):
             continue
     ```
   - **Gốc rễ**: `conflicts_with_marker(tokens, i, entry.field, address)` **không phụ thuộc vào `entry`**, chỉ phụ thuộc vào `(i, entry.field)`. Trên từ điển 23.800 đường, từ `'Nguyễn'` trả về hàng nghìn entry, khiến hàm kiểm tra marker chạy lặp vô ích hàng chục nghìn lần **trước khi** kiểm tra `all(name.startswith(short) ...)`.
   - **Hướng sửa**: Cache / tính trước tập `conflicting_fields` cho từng vị trí `i` trước vòng lặp `for entry`, và đẩy kiểm tra `conflicts_with_marker` xuống **sau** `all(name.startswith(short) ...)`.

2. **Ca typo trên họ phổ biến (`scale_rec_typo_9`, **215.46 ms**, `postings=12,000`, `exhausted=True`)**:
   - Ví dụ: `'123 Đường Phố Nguyễn Bảo Lâm Naz, Phường 17, Tỉnh Bình Phước'` (`60` ký tự, sai 1 chữ cuối).
   - Kết quả `cProfile`: ~50% thời gian đốt vào `13,100` lần gọi `conflicts_with_marker()` ở Stage C; ~50% còn lại là `passes_edit_bounds()` duyệt cạn `12,000` postings trên bucket họ `"Nguyễn ..."` tại [`approximate.py:480-494`](../address_segmentation/approximate.py#L480-L494) rồi vẫn bị `budget_exhausted` → trả về `street: ""`.
   - **Hướng sửa**: Lọc nhanh theo độ dài / prefix đầu trước khi duyệt sâu postings khi bucket quá dày.

---

## 2. Kết Quả Perturbation Trên `public.json` (200 ca × 3 trường = 600 trường)

| Kịch bản Perturbation | Đúng / 600 | Điểm / 10 | Ảo giác (`halluc`) | Sai nhãn (`wrong`) | Bỏ sót (`miss`) | Mean (ms) |
|---|---:|---:|---:|---:|---:|---:|
| `clean_public` (chuẩn) | 600/600 | **10.00** | 0 | 0 | 0 | 0.839 |
| `missing_street_removed` (bỏ đường) | 600/600 | **10.00** | 0 | 0 | 0 | 0.353 |
| `missing_province_removed` (bỏ tỉnh) | 600/600 | **10.00** | 0 | 0 | 0 | 0.449 |
| `missing_ward_removed` (bỏ phường) | 588/600 | **9.80** | 0 | 0 | 12 | 0.680 |
| **`missing_ward_unlisted_replaced`** (phường ngoài từ điển) | **515/600** | **8.58** | **80** | 0 | 5 | 0.916 |
| **`alley_12A_plus_street_typo`** (`Ngõ 12A ` + 1 lỗi typo) | **400/600** | **6.67** | 0 | 6 | 194 | 0.950 |
| **`hyphen_delim_and_slash_sep`** (phân cách `-` hoặc `/`) | **353/600** | **5.88** | 0 | 23 | 224 | 1.123 |
| **`parenthetical_delivery_note`** (`(gần đường Quang Trung)`) | **402/600** | **6.70** | 0 | **123** | 75 | 2.817 |
| `legacy_3tier_district_inserted` (chèn Quận/Huyện cũ) | 600/600 | **10.00** | 0 | 0 | 0 | 3.306 |
| **`telex_terminal_all`** (Telex cuối âm) | **231/600** | **3.85** | 0 | 2 | 367 | 1.642 |
| **`telex_midword_all`** (Telex giữa âm) | **114/600** | **1.90** | 0 | 1 | 485 | 2.152 |

---

## 3. Chi Tiết 11 Nhóm Lỗi & Ví Dụ Minh Họa (`77 BUG`, `4 CRASH`, `2 SUSPECT_FAILED`)

### Nhóm 1 — Crash sập toàn bộ Notebook (`0/10` điểm) & Dữ liệu từ điển ([`catalog.py`](../address_segmentation/catalog.py#L135-L175))
- Trong `GettingStarted_v2.ipynb`, `solution = Solution(...)` chạy **ngoài** `try...except` của Cell 6.
  - `list_street = ["Lê Duẩn", "", "Nguyễn Trãi"]` hoặc `public_list_street.txt.splitlines()` không `.strip()` (dòng 0 đang trống) → **CRASH `ValueError`** (`0/10`).
  - `list_street = ["Lê Duẩn", "---"]` → **CRASH `ValueError`**; `None` trong list → **CRASH `TypeError`**.
  - Trùng nhãn NFC và NFD trong cùng list → tự hòa điểm thành `street: ""` (`INIT05`).
  - `tools/build_submission.py:30` đổi `None -> ""`: nếu private test chấm trường khuyết bằng `None`/`null` thì các ca khuyết trường đều bị `0` điểm (`PROC08`).

### Nhóm 2 — Bẫy Khuyết Trường & Ảo giác bịa nhãn ([`approximate.py`](../address_segmentation/approximate.py#L549-L566), [`retrieve.py`](../address_segmentation/retrieve.py#L334-L350), [`select.py`](../address_segmentation/select.py#L148-L218))
- `'12 Lê Duẩn, Phường Bến Thành, Thành phố Hồ Chí Minh'` *(không có `Bến Thành`)* → Thực tế: **`ward: 'Tiến Thành'`** | Kỳ vọng: `ward: ''`.
- `'12 inh Công Tráng, Phường Tân Định, Thành phố Hồ Chí Minh'` → Thực tế: **`street: '', ward: 'Tân Ninh'`** | Kỳ vọng: `street: 'Đinh Công Tráng', ward: ''`.
- `'123 Đường An Lạc, Phường Hà Đông, Thành phố Hà Nội'` → Thực tế: **`ward: 'Hạ Long'`** | Kỳ vọng: `street: '', ward: ''`.
- `'Nhà anh Nguyễn Văn B, Phường Cẩm Lệ, TP Đà Nẵng'` → Thực tế: **`street: 'Nguyễn Văn Bé'`** | Kỳ vọng: `street: ''`.
- `'Số 10, Khu ĐT Dịch Vọng, Phường Dịch Vọng'` → Thực tế: **`province: 'Đồng Tháp'`** | Kỳ vọng: `province: ''` *(thêm `, HN` → mất luôn `'Hà Nội'`)*.
- `'123 Trần Hưng Đạo, gần Nguyễn Trãi, Hà Nội'` → Thực tế: **`ward: 'Phường Nguyễn Trãi'`** | Kỳ vọng: `ward: ''`.
- `'50 Quang Trung, Thành phố Đà Nẵng'` → Thực tế: `street: '', ward: ''` | Kỳ vọng: `street: 'Quang Trung', ward: ''`.

### Nhóm 3 — Lỗi ngay trên Pattern sinh đề của Thầy trong `public.json` ([`approximate.py`](../address_segmentation/approximate.py#L189), [`normalize.py`](../address_segmentation/normalize.py#L79))
- Mất `'Đ'` đầu đường có chữ số (100% các đường `Đ*` có số trong `public_list_street.txt` fail): `'210 ắc Lập 3, Phường Thủy Xuân, Thành phố Huế'` → `street: ''` (kỳ vọng `'Đắc Lập 3'`); tương tự `'15 ông Thạnh 1'`, `'15 ông Trà 1'`, `'15 ầm Sen 22'`, `'15 ồng Bài 3'`, `'15 ồng Trí 2'`, `'15 C 10'`, `'15 CD 05'`, `'15 X - 049'`.
- Mất `'Đ'` gặp cặp gần dấu: `'12 inh Công Tráng, Phường Bồ Đề, Thành phố Hà Nội'` → `street: ''` (hòa điểm với `'Đinh Cõng Tráng'` dù có rõ chữ `ô`).
- Số nhà hậu tố chữ cái tách rời (mẫu câu 125 `public.json`): `'74/59 B ÂuCơ, ...'` & `'74/59 B Lê Laj, ...'` → `street: ''`.
- Số nhà dính liền đường: `'123Lê Duẩn, ...'` & `'56/33Phạm Viết Chánh, ...'` → `street: ''`.

### Nhóm 4 — Tiền tố phụ `Ngách/Kiệt/Hẻm/Ngõ/Tầng/Lô/Ấp/KP` + typo ([`approximate.py`](../address_segmentation/approximate.py#L357-L360))
- `'Ngách 34/9 Nguyễn Khắc Việtn, ...'`, `'Kiệt 74 Võ Văn Kiệtt, ...'`, `'Hẻm 122 Nguyễn Thái Họcc, ...'`, `'Ngõ 76 Yên Phuj, ...'`, `'Số nhà 56 Lê Duẩnn, ...'`, `'Tầng 2 số 56 Phạm Viết Chnáh, ...'`, `'Lô A5 Phạm Viết Chnáh, ...'`, `'Ấp 3 Hòa Phuu, Cần Thơ'`, `'KP 2 Bến Thànhh, ...'` → đều mất trắng `street` / `ward` (`''`).

### Nhóm 5 — Marker viết dính, Đa dấu chấm (`T.P.`) & Marker nhúng ([`retrieve.py`](../address_segmentation/retrieve.py#L51-L100), [`approximate.py`](../address_segmentation/approximate.py#L342-L352))
- `'Đường Phạm Viết Chánh, Phường Cẩm Lệ, ThànhphốĐà Nẵng'` → `province: ''`.
- `'Phố Lê Khôi, T.P. Lào Cai'` → Thực tế: **`ward: 'Lào Cai', province: ''`** | Kỳ vọng: `ward: '', province: 'Lào Cai'`.
- `'12 Lê Duẩn, PHương An, Thành phố Huế'` → `ward: ''` (guard marker khóa nhầm `'PHương'`).
- `'12 Lê Duẩn, Phường Phố Hiếns, Tỉnh Hưng Yên'` → `ward: ''` (cắt nhầm tại `'Phố'`).
- `'Ngõ Số 177 Đ. Quang Trung, Phường Quang Trung, Tỉnh Thanh Hóa'` → Thực tế: **`street: 'Quang Trung'`** | Kỳ vọng: `'Ngõ Số 177 Đường Quang Trung'`.
- `'76 Pham V Chanh, PC L, TPD N'` → `ward: '', province: ''`.

### Nhóm 6 — Dấu phân cách `/`, `-`, `|`, `.` & Homoglyph OCR ([`normalize.py`](../address_segmentation/normalize.py#L83), [`approximate.py`](../address_segmentation/approximate.py#L41))
- `'12 Lê Duẩn/Bồ Đề/Hà Nội'` → **`{'street': '', 'ward': '', 'province': ''}`**.
- `'12 Pham Viet Chnah - Cam Le - Da Nang'` (và `|`, `.`) → `street: ''`.
- `'Phuong Vinh Nguyen - Hue'` → `province: ''` (`'Nguyen - Hue'` khớp nhầm đường `'Nguyễn Huệ'`).
- `'12 Lê Duẩn, P. Bồ Đềe Hà Nội'` → `ward: ''`; `'12 Lê Duẩn, Phường Bồ Đề, ТP. НN'` (Cyrillic `Т`, `Н`) → `province: ''`.

### Nhóm 7 — Tên đường số, Mã bưu chính & Viết tắt chữ-số ([`retrieve.py`](../address_segmentation/retrieve.py#L351-L354), [`catalog.py`](../address_segmentation/catalog.py#L221))
- `'120 Đường 3/2, Phường Hải Châu, Thành phố Đà Nẵng'` → `street: ''` (không map sang `'3 Tháng 2'`).
- `'123 Đường 3 Tháng 2 700000, ...'` → `street: ''` (bị chặn bởi mã bưu chính `700000`).
- `'Số 461 ĐCD 5, Phường Mường Lay, Tỉnh Điện Biên'` → `street: ''` (khác `'ĐCD 05'`).
- `'123 QL13, ...'` & `'123 CMT8, ...'` → `street: ''`.

### Nhóm 8 — Bộ gõ Telex/VNI, Từ mượn tiếng Anh & Dấu cũ/mới ([`typing.py`](../address_segmentation/typing.py#L35-L205))
- `'12 UNIS Roads, Phường Tây Hồ, Thành phố Hà Nội'` & `'12 Exports, Phường Cẩm Lệ, Thành phố Đà Nẵng'` → `street: ''` (`contradicts_tone` tưởng `'s'` cuối là dấu sắc Telex).
- `'12 Lê Duẩn, Phường Phú Xuân, TP. Hues'` / `'TP. Hue61'` → `province: ''`.
- `'12 Lê Duẩn, Phường muwowngf toong, Tỉnh Điện Biên'` → `ward: ''` (`'oo'` thật bị biến thành `'ô'`).
- `'123 Nguye4n Trãi, ...'`, `'12 Lê Duẩn, PhuongfCamLe, ...'`, `'10 Lê Lợi, Phường An Hoà, Khánh Hòa'` (khi có `'An Hòa'`/`'An Hóa'`) → đều fail.

### Nhóm 9 — Bẫy Chọn lọc `select.py`, Ghi chú giao hàng & Tràn `top_k=8` ([`select.py`](../address_segmentation/select.py#L64-L175))
- `'12 Lê Duẩn, Phường Bồ Đề, Thành phố Hà Nội (gần đường Quang Trung)'` → **`street: 'Quang Trung'`**.
- `'12 Lê Duẩn, Phường Bồ Đề, TP. HCM (gửi từ Hà Nội)'` → **`province: 'Hà Nội'`**.
- `'123 Trần Hưng Đạo, Phường An Bình Đống, Hà Nội'` → **`ward: 'Phường An Bình Đồng'`** (folded dài đè exact ngắn).
- `'Góc đường Láng và Trần Hưng Đạo, Hà Nội'` → **`street: 'Đường Láng'`** (bất đối xứng `+5.0`).
- `'12 Lê Duẩn, Phường Bồ Đề, Hà Nội, ... (lặp 9 lần)'` → `province: ''` (`pruned_fields`).

### Nhóm 10 — Fast-Path bỏ qua sớm & Cạn ngân sách ([`matcher.py`](../address_segmentation/matcher.py#L82-L92), [`approximate.py`](../address_segmentation/approximate.py#L321))
- `'123 An Ha, Phường Bến Thành, Hà Nội'` → `street: ''` (2 mảnh thua cuộc phủ token kích hoạt fast-path).
- `'a,' * 128 + '123 Lê Duẩnn, Phường Bồ Đề, Thành phố Hà Nội'` → `street: ''` (`max_fuzzy_spans=128`).

### Nhóm 11 — Vi phạm ngưỡng thời gian trên Scale `23,800` đường
*(Đã phân tích chi tiết ở Mục 1 bên trên.)*

---

## 4. Lệnh Tái Hiện Nhanh

```bash
# Chạy kiểm định toàn diện + sinh qa_report.json & 2 biểu đồ histogram
python3 -m tools.qa_release_checker --output-dir reports/qa-release

# Chạy bộ unit test corner-case cho Dev
python3 -m unittest tests/test_qa_corner_cases.py -v
```
