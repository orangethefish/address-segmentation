# Hướng Dẫn Kiểm Định QA, Môi Trường Test & Giải Nghĩa Chi Tiết Từng Testcase (`b5d593a`)

> Cập nhật sau `b5d593a` — Các bảng dưới đây ghi lại kết quả tại commit cũ. Bản dùng chỉ mục `ASIDX004` đã xử lý lỗi `ENV01` trên Python 3.12 và bổ sung kiểm thử `PreparedMatcher` khi bật `enable_guess`.

Tài liệu này mô tả toàn bộ **môi trường kiểm thử**, **kiểm tra quy tắc nộp bài `.ipynb`**, **quy trình QA 4 cổng**, và **ý nghĩa chi tiết (meaning detail) của từng testcase một** tại commit **`b5d593a`**: **17** kiểm tra hợp đồng & crash (Gate 1), **103** corner cases QA (Gate 2 & 3), **11** kịch bản perturbation + **35+10** kịch bản probe (Gate 3B), **6** workload đo hiệu năng (Gate 4), và **17** file `unittest` của repo.

---

## 1. Môi Trường Kiểm Thử, Thiết Lập Chuẩn & Kiểm Tra Quy Tắc `.ipynb`

| Thành phần | Cấu hình thực tế | Vai trò & Lưu ý |
|---|---|---|
| **Hệ điều hành & Python** | Linux, **Python `3.12.3`** | Mô phỏng sát môi trường Google Colab của giảng viên. *(Lưu ý: `tests/test_prepared.py` lỗi 1 test trên 3.12 do dùng `marshal(..., allow_code=False)` chỉ có từ Python 3.13+, không ảnh hưởng bài nộp `Group_01`.)* |
| **Phụ thuộc khi chạy bài nộp** | **100% Python Standard Library** | Xác minh bằng subprocess cô lập `python3 -I -S` chạy tại `/tmp` (`assert importlib.util.find_spec('address_segmentation') is None`). |
| **Phụ thuộc của công cụ QA** | `matplotlib` (`Agg`), `numpy` | Chỉ dùng để vẽ `runtime_histogram.png` và `slowest_cases.png` trong `tools/qa_release_checker.py`. |
| **Cách đo thời gian chạy** | `time.perf_counter_ns()` | Bọc trực tiếp quanh từng lệnh gọi `sol.process(addr)` (đơn vị nanosecond → quy đổi ms), tách riêng thời gian khởi tạo từ điển (`construction_ms`). |
| **Ngưỡng chấm hiệu năng** | **`Avg <= 10.0 ms`**, **`Max <= 100.0 ms`** | Áp dụng cho từng workload; vượt ngưỡng nào sẽ gắn cờ `VIOLATE` trên biểu đồ và báo cáo JSON. |
| **Cơ chế chấm điểm Teacher v2** | `correct_fields / (3 * N) * 10` | Chấm độc lập 3 trường `province`, `ward`, `street`. Theo cập nhật ngày **22/12/2026**, **bỏ ràng buộc phân cấp địa lý** (3 trường trong 1 địa chỉ có thể lấy từ 3 nơi hoàn toàn không liên quan); `Solution(...)` chạy **ngoài** `try...except` Cell 7 nên crash `__init__` = `0/10`. |

### 1.1. Kiểm tra quy tắc `Group_01/Group_01.ipynb` (`Quick start_v2.docx` & `GettingStarted_v2.ipynb`) & Đối chiếu chạy trực tiếp `.ipynb` vs QA (`.py`)

- **Kiểm tra tuân thủ quy tắc nộp bài trên `Group_01/Group_01.ipynb` (`b7cddfc`)**:
  - Đúng **7 code cells**; toàn bộ `outputs` và `execution_count` đều đã được xóa (`None` / `[]`).
  - Cell 1 đặt `TEAM_NAME = 'Group_01'`; Cell 2–3 không dùng `drive.mount` hay `!pip`/`!gdown`; Cell 4 gồm **10 dòng import stdlib đã khử trùng** (`gc`, `math`, `re`, `unicodedata`, `bisect`, `collections`, `collections.abc`, `dataclasses`, `itertools`, `typing`); Cell 5 chứa **duy nhất `class Solution`** ở top-level (`__init__` chuẩn bị chỉ mục và gọi `gc.collect()`, `process` xử lý từng chuỗi); Cell 6–7 giống hệt nguyên bản `GettingStarted_v2.ipynb`.
  - Toàn bộ công cụ kiểm định (`qa_release_checker.py`, `probe_teacher_v2.py`, `benchmark_solution.py`, `test_qa_corner_cases.py`) đều nạp trực tiếp `Solution` từ `Group_01/Group_01.ipynb` qua `load_solution_class()` làm mặc định.
- **Chạy mô phỏng Colab Cell 7 cô lập trong `/tmp` (`public.json`, 3 lượt)**:
  - `init_ms`: `22.4 – 24.9 ms`
  - Pass 1 / 2 / 3: **`600/600` (`10.0/10`)**, `avg = 0.296 – 0.316 ms`, `max = 0.776 – 1.444 ms`, `0` exceptions (Cell 7 rounded `avg_time_sec = 0.0003`, `max_time_sec = 0.0008 – 0.0014`).
- **Kết quả chạy trực tiếp `Group_01/Group_01.ipynb` trên toàn bộ 6 workload QA (`reports/qa-release-ipynb/qa_report.json`) & 3 workload `benchmark_solution.py`** (tất cả đều **PASS `Avg <= 10.0 ms` & `Max <= 100.0 ms`**, **0 GC spikes**):

| Workload (`Group_01.ipynb`) | Mean (ms) | p95 (ms) | Max (ms) | Ngưỡng (`Avg<=10 / Max<=100`) |
|---|---:|---:|---:|:---:|
| QA `public` (`n=600`) | `0.306` | `0.546` | `1.544` | **PASS / PASS** |
| QA `qa_corner_cases` (`n=103`) | `0.414` | `0.640` | `1.696` | **PASS / PASS** |
| QA `public_perturbed` (`n=2,200`) | `0.413` | `0.739` | `1.468` | **PASS / PASS** |
| QA `noisy_long` (`n=16`) | `1.718` | `6.496` | `6.496` | **PASS / PASS** |
| QA `scale_23.8k_exact` (`n=200`) | `0.631` | `1.689` | `2.578` | **PASS / PASS** |
| QA `scale_23.8k_recovery` (`n=60`) | `2.992` | `5.074` | `5.443` | **PASS / PASS** |
| Bench `public` (5 passes) | `0.300` | `0.549` | `1.529` | **PASS / PASS** |
| Bench `scale` (5 passes) | `0.602` | `1.579` | `4.225` | **PASS / PASS** |
| Bench `noisy` (5 passes) | `1.688` | `6.052` | `9.812` | **PASS / PASS** |

### Lệnh chạy 4 lớp kiểm thử chuẩn
```bash
# 1. Bộ QA Release Checker toàn diện (Gate 1 -> 4 + JSON + 2 biểu đồ)
python3 -m tools.qa_release_checker --output-dir reports/qa-release-final

# 2. Bộ Probe sát bộ sinh đề Teacher v2 (35 kịch bản chuẩn + 10 kịch bản --boundaries)
python3 -m tools.probe_teacher_v2
python3 -m tools.probe_teacher_v2 --boundaries

# 3. Toàn bộ bộ unit test native của repo (230 tests)
python3 -m unittest discover -s tests -p 'test_*.py'

# 4. Benchmark hiệu năng chuyên sâu
python3 -m tools.benchmark_solution
```

---

## 2. Kiến Trúc Quy Trình QA 4 Cổng & 20 Bộ Từ Điển Kiểm Thử

```mermaid
flowchart LR
    G1["Gate 1: Contract & Crash (17 checks: INIT, PROC, NB, ENV)"] --> G23["Gate 2 & 3: 103 Corner Cases (9 nhom bay thuat toan)"]
    G23 --> G3B["Gate 3B: 11 Public Perturbations + 35/10 Teacher v2 Probes"]
    G3B --> G4["Gate 4: 6 Runtime Workloads + Top-15 Profiling + Histogram"]
```

### Danh sách 20 bộ từ điển kiểm thử trong `build_custom_dictionaries` + bộ tổng hợp
- **`public`**: Từ `teacher-info/v2_2_level_address/` gồm **`32` tỉnh**, **`125` phường/xã**, **`409` đường** *(file `public_list_street.txt` có `410` dòng vì dòng 0 bị trống)* và **`200` câu** trong `public.json`.
- **19 bộ từ điển vi mô (cô lập từng hiện tượng)**:
  - `ethnic` & `ethnic_no_apos`: Kiểm tra tên dân tộc có dấu nháy đơn (`D'Ran`, `Ea H'leo`, `Đắk R'Lấp`, `K'Bang`) và đường `3/2`, `30/4`.
  - `dac_khu`: Kiểm tra cấp hành chính mới 2025 (`Đặc khu Côn Đảo`, `Đặc khu Phú Quốc`).
  - `hue_alt`: Kiểm tra `Thành phố Huế`, `Phường Thuận Hóa` với marker `Tỉnh Huế` / `ThịtrấnCửa Tùng`.
  - `xadan`: Đường `Xã Đàn` chứa chữ `Xã` dễ cắt nhầm thành marker phường/xã.
  - `tone_tie`: Các cặp gần thanh điệu (`An Hòa` / `An Hóa`, `An Bình` / `An Bình Đồng`).
  - `roman_an`: Bẫy số La Mã (`Phường IV`, `Phường IX`) khớp nhầm vào `Phường An`.
  - `cross_theft`: Trường hợp 2 tên đường trong cùng câu (`Trần Hưng Đạo`, `Nguyễn Trãi`) khi thiếu phường.
  - `fastpath_so` & `fastpath_cross`: Bẫy `_is_full_exact_fast_path` (nhầm `An Sơ` thành kết thúc, hoặc `Phường An` + `Phường Hà` phủ `An Ha`).
  - `loanword_yersin`, `short_len2`, `telex_ooo`: Từ mượn `Yersin`, âm tiết 2 chữ `Ý Yên`, và từ 3 chữ `o` liên tiếp `Xã Boòng`.
  - `minh_khai`, `missing_ward_collision`, `lang_conj`, `vinh_nguyen`, `ap_kp`, `legacy_3tier`, `initials_trap`: Bẫy chứa hậu tố, đụng độ đường/phường `Quang Trung`, liên từ `Đường Láng & Trần Hưng Đạo`, gạch nối `Vĩnh Nguyên - Huế`, tiền tố `Ấp`/`KP`, địa danh 3 cấp cũ (`Hoàn Kiếm`, `Nha Trang`), và viết tắt `ĐT` (`Đồng Tháp` vs `Khu ĐT` / `ĐT 0901234567`).
- **Bộ tổng hợp quy mô lớn**: `scale_23.8k` (`23,800` đường, `340` phường, `34` tỉnh, `seed=47`) và `noisy` (`2` tỉnh, `2` phường, `3` đường — sinh chuỗi lặp tới `41,006` ký tự).

---

## 3. Chi Tiết Gate 1: 17 Kiểm Tra Hợp Đồng & Crash (`INIT`, `PROC`, `NB`, `ENV`)

| Check ID | Mức độ | Trạng thái (`b5d593a`) | Vị trí đích | Ý nghĩa kiểm thử chi tiết |
|---|---|---|---|---|
| `INIT01_internal_blank_line` | P0 | **PASS** | `build_submission.py:18-48` | Chèn dòng trống `""` vào giữa `list_street`. Đã được `Solution.__init__` làm sạch trước khi nạp `Catalog` (tránh crash `0/10` ngoài Cell 7). |
| `INIT02_raw_public_list_street_unstripped` | P0 | **PASS** | `build_submission.py:18-48` | Đọc `public_list_street.txt` bằng `.splitlines()` không `.strip()` (dòng 0 đang trống) → đã lọc an toàn trong `Solution.__init__`. |
| `INIT03_punctuation_only_entry` | P0 | **PASS** | `build_submission.py:18-48` | Chèn dòng chỉ chứa dấu câu `"---"` vào danh sách từ điển → đã bỏ qua an toàn khi không có token chữ/số. |
| `INIT04_non_string_entry` | P0 | **PASS** | `build_submission.py:18-48` | Chèn `None` vào trong danh sách từ điển → đã bỏ qua an toàn trong `Solution.__init__`. |
| `INIT05_nfc_nfd_duplicate_self_tie` | P1 | **PASS** | `build_submission.py:18-48` | Nạp cùng 1 tên đường ở cả 2 dạng NFC và NFD → đã khử trùng theo NFC ngay khi nạp để không tự hòa điểm. |
| `INIT06_whitespace_padded_label` | P2 | **SUSPECT** | `catalog.py:189` | Nhãn từ điển có khoảng trắng thừa `' Hà Nội '` → cảnh báo nhãn trả về giữ nguyên khoảng trắng gốc của từ điển. |
| `PROC01_none_input` | P2 | **PASS** | `build_submission.py` | Đầu vào không phải chuỗi → trả ba trường `None`, không làm dừng notebook. |
| `PROC02_int_input` | P2 | **PASS** | `build_submission.py` | Đầu vào không phải chuỗi → trả ba trường `None`, không làm dừng notebook. |
| `PROC03_empty_string` | P1 | **PASS** | `build_submission.py:36-48` | Gọi `process("")` → trả về ba trường `None`, không crash. |
| `PROC04_punct_only` | P1 | **PASS** | `build_submission.py:36-48` | Gọi `process(",,, ;;; ---")` → chỉ có dấu phân cách, trả về 3 trường `None`. |
| `PROC05_emoji_only` | P1 | **PASS** | `build_submission.py:36-48` | Gọi `process("🏠🚗📍")` → chuỗi emoji không có token chữ/số, trả rỗng an toàn. |
| `PROC06_lone_surrogate` | P1 | **PASS** | `build_submission.py:36-48` | Địa chỉ chứa ký tự surrogate lỗi `"\ud800"` → bộ tokenize/Unicode chạy bình thường không crash. |
| `PROC07_return_dict_mutation` | P0 | **PASS** | `matcher.py:309` | Sửa dict kết quả lần 1 rồi gọi lần 2 → luôn trả về dict mới hoàn toàn, không dùng chung tham chiếu. |
| `PROC08_missing_is_none_contract` | P0 | **PASS** | `build_submission.py` | Trường không có phải là `None`, vì đáp án private ghi `null`. |
| `NB01_structure_and_grader_cells` | P0 | **PASS** | `Group_01/Group_01.ipynb` | Kiểm tra notebook đúng 7 code cells, đã xóa output/`execution_count`, giữ nguyên 2 cell chấm điểm của thầy, không chứa `drive.mount`, mọi hàm nằm gọn trong `class Solution`. |
| `NB02_isolated_py_ipynb_parity` | P0 | **PASS** | `Group_01.py` & `.ipynb` | Chạy cô lập bằng `python3 -I -S` từ `/tmp` (cấm import `address_segmentation`), xác nhận `.py` và `.ipynb` cho kết quả giống hệt nhau. |
| `ENV01_python312_test_prepared_error` | P2 | **SUSPECT** | `prepared.py:45` | Ghi nhận khác biệt môi trường Python 3.12.3 với legacy `marshal(..., allow_code=False)` trong `tests/test_prepared.py`. |

---

## 4. Chi Tiết Gate 2 & 3: Toàn Bộ 103/103 QA Corner Cases (`95/103 PASS`)

### 4.1. `Cat1_MissingField_Traps` (`14/18 PASS` — Bẫy khuyết trường & ảo giác bịa nhãn)

| Case ID | Dict | Đầu vào (Input) | Kỳ vọng (`street \| ward \| province`) | Trạng thái (`b5d593a`) | Ý nghĩa chi tiết (Meaning Detail) |
|---|---|---|---|---|---|
| `MF01_unlisted_ward_tan_dinh` | `public` | `12 inh Công Tráng, Phường Tân Định, Thành phố Hồ Chí Minh` | `Đinh Công Tráng \|  \| Hồ Chí Minh` | **FAIL** | Bản này trả `Đinh Công Tráng \| Tân Ninh \| Hồ Chí Minh`; đánh đổi đã biết (mục 8). |
| `MF02_unlisted_ward_ben_thanh` | `public` | `12 Lê Duẩn, Phường Bến Thành, Thành phố Hồ Chí Minh` | `Lê Duẩn \|  \| Hồ Chí Minh` | **PASS** | Phường ngoài từ điển `Bến Thành` không còn bị Stage D bịa thành `Tiến Thành`. |
| `MF03_unlisted_ward_da_kao` | `public` | `12 Lê Duẩn, Phường Đa Kao, Thành phố Hồ Chí Minh` | `Lê Duẩn \|  \| Hồ Chí Minh` | **PASS** | Phường ngoài từ điển ngắn `Đa Kao` trả về `None`. |
| `MF04_unlisted_ward_hang_dao` | `public` | `12 Lê Duẩn, Phường Hàng Đào, Thành phố Hà Nội` | `Lê Duẩn \|  \| Hà Nội` | **PASS** | Phường cũ ngoài từ điển `Hàng Đào` trả về `None`. |
| `MF05_unlisted_ward_roman_IV` | `roman_an` | `123 Nguyễn Trãi, Phường IV, Thành phố Hồ Chí Minh` | `Nguyễn Trãi \|  \| Thành phố Hồ Chí Minh` | **PASS** | Số La Mã `Phường IV` không bị edit-distance 2 ép về `Phường An`. |
| `MF06_unlisted_ward_roman_IX` | `roman_an` | `123 Nguyễn Trãi, Phường IX, Thành phố Hồ Chí Minh` | `Nguyễn Trãi \|  \| Thành phố Hồ Chí Minh` | **PASS** | Số La Mã `Phường IX` không bị ép về `Phường An`. |
| `MF07_unlisted_ward_ha_giang` | `public` | `123 Đường Lê Lai, Phường Hà Giang, Tỉnh Tuyên Quang` | `Lê Lai \|  \| Tuyên Quang` | **PASS** | `Phường Hà Giang` ngoài từ điển không bị viết tắt `ha` ghép ảo thành `Hương An`. |
| `MF08_unlisted_street_ha_dong_cross` | `public` | `123 Đường An Lạc, Phường Hà Đông, Thành phố Hà Nội` | ` \|  \| Hà Nội` | **FAIL** | Bản này trả `None \| Hạ Long \| Hà Nội`; đánh đổi đã biết (mục 8). |
| `MF09_missing_ward_street_only_quang_trung` | `missing_ward_collision` | `50 Quang Trung, Thành phố Đà Nẵng` | `Quang Trung \|  \| Thành phố Đà Nẵng` | **PASS** | Nhờ thưởng `+5.0` ngữ cảnh đường sau số nhà đầu câu (`follows_leading_house_or_alley`), `Quang Trung` thắng đúng `street`. |
| `MF10_missing_ward_second_street_steals` | `cross_theft` | `123 Trần Hưng Đạo, gần Nguyễn Trãi, Hà Nội` | `Trần Hưng Đạo \|  \| Hà Nội` | **FAIL** | *(Tầng 3)* Khuyết phường nhưng có thêm tên đường thứ 2 (`gần Nguyễn Trãi`) nên nhận `Nguyễn Trãi` vào `ward` theo luật không phân cấp. |
| `MF11_missing_province_khu_dt_hallucinates` | `initials_trap` | `Số 10, Khu ĐT Dịch Vọng, Phường Dịch Vọng` | ` \| Phường Dịch Vọng \| ` | **PASS** | `ĐT` sau `Khu` không còn bị nhận nhầm thành `Đồng Tháp`. |
| `MF12_missing_province_dt_phone_hallucinates` | `initials_trap` | `123 Lê Lợi, Phường Bến Thành, ĐT 0901234567` | `Lê Lợi \| Phường Bến Thành \| ` | **PASS** | `ĐT` trước dãy số điện thoại `>= 7` chữ số không còn bị nhận nhầm thành `Đồng Tháp`. |
| `MF13_khu_dt_ties_real_hn` | `initials_trap` | `Số 10, Khu ĐT Dịch Vọng, Phường Dịch Vọng, HN` | ` \| Phường Dịch Vọng \| Hà Nội` | **PASS** | `ĐT` trong `Khu ĐT` bị loại nên không còn hòa điểm làm mất `Hà Nội`. |
| `MF14_noise_mat_tien_hallucinates_ward` | `public` | `Bán mặt tiền, Đường Phạm Viết Chánh, TP Đà Nẵng` | `Phạm Viết Chánh \|  \| Đà Nẵng` | **PASS** | Cụm rao vặt `Bán mặt tiền` không bị khớp bừa vào từ điển phường. |
| `MF15_noise_nha_anh_hallucinates_street` | `public` | `Nhà anh Nguyễn Văn B, Phường Cẩm Lệ, TP Đà Nẵng` | ` \| Cẩm Lệ \| Đà Nẵng` | **FAIL** | *(Tầng 3)* Cụm tên người `Nguyễn Văn B` khớp `dist=1` với đường thật `Nguyễn Văn Bé`. |
| `MF16_missing_all_delivery_noise` | `public` | `Giao giờ hành chính, gọi trước 0901234567` | ` \|  \| ` | **PASS** | Ghi chú giao hàng thuần túy trả về 3 trường rỗng. |
| `MF17_missing_street_alley_only` | `public` | `Hẻm 50, Phường Bồ Đề, Thành phố Hà Nội` | ` \| Bồ Đề \| Hà Nội` | **PASS** | Chỉ có `Hẻm 50` không có tên đường → không bịa tên đường. |
| `MF18_missing_ward_and_street_city_only` | `public` | `123 Lê Duẩn, Thành phố Lào Cai` | `Lê Duẩn \|  \| Lào Cai` | **PASS** | Marker `Thành phố` giữ đúng `province="Lào Cai"` khi khuyết phường. |

### 4.2. `Cat2_Teacher_Generator_Patterns` (`15/15 PASS` — Mẫu sinh đề của Teacher v2)

| Case ID | Dict | Đầu vào (Input) | Kỳ vọng (`street \| ward \| province`) | Trạng thái (`b5d593a`) | Ý nghĩa chi tiết (Meaning Detail) |
|---|---|---|---|---|---|
| `TV01_dropped_d_dac_lap_3` | `public` | `210 ắc Lập 3, Phường Thủy Xuân, Thành phố Huế` | `Đắc Lập 3 \| Thủy Xuân \| Huế` | **PASS** | Bẫy `.lstrip('Đường ')` làm rơi `'Đ'` ở đường có số (`ắc Lập 3` → `Đắc Lập 3`). |
| `TV02_dropped_d_dong_thanh_1` | `public` | `15 ông Thạnh 1, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Đông Thạnh 1 \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Mất `'Đ'` đầu đường có chữ số (`ông Thạnh 1` → `Đông Thạnh 1`). |
| `TV03_dropped_d_dong_tra_1` | `public` | `15 ông Trà 1, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Đông Trà 1 \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Mất `'Đ'` đầu đường có chữ số (`ông Trà 1` → `Đông Trà 1`). |
| `TV04_dropped_d_dam_sen_22` | `public` | `15 ầm Sen 22, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Đầm Sen 22 \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Mất `'Đ'` đầu đường có chữ số (`ầm Sen 22` → `Đầm Sen 22`). |
| `TV05_dropped_d_dong_bai_3` | `public` | `15 ồng Bài 3, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Đồng Bài 3 \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Mất `'Đ'` đầu đường có chữ số (`ồng Bài 3` → `Đồng Bài 3`). |
| `TV06_dropped_d_dong_tri_2` | `public` | `15 ồng Trí 2, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Đồng Trí 2 \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Mất `'Đ'` đầu đường có chữ số (`ồng Trí 2` → `Đồng Trí 2`). |
| `TV07_dropped_d_dc_10` | `public` | `15 C 10, Phường Mường Lay, Tỉnh Điện Biên` | `ĐC 10 \| Mường Lay \| Điện Biên` | **PASS** | Mất `'Đ'` ở mã đường ngắn 2 chữ + số (`C 10` → `ĐC 10`). |
| `TV08_dropped_d_dcd_05` | `public` | `15 CD 05, Phường Mường Lay, Tỉnh Điện Biên` | `ĐCD 05 \| Mường Lay \| Điện Biên` | **PASS** | Mất `'Đ'` ở mã đường 3 chữ + số 0 đầu (`CD 05` → `ĐCD 05`). |
| `TV09_dropped_d_dx_049` | `public` | `15 X - 049, Phường Mường Lay, Tỉnh Điện Biên` | `ĐX - 049 \| Mường Lay \| Điện Biên` | **PASS** | Mất `'Đ'` ở mã đường có gạch nối `X - 049` → `ĐX - 049`. |
| `TV10_dropped_d_dinh_cong_trang` | `public` | `12 inh Công Tráng, Phường Bồ Đề, Thành phố Hà Nội` | `Đinh Công Tráng \| Bồ Đề \| Hà Nội` | **PASS** | Mất `'Đ'` gặp cặp gần dấu (`Đinh Công Tráng` vs `Đinh Cõng Tráng`). |
| `TV11_dropped_d_dinh_cong_trang_tilde` | `public` | `12 inh Cõng Tráng, Phường Bồ Đề, Thành phố Hà Nội` | `Đinh Cõng Tráng \| Bồ Đề \| Hà Nội` | **PASS** | Cặp đối xứng giữ đúng dấu ngã `Cõng`. |
| `TV12_spaced_house_suffix_74_59_B_compact` | `public` | `74/59 B ÂuCơ, Phường Hồng Hà, Thành phố Hà Nội` | `Âu Cơ \| Hồng Hà \| Hà Nội` | **PASS** | Số nhà hậu tố tách rời `74/59 B` + tên đường viết dính `ÂuCơ`. |
| `TV13_spaced_house_suffix_74_59_B_typo` | `public` | `74/59 B Lê Laj, Phường Hồng Hà, Thành phố Hà Nội` | `Lê Lai \| Hồng Hà \| Hà Nội` | **PASS** | Số nhà `74/59 B` + typo 1 chữ cuối `Lê Laj`. |
| `TV14_attached_house_num_123Le` | `public` | `123Lê Duẩn, Phường Bồ Đề, Thành phố Hà Nội` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Số nhà dính liền tên đường `123Lê` (`split_house_prefix`). |
| `TV15_attached_house_slash_56_33Pham` | `public` | `56/33Phạm Viết Chánh, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Phạm Viết Chánh \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Số nhà xuyệt dính liền `56/33Phạm` (`ATTACHED_NUMBER`). |

### 4.3. `Cat3_SubAddress_Prefixes` (`9/9 PASS` — Tiền tố phụ ngõ/ngách/kiệt/hẻm/tầng/lô/ấp/KP + typo)

| Case ID | Dict | Đầu vào (Input) | Kỳ vọng (`street \| ward \| province`) | Trạng thái (`b5d593a`) | Ý nghĩa chi tiết (Meaning Detail) |
|---|---|---|---|---|---|
| `SA01_ngach_34_9_typo` | `public` | `Ngách 34/9 Nguyễn Khắc Việtn, Phường Việt Hưng, Thành phố Hà Nội` | `Nguyễn Khắc Viện \| Việt Hưng \| Hà Nội` | **PASS** | Tiền tố `Ngách 34/9` + typo tên đường. |
| `SA02_kiet_74_typo` | `public` | `Kiệt 74 Võ Văn Kiệtt, Phường An Hải, Thành phố Đà Nẵng` | `Võ Văn Kiệt \| An Hải \| Đà Nẵng` | **PASS** | Tiền tố miền Trung `Kiệt 74` + typo. |
| `SA03_hem_122_typo` | `public` | `Hẻm 122 Nguyễn Thái Họcc, Phường Quy Nhơn, Tỉnh Gia Lai` | `Nguyễn Thái Học \| Quy Nhơn \| Gia Lai` | **PASS** | Tiền tố miền Nam `Hẻm 122` + typo. |
| `SA04_ngo_76_typo` | `public` | `Ngõ 76 Yên Phuj, Phường Tây Hồ, Thành phố Hà Nội` | `Yên Phụ \| Tây Hồ \| Hà Nội` | **PASS** | Tiền tố miền Bắc `Ngõ 76` + typo/Telex `Phuj`. |
| `SA05_so_nha_56_typo` | `public` | `Số nhà 56 Lê Duẩnn, Phường Bồ Đề, Thành phố Hà Nội` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Cụm 2 từ `Số nhà 56` + typo. |
| `SA06_tang_2_typo` | `public` | `Tầng 2 số 56 Phạm Viết Chnáh, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Phạm Viết Chánh \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Tiền tố lồng nhau `Tầng 2 số 56` + typo đảo chữ. |
| `SA07_lo_a5_typo` | `public` | `Lô A5 Phạm Viết Chnáh, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Phạm Viết Chánh \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Tiền tố `Lô A5` (chữ + số) + typo. |
| `SA08_ap_3_typo` | `ap_kp` | `Ấp 3 Hòa Phuu, Cần Thơ` | ` \| Xã Hòa Phú \| Cần Thơ` | **PASS** | Đã bổ sung `"ap"` vào `name_start` (`approximate.py:578`) → khôi phục đúng `Xã Hòa Phú`. |
| `SA09_kp_2_typo` | `ap_kp` | `KP 2 Bến Thànhh, Thành phố Hồ Chí Minh` | ` \| Phường Bến Thành \| Thành phố Hồ Chí Minh` | **PASS** | Đã bổ sung `"kp"` vào `name_start` → khôi phục đúng `Phường Bến Thành`. |

### 4.4. `Cat4_Markers_And_Embedded` (`13/13 PASS` — Marker viết dính, đa dấu chấm & marker nhúng trong tên)

| Case ID | Dict | Đầu vào (Input) | Kỳ vọng (`street \| ward \| province`) | Trạng thái (`b5d593a`) | Ý nghĩa chi tiết (Meaning Detail) |
|---|---|---|---|---|---|
| `MK01_multiword_joined_thanh_pho` | `public` | `Đường Phạm Viết Chánh, Phường Cẩm Lệ, ThànhphốĐà Nẵng` | `Phạm Viết Chánh \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Marker 2 từ viết dính nội bộ `ThànhphốĐà Nẵng`. |
| `MK02_multiword_joined_can_tho` | `public` | `Hẻm 50 Quang Trung, Phường Ninh Kiều, ThànhphốCần Thơ` | `Quang Trung \| Ninh Kiều \| Cần Thơ` | **PASS** | `ThànhphốCần Thơ` viết dính sau đường `Quang Trung`. |
| `MK03_multiword_joined_thi_tran` | `hue_alt` | `12 Lê Lợi, ThịtrấnCửa Tùng, Khánh Hòa` | `Lê Lợi \|  \| Khánh Hòa` | **PASS** | `ThịtrấnCửa Tùng` viết dính (từ điển `hue_alt` không có `Cửa Tùng`). |
| `MK04_multidot_tp_lao_cai` | `public` | `Phố Lê Khôi, T.P. Lào Cai` | `Lê Khôi \|  \| Lào Cai` | **PASS** | Chuẩn hóa `T.P.` → `TP. `, tránh nhầm `p` thành marker phường. |
| `MK05_multidot_tp_hn` | `public` | `12 Lê Duẩn, Phường Bồ Đề, T.P. HN` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | `T.P.` kết hợp viết tắt tỉnh `HN`. |
| `MK06_alt_marker_ph_phg` | `public` | `12 Lê Duẩn, Phg Cẩm Lệe, Thành phố Đà Nẵng` | `Lê Duẩn \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Marker viết tắt `Phg` + typo trên tên phường. |
| `MK07_dac_khu_tier_2025` | `dac_khu` | `12 Lê Lợi, ĐK. Côn Đảo, TP. HCM` | `Lê Lợi \| Đặc khu Côn Đảo \| Thành phố Hồ Chí Minh` | **PASS** | Hỗ trợ đơn vị hành chính mới 2025 `Đặc khu` / `ĐK.` trong `WARD_PREFIX_PATTERNS` & `retrieve.py`. |
| `MK08_tinh_hue_vs_tp_hue` | `hue_alt` | `10 Lê Lợi, Phường Thuận Hóa, Tỉnh Huế` | `Lê Lợi \| Phường Thuận Hóa \| Thành phố Huế` | **PASS** | Chấp nhận `Tỉnh` trước `Thành phố Huế` trong `accepts_marker`. |
| `MK09_joined_guard_phuong_an` | `public` | `12 Lê Duẩn, PHương An, Thành phố Huế` | `Lê Duẩn \| Hương An \| Huế` | **PASS** | Marker 1 chữ `P` viết dính `Hương An` thành `PHương An`. |
| `MK10_embedded_marker_pho_hien` | `public` | `12 Lê Duẩn, Phường Phố Hiếns, Tỉnh Hưng Yên` | `Lê Duẩn \| Phố Hiến \| Hưng Yên` | **PASS** | Tên phường bắt đầu bằng `Phố` (`Phố Hiến`) + typo. |
| `MK11_embedded_abbreviated_duong` | `public` | `Ngõ Số 177 Đ. Quang Trung, Phường Quang Trung, Tỉnh Thanh Hóa` | `Ngõ Số 177 Đường Quang Trung \| Quang Trung \| Thanh Hóa` | **PASS** | Tên đường có chữ `Đ.` viết tắt nằm giữa (`Ngõ Số 177 Đ. Quang Trung`). |
| `MK12_embedded_xa_dan_typo` | `xadan` | `123 Xã Đànn, Phường Bến Thành, Hà Nội` | `Xã Đàn \| Phường Bến Thành \| Hà Nội` | **PASS** | `extract_spans` giữ thêm outer literal span cho `"xa"` sau số nhà `123` → khôi phục đúng `Xã Đàn`. |
| `MK13_joined_marker_abbrev_first_word` | `public` | `76 Pham V Chanh, PC L, TPD N` | `Phạm Viết Chánh \|  \| Đà Nẵng` | **PASS** | `TP DN` là Đà Nẵng vì Đồng Nai không phải thành phố; `PC L` có ba phường nên giữ `None`. |

### 4.5. `Cat5_Delimiters_And_Unicode` (`11/12 PASS` — Dấu phân cách `/ - | .`, thiếu dấu phẩy & Unicode)

| Case ID | Dict | Đầu vào (Input) | Kỳ vọng (`street \| ward \| province`) | Trạng thái (`b5d593a`) | Ý nghĩa chi tiết (Meaning Detail) |
|---|---|---|---|---|---|
| `DL01_unspaced_slash_sep` | `public` | `12 Lê Duẩn/Bồ Đề/Hà Nội` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Dấu `/` viết sát không khoảng trắng ngăn cách 3 trường (`FIELD_SLASH`). |
| `DL02_hyphen_sep_typo` | `public` | `12 Pham Viet Chnah - Cam Le - Da Nang` | `Phạm Viết Chánh \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Dấu ` - ` thay dấu phẩy kết hợp không dấu + typo (`FIELD_DASH`). |
| `DL03_pipe_sep_typo` | `public` | `12 Pham Viet Chnah \| Cam Le \| Da Nang` | `Phạm Viết Chánh \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Dấu `\|` thay dấu phẩy kết hợp không dấu + typo. |
| `DL04_dot_sep_typo` | `public` | `12 Pham Viet Chnah. Cam Le. Da Nang` | `Phạm Viết Chánh \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Dấu `.` ngăn cách các trường kết hợp typo. |
| `DL05_cross_hyphen_false_exact` | `vinh_nguyen` | `Phuong Vinh Nguyen - Hue` | ` \| Phường Vĩnh Nguyên \| Huế` | **PASS** | Cắt tại ` - ` ngăn bẫy khớp ảo `Nguyen - Hue → Nguyễn Huệ`. |
| `DL06_nocomma_markerless_typo` | `public` | `12 le duan bo de ha noj` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Địa chỉ không dấu phẩy, không marker, không dấu tiếng Việt, kèm typo cuối. |
| `DL07_trailing_exact_not_trimmed` | `public` | `12 Lê Duẩn, P. Bồ Đềe Hà Nội` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Phường bị typo dính liền với tỉnh ở phía sau không có dấu phẩy. |
| `DL08_zwsp_inside_word` | `public` | `12 Lê\u200b Duẩn, Phường Bồ Đề, Thành phố Hà Nội` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Ký tự zero-width space (`U+200B`) chèn giữa từ do copy-paste web. |
| `DL09_zwsp_after_marker` | `public` | `12 Lê Duẩn, P.\u200b Bồ Đề, Thành phố Hà Nội` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Ký tự `U+200B` đứng ngay sau `P.`. |
| `DL10_latin_eth_confusable` | `public` | `12 Ðiện Biên Phủ, Phường Thanh Khê, Ðà Nẵng` | `Điện Biên Phủ \| Thanh Khê \| Đà Nẵng` | **PASS** | Ký tự Latin Eth `Ð` (`U+00D0`, giống hệt `Đ` `U+0110`). |
| `DL11_cyrillic_homoglyph` | `public` | `12 Lê Duẩn, Phường Bồ Đề, ТP. НN` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **FAIL** | *(Tầng 3)* Ký tự Cyrillic `Т`, `Н` giống hệt ASCII `T`, `H` (phi thực tế ở đề tiếng Việt). |
| `DL12_nfd_equal_ccc_order` | `public` | `12 Nguyẽ̂n Trãi, Phường Bồ Đề, Thành phố Hà Nội` | `Nguyễn Trãi \| Bồ Đề \| Hà Nội` | **PASS** | Chuỗi NFD có thứ tự dấu kết hợp ngang CCC (`e + ngã + mũ`). |

### 4.6. `Cat6_Numeric_And_Ethnic` (`9/9 PASS` — Đường số, mã bưu chính, viết tắt chữ-số & tiếng dân tộc)

| Case ID | Dict | Đầu vào (Input) | Kỳ vọng (`street \| ward \| province`) | Trạng thái (`b5d593a`) | Ý nghĩa chi tiết (Meaning Detail) |
|---|---|---|---|---|---|
| `NM01_slash_vs_thang_3_2` | `public` | `120 Đường 3/2, Phường Hải Châu, Thành phố Đà Nẵng` | `3 Tháng 2 \| Hải Châu \| Đà Nẵng` | **PASS** | Viết tắt ngày tháng `3/2` ánh xạ sang nhãn chuẩn `3 Tháng 2`. |
| `NM02_hyphen_vs_slash_3_2` | `ethnic` | `120 Đường 3-2, Xã Ea H'leo, Đắk Lắk` | `3/2 \| Xã Ea H'leo \| Đắk Lắk` | **PASS** | Đã hỗ trợ đường số gạch nối `3-2` ánh xạ sang `3/2` trong `retrieve.py`. |
| `NM03_leading_zero_dcd_5` | `public` | `Số 461 ĐCD 5, Phường Mường Lay, Tỉnh Điện Biên` | `ĐCD 05 \| Mường Lay \| Điện Biên` | **PASS** | Bỏ số 0 dẫn đầu ở mã đường (`ĐCD 5` → `ĐCD 05`). |
| `NM04_numeric_street_typo` | `public` | `123 Đường 3 Thangg 2, Phường Hải Châu, Thành phố Đà Nẵng` | `3 Tháng 2 \| Hải Châu \| Đà Nẵng` | **PASS** | Typo chữ cái bên trong tên đường chứa số (`3 Thangg 2`). |
| `NM05_numeric_street_postal_code` | `public` | `123 Đường 3 Tháng 2 700000, Phường Hải Châu, Thành phố Đà Nẵng` | `3 Tháng 2 \| Hải Châu \| Đà Nẵng` | **PASS** | Mã bưu chính 6 số `700000` đứng ngay sau đường số `3 Tháng 2`. |
| `NM06_alnum_abbrev_ql13` | `public` | `123 QL13, Phường Bình Dương, Thành phố Hồ Chí Minh` | `Quốc Lộ 13 \| Bình Dương \| Hồ Chí Minh` | **PASS** | Viết tắt chữ + số viết liền `QL13` → `Quốc Lộ 13`. |
| `NM07_alnum_abbrev_cmt8` | `public` | `123 CMT8, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Cách Mạng Tháng 8 \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Viết tắt chữ + số viết liền `CMT8` → `Cách Mạng Tháng 8`. |
| `NM08_ethnic_dran_no_apos` | `ethnic` | `12 Lê Lợi, TT. DRan, Lâm Đồng` | `Lê Lợi \| Thị trấn D'Ran \| Lâm Đồng` | **PASS** | Mất dấu nháy đơn trong tên dân tộc ngắn `D'Ran` (`DRan`). |
| `NM09_ethnic_ea_hleo_apos_vs_no_apos` | `ethnic_no_apos` | `12 Lê Lợi, Xã Ea H'leo, Đắk Lắk` | `Lê Lợi \| Xã Ea Hleo \| Đắk Lắk` | **PASS** | Input có dấu nháy đơn `Ea H'leo` khớp từ điển viết liền `Ea Hleo`. |

### 4.7. `Cat7_Typing_And_Loanwords` (`15/15 PASS` — Bộ gõ Telex/VNI, từ mượn tiếng Anh & dấu cũ/mới)

| Case ID | Dict | Đầu vào (Input) | Kỳ vọng (`street \| ward \| province`) | Trạng thái (`b5d593a`) | Ý nghĩa chi tiết (Meaning Detail) |
|---|---|---|---|---|---|
| `TY01_loanword_unis_roads` | `public` | `12 UNIS Roads, Phường Tây Hồ, Thành phố Hà Nội` | `UNIS Road \| Tây Hồ \| Hà Nội` | **PASS** | Từ tiếng Anh `Roads` được `NON_VIETNAMESE_ENDING` bảo vệ khỏi `contradicts_tone`. |
| `TY02_loanword_exports` | `public` | `12 Exports, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Export \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Từ tiếng Anh `Exports` tránh hiểu nhầm `'s'` là dấu sắc Telex. |
| `TY03_loanword_yersins` | `loanword_yersin` | `123 Yersins, Phường Bến Thành, Hà Nội` | `Yersin \| Phường Bến Thành \| Hà Nội` | **PASS** | Đúng từ bản `feat/Nhat`. |
| `TY04_short_telex_tp_hues` | `public` | `12 Lê Duẩn, Phường Phú Xuân, TP. Hues` | `Lê Duẩn \| Phú Xuân \| Huế` | **PASS** | Tên tỉnh ngắn 3 chữ `Huế` gõ Telex `Hues` có marker `TP.`. |
| `TY05_short_vni_tp_hue61` | `public` | `12 Lê Duẩn, Phường Phú Xuân, TP. Hue61` | `Lê Duẩn \| Phú Xuân \| Huế` | **PASS** | Tên tỉnh ngắn 3 chữ `Huế` gõ VNI `Hue61` có marker `TP.`. |
| `TY06_short_len2_ys` | `short_len2` | `123 Ys Yeen, Phường Ỷ La, Hà Nội` | `Ý Yên \| Phường Ỷ La \| Hà Nội` | **PASS** | Đúng từ bản `feat/Nhat`. |
| `TY07_literal_oo_plus_telex_muong_toong` | `public` | `12 Lê Duẩn, Phường muwowngf toong, Tỉnh Điện Biên` | `Lê Duẩn \| Mường Toong \| Điện Biên` | **PASS** | Giữ nguyên `'oo'` thật trong `Toong` khi đi kèm từ Telex `muwowngf`. |
| `TY08_telex_ooo_escape_boong` | `telex_ooo` | `10 Lê Lợi, Xã Boooongf, Lạng Sơn` | `Lê Lợi \| Xã Boòng \| Lạng Sơn` | **PASS** | Đúng từ bản `feat/Nhat`. |
| `TY09_telex_free_w_truong_son` | `public` | `12 Đường Truongwf Sơn, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Trường Sơn \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Gõ tự do chữ `'w'` đặt cuối từ (`Truongwf`). |
| `TY10_telex_standalone_w_tu` | `public` | `10 Lý Twj Trọng, Phường Bồ Đề, Thành phố Hà Nội` | `Lý Tự Trọng \| Bồ Đề \| Hà Nội` | **PASS** | Chữ `'w'` đứng một mình thay `'ư'` (`Twj` → `Tự`). |
| `TY11_vni_mid_syllable_digits` | `public` | `123 Nguye4n Trãi, Phường Bồ Đề, Thành phố Hà Nội` | `Nguyễn Trãi \| Bồ Đề \| Hà Nội` | **PASS** | Gõ VNI đặt số dấu thanh giữa âm tiết (`Nguye4n`) qua `VNI_INNER_TONE`. |
| `TY12_combined_compact_plus_telex` | `public` | `12 Lê Duẩn, PhuongfCamLe, Thành phố Đà Nẵng` | `Lê Duẩn \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Kết hợp vừa viết dính vừa gõ Telex marker (`PhuongfCamLe`). |
| `TY13_telex_marker_dduowngf` | `public` | `10 Dduowngf Lê Duẩn, Phường Bồ Đề, Thành phố Hà Nội` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Marker đường gõ Telex `Dduowngf`. |
| `TY14_old_vs_new_tone_tie` | `tone_tie` | `10 Lê Lợi, Phường An Hoà, Khánh Hòa` | `Lê Lợi \| Phường An Hòa \| Khánh Hòa` | **PASS** | `normalize_nfc` chuẩn hóa dấu thanh kiểu cũ sang kiểu mới trên âm tiết mở (`Hoà` → `Hòa`) mà không làm hỏng âm tiết đóng (`Hoàn`, `Hoàng`, `Toản`). |
| `TY15_contradicts_tone_false_neg_mid` | `public` | `12 Lê Duẩn, Phường Thuyr Xuân, Thành phố Huế` | `Lê Duẩn \| Thủy Xuân \| Huế` | **PASS** | Gõ Telex thanh điệu `Thuyr` kết hợp với `contradicts_tone`. |

### 4.8. `Cat8_Selection_And_Legacy` (`5/8 PASS` — Bẫy chọn lọc `select.py`, ghi chú giao hàng & địa danh 3 cấp cũ)

| Case ID | Dict | Đầu vào (Input) | Kỳ vọng (`street \| ward \| province`) | Trạng thái (`b5d593a`) | Ý nghĩa chi tiết (Meaning Detail) |
|---|---|---|---|---|---|
| `SL01_delivery_note_marked_street` | `public` | `12 Lê Duẩn, Phường Bồ Đề, Thành phố Hà Nội (gần đường Quang Trung)` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Ghi chú `(gần đường Quang Trung)` bị `DELIVERY_NOTE` loại bỏ. |
| `SL02_delivery_note_province_vs_initials` | `public` | `12 Lê Duẩn, Phường Bồ Đề, TP. HCM (gửi từ Hà Nội)` | `Lê Duẩn \| Bồ Đề \| Hồ Chí Minh` | **PASS** | Ghi chú `(gửi từ Hà Nội)` bị cắt sạch, giữ đúng `TP. HCM`. |
| `SL03_legacy_district_hijacks_ward` | `public` | `12 Đường Lý Thường Kiệt, Phường Hàng Đào, Quận Hoàn Kiếm, Hà Nội` | `Lý Thường Kiệt \|  \| Hà Nội` | **PASS** | `Quận Hoàn Kiếm` bị chặn bởi `conflicts_with_marker`, không cướp `ward`. |
| `SL04_legacy_tp_nha_trang_hijacks` | `legacy_3tier` | `10 Trần Phú, TP. Nha Trang, Khánh Hòa` | `Trần Phú \|  \| Khánh Hòa` | **FAIL** | Bản này trả `Trần Phú \| Nha Trang \| Khánh Hòa`; đánh đổi đã biết (mục 8). |
| `SL05_folded_longer_kills_exact_shorter` | `tone_tie` | `123 Trần Hưng Đạo, Phường An Bình Đống, Hà Nội` | `Trần Hưng Đạo \| Phường An Bình \| Hà Nội` | **FAIL** | Bản này trả `Trần Hưng Đạo \| Phường An Bình Đồng \| Hà Nội`; đánh đổi đã biết (mục 8). |
| `SL06_conjunction_ampersand_asymmetry` | `lang_conj` | `Góc đường Láng & Trần Hưng Đạo, Hà Nội` | ` \|  \| Hà Nội` | **PASS** | Liên từ `&` lan truyền marker `đường` đồng đều để tự hòa điểm & abstain `street`. |
| `SL07_conjunction_has_prefix_asymmetry` | `lang_conj` | `Góc đường Láng và Trần Hưng Đạo, Hà Nội` | ` \|  \| Hà Nội` | **FAIL** | Bản này trả `Trần Hưng Đạo \| None \| Hà Nội`; đánh đổi đã biết (mục 8). |
| `SL08_topk8_overflow_ties_prunes_field` | `public` | `12 Lê Duẩn, Phường Bồ Đề, Hà Nội, Hà Nội, ... (9 lần)` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Khi cùng 1 nhãn lặp `9` lần (`> top_k=8`), `select.py` gộp lặp đồng nhất thay vì prune mất `province`. |

### 4.9. `Cat9_FastPath_And_Budgets` (`4/4 PASS` — Bẫy Fast-Path & Cạn ngân sách Stage D)

| Case ID | Dict | Đầu vào (Input) | Kỳ vọng (`street \| ward \| province`) | Trạng thái (`b5d593a`) | Ý nghĩa chi tiết (Meaning Detail) |
|---|---|---|---|---|---|
| `FP01_fastpath_so_blocks_extension` | `fastpath_so` | `123 Lê Lợi, Phường An Sơ, Hà Nội` | `Lê Lợi \| Phường An Sơn \| Hà Nội` | **PASS** | Miễn phủ `token.folded == "so"` trong `_is_full_exact_fast_path` để mở rộng sang `Phường An Sơn`. |
| `FP02_fastpath_crossfield_losers` | `fastpath_cross` | `123 An Ha, Phường Bến Thành, Hà Nội` | `An Hòa \| Phường Bến Thành \| Hà Nội` | **PASS** | `_is_full_exact_fast_path` chỉ xét các ứng viên thắng chọn lọc nên không bị 2 mảnh thua cuộc `Phường An` + `Phường Hà` chặn recovery `An Hòa`. |
| `BG01_budget_128_spans_kills_fuzzy` | `public` | `a,a,...(128 lần)...,123 Lê Duẩnn, Phường Bồ Đề, Thành phố Hà Nội` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | 128 span rác `'a'` không làm cạn `max_fuzzy_spans=128` trước khi tới địa chỉ thật ở cuối. |
| `BG02_short_name_telex_self_dos` | `public` | `123 Kim Max, Phường Bồ Đề, Thành phố Hà Nội` | `Kim Mã \| Bồ Đề \| Hà Nội` | **PASS** | Tên ngắn 6 ký tự gõ Telex (`Kim Max` → `Kim Mã`) không chạm trần `candidates_per_span`. |

---

## 5. Chi Tiết Gate 3B: 11 Kịch Bản Perturbation & 35+10 Kịch Bản `probe_teacher_v2.py`

### 5.1. 11 Kịch Bản Perturbation trên `public.json` (200 địa chỉ × 3 trường = 600 trường/kịch bản)

| Kịch bản (`scenario`) | Cách sinh dữ liệu biến đổi từ `public.json` | Kết quả (`b5d593a`) | Ý nghĩa kiểm thử & Ghi chú đo đạc |
|---|---|---|---|
| `clean_public` | Giữ nguyên 200 địa chỉ chuẩn trong `public.json`. | **600/600** (10.00) | Đường cơ sở chuẩn (baseline). |
| `missing_street_removed` | Chỉ giữ `Phường <ward>, Tỉnh <province>`. | **600/600** (10.00) | Khi khuyết hoàn toàn đường thì `street` phải là `None`. |
| `missing_ward_removed` | Xóa thành phần chứa `ward` khỏi chuỗi gốc. | **596/600** (9.93) | `Hẻm 50 Quang Trung` & `Kiệt 19 Điện Biên Phủ` đã PASS; đã sửa `drop_component` chỉ xóa đúng thành phần phường (không xóa nhầm tỉnh `Lào Cai`). |
| `missing_ward_unlisted_replaced` | Thay phường thật bằng 5 phường ngoài từ điển (`Tân Định`, `Bến Thành`, `Đa Kao`, `Hàng Đào`, `Tràng Tiền`). | **596/600** (9.93) | **Ảo giác giảm từ `80 → 0`** nhờ bộ lọc dấu NFC Stage D. |
| `missing_province_removed` | Chỉ giữ `Đường <street>, Phường <ward>`. | **600/600** (10.00) | Khi khuyết tỉnh không được bịa nhãn tỉnh. |
| `alley_12A_plus_street_typo` | Đổi thành `Ngõ 12A <street_typo>, Phường <ward>, Tỉnh <province>`. | **567/600** (9.45) | Kiểm tra `name_start` bỏ `Ngõ 12A` + khôi phục typo (`32` ca sót là đường siêu ngắn/số như `B5z`, `Số z`, `Hải Âu z`). |
| `hyphen_delim_and_slash_sep` | Thay `, ` xen kẽ bằng ` - ` hoặc `/`. | **600/600** (10.00) | Kiểm tra `address_view` xử lý dấu phân cách `-` và `/`. |
| `parenthetical_delivery_note` | Nối thêm `(gần đường Quang Trung)` vào cuối câu. | **600/600** (10.00) | Kiểm tra `DELIVERY_NOTE` cắt sạch nhiễu giao hàng. |
| `legacy_3tier_district_inserted` | Chèn Quận/Huyện cũ (`Quận Hoàn Kiếm`, `Huyện An Phú`...) vào giữa phường và tỉnh. | **600/600** (10.00) | Kiểm tra `conflicts_with_marker` chặn địa danh cấp huyện cũ. |
| `telex_terminal_all` | Chuyển toàn bộ từ sang Telex đặt dấu cuối âm tiết. | **588/600** (9.80) | Đã sửa `telex_word` giữ dấu câu cuối sau dấu thanh (`Linhx,`), tăng từ `564 → 588/600`. |
| `telex_midword_all` | Chuyển toàn bộ từ sang Telex đặt dấu trước phụ âm cuối. | **521/600** (8.68) | Cải thiện mạnh từ `123 → 521/600` nhờ `TELEX_INNER_TONE` trong `decode_token`. |

### 5.2. 35 Kịch Bản Chuẩn & 10 Kịch Bản `--boundaries` trong [`probe_teacher_v2.py`](../tools/probe_teacher_v2.py)
Công cụ `probe_teacher_v2.py` sinh biến thể trực tiếp từ `public.json` + `public_list_*`, lưu `input_sha256` để so hồi quy qua `--baseline`:
- **30/35 kịch bản chuẩn (`build_groups`) đạt 100%** trên `b5d593a`: `public`, `dash`, `slash`, `bare`, `bare_no_comma`, `compact_names`, `telex_names` (**600/600**, tăng từ `599`), `telex_original` (**600/600**, tăng từ `573`), `no_comma` (**600/600**, tăng từ `591`), `joined_city`, `dotted_city`, `initial_control`, `lost_initial`, `house_control`, `attached_house`, `house_slash_fields`, `bare_street_typo`, `bare_ward_typo`, `bare_province_typo`, `typos_no_comma`, `number_clean`, `number_typo`, `alley_clean`, `alley_typo`, `suffix_clean`, `suffix_typo`, `ward_typo`, `province_typo`, `original_alley_typo`, và **`mixed_fields` (600/600)**. 5 kịch bản còn < 100% (0 hồi quy): `without_ward` (**596/600**, tăng từ `593`), `folded` (`594/600`), `typos_folded_no_comma` (`594/600`), `three_typos` (`593/600`), `typos_folded` (`587/600`).
- **10/10 kịch bản mở rộng (`--boundaries` / `boundary_groups`) đạt 100%**: `slash_first`, `slash_second`, `compact_no_comma`, `comma_before_ward`, `comma_after_ward`, `attached_alley`, `attached_after_so`, `house_4A`, và `joined_street` (`1227/1227`).

---

## 6. Chi Tiết Gate 4: 6 Runtime Workloads, Profiling Top-15 & Cách Đọc Biểu Đồ

| Workload | Số mẫu (`n`) | Từ điển | Mean (`b7cddfc`, `.ipynb`) | Max (`b7cddfc`, `.ipynb`) | Ngưỡng (`Avg<=10 / Max<=100`) |
|---|---:|---|---:|---:|:---:|
| `public` | 600 | `public` | **`0.306 ms`** | **`1.544 ms`** | **PASS / PASS** |
| `qa_corner_cases` | 103 | 20 dict trong QA | **`0.414 ms`** | **`1.696 ms`** | **PASS / PASS** |
| `public_perturbed` | 2,200 | `public` | **`0.413 ms`** | **`1.468 ms`** | **PASS / PASS** |
| `noisy_long` (tới 41k chars) | 16 | `noisy` | **`1.718 ms`** | **`6.496 ms`** | **PASS / PASS** |
| `scale_23.8k_exact` | 200 | `scale_23.8k` | **`0.631 ms`** | **`2.578 ms`** | **PASS / PASS** *(giảm từ 10.30/68.70 ms)* |
| `scale_23.8k_recovery` | 60 | `scale_23.8k` | **`2.992 ms`** | **`5.443 ms`** | **PASS / PASS** *(giảm từ 47.07/134.99 ms)* |

- **Cách gắn nhãn Top-15 Bottleneck (`profile_slowest_cases`)**: Chạy lại `identify_with_trace()` cho 15 ca chậm nhất và phân loại theo `len >= 2000`, `postings >= 500 or verifications >= 100`, `retrieved >= 12`, hoặc overhead tổng hợp.
- **Cách đọc 2 biểu đồ**: `runtime_histogram.png` vẽ phân bố log-scale kèm vạch đứt `10 ms` (Avg Limit) và `100 ms` (Max Limit) — tất cả 6/6 khung hình ở `b5d593a` đều có tiêu đề xanh (`PASS`); `slowest_cases.png` xếp hạng 15 ca chậm nhất (toàn bộ đều dưới `6.74 ms`).

---

## 7. Bản Đồ 18 File Unit Test Native Của Repo (`230 tests`)

| File test | Số test | Phạm vi & Mục tiêu kiểm thử |
|---|---:|---|
| [`test_foundation.py`](../tests/test_foundation.py) | 33 | Hợp đồng `Catalog`, chuẩn hóa Unicode/accent folding, token offset, CLI & `Matcher`. |
| [`test_selection.py`](../tests/test_selection.py) | 22 | Stage C prefix-body, marker, chọn lọc đồng thời Stage E, top-K pruning & trace API. |
| [`test_recovery.py`](../tests/test_recovery.py) | 27 | Stage D OSA distance (`verify.py`), cấu hình ngân sách, budget exhaustion & trace parity. |
| [`test_evaluation.py`](../tests/test_evaluation.py) | 36 | Harness đánh giá Stage B, schema dataset, bộ chấm điểm, percentile math & CLI. |
| [`test_construction.py`](../tests/test_construction.py) | 5 | Tối ưu khởi tạo `Catalog`/`ApproximateIndex` không làm mất ngữ nghĩa Unicode & collision. |
| [`test_dense_retrieval.py`](../tests/test_dense_retrieval.py) | 13 | Kiểm chứng pruning của `ApproximateIndex` đối chiếu với independent unbounded OSA oracle. |
| [`test_dataset_review.py`](../tests/test_dataset_review.py) | 16 | Các ca tích hợp & negative controls rút ra từ dataset thực tế. |
| [`test_diagnostics.py`](../tests/test_diagnostics.py) | 2 | Phân biệt rạch ròi mất ứng viên ở retrieval với bị từ chối ở selection trong trace. |
| [`test_investigation.py`](../tests/test_investigation.py) | 15 | Hồi quy các lỗi phát hiện trong đợt audit tháng 11/2026 (`INVESTIGATION.md`). |
| [`test_recovery_review.py`](../tests/test_recovery_review.py) | 5 | Rà soát hồi quy phục hồi Stage D trên các mẫu đánh giá nội bộ. |
| [`test_recovery_sweep.py`](../tests/test_recovery_sweep.py) | 6 | Kiểm tra tính hợp lệ của diagnostic sweep các đột biến ký tự. |
| [`test_typing.py`](../tests/test_typing.py) | 8 | Chế độ `compact`, `telex`, `vni`, giới hạn work budget Stage E. |
| [`test_input_recovery.py`](../tests/test_input_recovery.py) | 16 | Hồi quy khôi phục đầu vào (dấu gạch, xuyệt, marker dính, typo) trên bộ từ điển Teacher v2. |
| [`test_teacher_v2.py`](../tests/test_teacher_v2.py) | 7 | Kiểm tra `joined_markers`, bộ dữ liệu Teacher v2 và cấu trúc đóng gói `Group_01`. |
| [`test_probe_teacher_v2.py`](../tests/test_probe_teacher_v2.py) | 5 | Tự kiểm tra trình sinh biến thể `probe_teacher_v2.py` (không phụ thuộc độ chính xác matcher). |
| [`test_prepared.py`](../tests/test_prepared.py) | 11 | Kiểm thử biên dịch từ điển `PreparedMatcher` *(1 error trên Python 3.12 do `marshal allow_code=False`)*. |
| [`test_qa_corner_cases.py`](../tests/test_qa_corner_cases.py) | 12 | Bộ regression 103 corner cases QA + 3 test crash `__init__` nhắm trực tiếp vào `Group_01.Solution` (`95/103 PASS`; ca biết là sai nằm trong `KNOWN_WRONG`). |
| [`test_guess.py`](../tests/test_guess.py) | 2 | Đoán tên gần giống, tên viết tắt (`hcm`, `đường nvc`), tên ngoài danh sách phải là `None`. |

---

## 8. Cập Nhật Nhánh `feat/Nhat`

**Thay đổi**
- `process()` trả `None` cho trường không có, và không bao giờ ném lỗi.
- [`guess.py`](../address_segmentation/guess.py) điền trường còn trống bằng tên gần giống nhất, nhận tên viết tắt, và tra tỉnh viết tắt ở cuối địa chỉ.
- Bỏ `contradicts_tone` (nhầm chữ s/f/r/x/j gõ thừa là dấu Telex), bỏ chốt chặn dấu ở Stage D và ngoại lệ dấu trong `select.py` (làm mất tên dài hơn).

**Kết quả đo** (`public.json`: 600/600; QA: 95/103 ca, 301/309 trường). Bảng dưới là % trường đúng trên địa chỉ tự sinh lỗi, không phải dữ liệu private:

| Số lỗi gõ | `caf19a1` | `feat/Nhat` |
|---|---:|---:|
| 1 | 96.8 | 99.4 |
| 2–3 | 86.5 | 97.4 |
| 4–5 | 69.3 | 91.4 |
| 6–8 | 51.0 | 80.5 |

**Đánh đổi:** tên viết sạch nhưng ngoài danh sách đôi khi bị điền tên gần giống. Phường trả đúng `None` khoảng 83–86% (trước 92–93%), đường khoảng 71–79% (trước 90–97%). Muốn chặt hơn thì tăng `GUESS_FLOOR`.

**Viết tắt trùng nhau** đoán theo tên phổ biến: `ĐN` → Đà Nẵng, `tỉnh ĐN` → Đồng Nai, `QN` → Quảng Ninh, `TN` → Thái Nguyên, `LC` → Lào Cai.

**Chạy notebook ngoài Colab:** cell tải dữ liệu cần `bash` (zsh báo `no matches found`) và `gdown` 5.x (bản 7 đã bỏ `--fuzzy`).
