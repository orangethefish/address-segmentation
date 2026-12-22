# Hướng Dẫn Kiểm Định QA, Môi Trường Test & Giải Nghĩa Chi Tiết Từng Testcase (`c8287af`)

Tài liệu này mô tả toàn bộ **môi trường kiểm thử**, **quy trình QA 4 cổng**, và **ý nghĩa chi tiết (meaning detail) của từng testcase một** trong hệ thống kiểm định: **17** kiểm tra hợp đồng & crash (Gate 1), **103** corner cases QA (Gate 2 & 3), **11** kịch bản perturbation + **35+10** kịch bản probe (Gate 3B), **6** workload đo hiệu năng (Gate 4), và **17** file `unittest` của repo.

---

## 1. Môi Trường Kiểm Thử & Thiết Lập Chuẩn

| Thành phần | Cấu hình thực tế | Vai trò & Lưu ý |
|---|---|---|
| **Hệ điều hành & Python** | Linux, **Python `3.12.3`** | Mô phỏng sát môi trường Google Colab của giảng viên. *(Lưu ý: `tests/test_prepared.py` lỗi 1 test trên 3.12 do dùng `marshal(..., allow_code=False)` chỉ có từ Python 3.13+, không ảnh hưởng bài nộp `Group_01`.)* |
| **Phụ thuộc khi chạy bài nộp** | **100% Python Standard Library** | Xác minh bằng subprocess cô lập `python3 -I -S` chạy tại `/tmp` (`assert importlib.util.find_spec('address_segmentation') is None`). |
| **Phụ thuộc của công cụ QA** | `matplotlib` (`Agg`), `numpy` | Chỉ dùng để vẽ `runtime_histogram.png` và `slowest_cases.png` trong `tools/qa_release_checker.py`. |
| **Cách đo thời gian chạy** | `time.perf_counter_ns()` | Bọc trực tiếp quanh từng lệnh gọi `sol.process(addr)` (đơn vị nanosecond → quy đổi ms), tách riêng thời gian khởi tạo từ điển (`construction_ms`). |
| **Ngưỡng chấm hiệu năng** | **`Avg <= 10.0 ms`**, **`Max <= 100.0 ms`** | Áp dụng cho từng workload; vượt ngưỡng nào sẽ gắn cờ `VIOLATE` trên biểu đồ và báo cáo JSON. |
| **Cơ chế chấm điểm Teacher v2** | `correct_fields / (3 * N) * 10` | Chấm độc lập 3 trường `province`, `ward`, `street`. Theo cập nhật ngày **22/12/2026**, **bỏ ràng buộc phân cấp địa lý** (3 trường trong 1 địa chỉ có thể lấy từ 3 nơi hoàn toàn không liên quan); `Solution(...)` chạy **ngoài** `try...except` Cell 6 nên crash `__init__` = `0/10`. |

### Lệnh chạy 4 lớp kiểm thử chuẩn
```bash
# 1. Bộ QA Release Checker toàn diện (Gate 1 -> 4 + JSON + 2 biểu đồ)
python3 -m tools.qa_release_checker --output-dir reports/qa-release-latest

# 2. Bộ Probe sát bộ sinh đề Teacher v2 (35 kịch bản chuẩn + 10 kịch bản --boundaries)
python3 -m tools.probe_teacher_v2
python3 -m tools.probe_teacher_v2 --boundaries

# 3. Toàn bộ bộ unit test native của repo (228 tests)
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

| Check ID | Mức độ | Trạng thái (`c8287af`) | Vị trí đích | Ý nghĩa kiểm thử chi tiết |
|---|---|---|---|---|
| `INIT01_internal_blank_line` | P0 | **CRASH** | `catalog.py:133-148` | Chèn dòng trống `""` vào giữa `list_street`. Bẫy `Solution.__init__` vốn chạy ngoài `try...except` Cell 6 → raise `ValueError` đánh sập `0/10` điểm toàn bài. |
| `INIT02_raw_public_list_street_unstripped` | P0 | **CRASH** | `catalog.py:133-148` | Đọc `public_list_street.txt` bằng `.splitlines()` không `.strip()`. Dòng 0 của file thực tế đang trống → crash ngay khi khởi tạo `Solution`. |
| `INIT03_punctuation_only_entry` | P0 | **CRASH** | `catalog.py:133-148` | Chèn dòng chỉ chứa dấu câu `"---"` vào danh sách từ điển → kiểm tra khả năng chịu lỗi khi file danh mục có dòng phân cách rác. |
| `INIT04_non_string_entry` | P0 | **CRASH** | `catalog.py:133-148` | Chèn `None` vào trong danh sách từ điển → bẫy `TypeError` khi nạp danh mục chưa lọc kiểu. |
| `INIT05_nfc_nfd_duplicate_self_tie` | P1 | **BUG** | `catalog.py:172` | Nạp cùng 1 tên đường ở cả 2 dạng Unicode NFC và NFD → kiểm tra `Catalog` có bị tự hòa điểm với chính mình thành `""` hay không. |
| `INIT06_whitespace_padded_label` | P2 | **SUSPECT** | `catalog.py:189` | Nhãn từ điển có khoảng trắng thừa `' Hà Nội '` → cảnh báo nhãn trả về không bị cắt khoảng trắng nếu bài chấm so khớp chuỗi chính xác. |
| `PROC01_none_input` | P2 | **SUSPECT** | `matcher.py:270` | Gọi `process(None)` → kiểm tra hành vi phòng thủ ngoài Cell 6 (hiện raise `TypeError` theo contract `str`). |
| `PROC02_int_input` | P2 | **SUSPECT** | `matcher.py:270` | Gọi `process(12345)` → kiểm tra đầu vào sai kiểu số nguyên (hiện raise `TypeError`). |
| `PROC03_empty_string` | P1 | **PASS** | `build_submission.py:28-30` | Gọi `process("")` → bắt buộc trả về `{"street": "", "ward": "", "province": ""}`, không crash. |
| `PROC04_punct_only` | P1 | **PASS** | `build_submission.py:28-30` | Gọi `process(",,, ;;; ---")` → chỉ có dấu phân cách, phải trả về 3 trường rỗng `""`. |
| `PROC05_emoji_only` | P1 | **PASS** | `build_submission.py:28-30` | Gọi `process("🏠🚗📍")` → chuỗi emoji không có token chữ/số, phải trả rỗng an toàn. |
| `PROC06_lone_surrogate` | P1 | **PASS** | `build_submission.py:28-30` | Địa chỉ chứa ký tự surrogate lỗi `"\ud800"` → kiểm tra bộ tokenize/Unicode không bị sập khi gặp ký tự lỗi encoding. |
| `PROC07_return_dict_mutation` | P0 | **PASS** | `matcher.py:274` | Sửa dict kết quả lần 1 rồi gọi lần 2 → đảm bảo luôn trả về dict mới hoàn toàn, không dùng chung tham chiếu bộ nhớ. |
| `PROC08_empty_vs_none_contract` | P1 | **SUSPECT** | `build_submission.py:30` | Ghi nhận `Solution.process()` quy đổi `None → ""`; nhắc team kiểm tra hợp đồng chấm bài cho trường khuyết. |
| `NB01_structure_and_grader_cells` | P0 | **PASS** | `Group_01/Group_01.ipynb` | Kiểm tra notebook đúng 7 code cells, đã xóa output/`execution_count`, giữ nguyên 2 cell chấm điểm của thầy, không chứa `drive.mount`, mọi hàm nằm gọn trong `class Solution`. |
| `NB02_isolated_py_ipynb_parity` | P0 | **PASS** | `Group_01.py` & `.ipynb` | Chạy cô lập bằng `python3 -I -S` từ `/tmp` (cấm import `address_segmentation`), xác nhận `.py` và `.ipynb` cho kết quả giống hệt nhau. |
| `ENV01_python312_test_prepared_error` | P2 | **SUSPECT** | `prepared.py:45` | Ghi nhận khác biệt môi trường Python 3.12.3 với legacy `marshal(..., allow_code=False)` trong `tests/test_prepared.py`. |

---

## 4. Chi Tiết Gate 2 & 3: Toàn Bộ 103/103 QA Corner Cases (9 Nhóm)

### 4.1. `Cat1_MissingField_Traps` (18 ca — Bẫy khuyết trường & ảo giác bịa nhãn)

| Case ID | Dict | Đầu vào (Input) | Kỳ vọng (`street \| ward \| province`) | Trạng thái (`c8287af`) | Ý nghĩa chi tiết (Meaning Detail) |
|---|---|---|---|---|---|
| `MF01_unlisted_ward_tan_dinh` | `public` | `12 inh Công Tráng, Phường Tân Định, Thành phố Hồ Chí Minh` | `Đinh Công Tráng \|  \| Hồ Chí Minh` | **FAIL** | Phường ngoài từ điển `Tân Định` bị Stage D ép khớp ảo giác sang `Tân Ninh` (`ward` bịa nhãn). |
| `MF02_unlisted_ward_ben_thanh` | `public` | `12 Lê Duẩn, Phường Bến Thành, Thành phố Hồ Chí Minh` | `Lê Duẩn \|  \| Hồ Chí Minh` | **FAIL** | Phường ngoài từ điển `Bến Thành` bị Stage D bịa nhãn thành `Tiến Thành` dù khác phụ âm đầu & thanh điệu. |
| `MF03_unlisted_ward_da_kao` | `public` | `12 Lê Duẩn, Phường Đa Kao, Thành phố Hồ Chí Minh` | `Lê Duẩn \|  \| Hồ Chí Minh` | **PASS** | Kiểm tra phường ngoài từ điển ngắn `Đa Kao` không bị Stage D bịa nhãn. |
| `MF04_unlisted_ward_hang_dao` | `public` | `12 Lê Duẩn, Phường Hàng Đào, Thành phố Hà Nội` | `Lê Duẩn \|  \| Hà Nội` | **PASS** | Kiểm tra phường cũ ngoài từ điển `Hàng Đào` phải trả về `""`. |
| `MF05_unlisted_ward_roman_IV` | `roman_an` | `123 Nguyễn Trãi, Phường IV, Thành phố Hồ Chí Minh` | `Nguyễn Trãi \|  \| Thành phố Hồ Chí Minh` | **PASS** | Bẫy tên phường bằng số La Mã `Phường IV` (len=9) xem có bị edit-distance 2 ép về `Phường An` hay không. |
| `MF06_unlisted_ward_roman_IX` | `roman_an` | `123 Nguyễn Trãi, Phường IX, Thành phố Hồ Chí Minh` | `Nguyễn Trãi \|  \| Thành phố Hồ Chí Minh` | **PASS** | Tương tự `MF05` với `Phường IX` tránh ảo giác `Phường An`. |
| `MF07_unlisted_ward_ha_giang` | `public` | `123 Đường Lê Lai, Phường Hà Giang, Tỉnh Tuyên Quang` | `Lê Lai \|  \| Tuyên Quang` | **PASS** | Bẫy `Phường Hà Giang` ngoài từ điển kích hoạt viết tắt `Phường` + `ha` → tránh bịa `Hương An`. |
| `MF08_unlisted_street_ha_dong_cross` | `public` | `123 Đường An Lạc, Phường Hà Đông, Thành phố Hà Nội` | ` \|  \| Hà Nội` | **FAIL** | Cả đường và phường đều ngoài từ điển; `Hà Đông` bị Stage D bịa thành `Hạ Long` ở `ward`. |
| `MF09_missing_ward_street_only_quang_trung` | `missing_ward_collision` | `50 Quang Trung, Thành phố Đà Nẵng` | `Quang Trung \|  \| Thành phố Đà Nẵng` | **FAIL** | Khuyết phường khi `Quang Trung` nằm ở cả dict đường & phường; thiếu ưu tiên số nhà đầu câu làm hòa điểm → mất `street`. |
| `MF10_missing_ward_second_street_steals` | `cross_theft` | `123 Trần Hưng Đạo, gần Nguyễn Trãi, Hà Nội` | `Trần Hưng Đạo \|  \| Hà Nội` | **FAIL** | Khuyết phường nhưng có thêm tên đường thứ 2 (`gần Nguyễn Trãi`) dễ bị cướp làm `ward: Phường Nguyễn Trãi`. |
| `MF11_missing_province_khu_dt_hallucinates` | `initials_trap` | `Số 10, Khu ĐT Dịch Vọng, Phường Dịch Vọng` | ` \| Phường Dịch Vọng \| ` | **FAIL** | Khuyết tỉnh nhưng có `Khu ĐT` (đô thị) → chữ `ĐT` dính bẫy `province_initials` thành `Đồng Tháp`. |
| `MF12_missing_province_dt_phone_hallucinates` | `initials_trap` | `123 Lê Lợi, Phường Bến Thành, ĐT 0901234567` | `Lê Lợi \| Phường Bến Thành \| ` | **FAIL** | Khuyết tỉnh nhưng có `ĐT <số điện thoại>` → chữ `ĐT` bị nhận nhầm thành `Đồng Tháp`. |
| `MF13_khu_dt_ties_real_hn` | `initials_trap` | `Số 10, Khu ĐT Dịch Vọng, Phường Dịch Vọng, HN` | ` \| Phường Dịch Vọng \| Hà Nội` | **FAIL** | `ĐT` (30.0) hòa điểm với tỉnh thật `HN` (30.0) ở cuối câu → làm mất trắng `province: Hà Nội`. |
| `MF14_noise_mat_tien_hallucinates_ward` | `public` | `Bán mặt tiền, Đường Phạm Viết Chánh, TP Đà Nẵng` | `Phạm Viết Chánh \|  \| Đà Nẵng` | **PASS** | Cụm rao vặt `Bán mặt tiền` không được khớp bừa vào từ điển phường. |
| `MF15_noise_nha_anh_hallucinates_street` | `public` | `Nhà anh Nguyễn Văn B, Phường Cẩm Lệ, TP Đà Nẵng` | ` \| Cẩm Lệ \| Đà Nẵng` | **FAIL** | Cụm tên người `Nhà anh Nguyễn Văn B` bị Stage D ép khớp `dist=1` thành tên đường `Nguyễn Văn Bé`. |
| `MF16_missing_all_delivery_noise` | `public` | `Giao giờ hành chính, gọi trước 0901234567` | ` \|  \| ` | **PASS** | Ghi chú giao hàng thuần túy không có địa chỉ → phải trả 3 trường rỗng. |
| `MF17_missing_street_alley_only` | `public` | `Hẻm 50, Phường Bồ Đề, Thành phố Hà Nội` | ` \| Bồ Đề \| Hà Nội` | **PASS** | Chỉ có số hẻm `Hẻm 50` không có tên đường → không được bịa tên đường. |
| `MF18_missing_ward_and_street_city_only` | `public` | `123 Lê Duẩn, Thành phố Lào Cai` | `Lê Duẩn \|  \| Lào Cai` | **PASS** | `Lào Cai` tồn tại ở cả phường & tỉnh; kiểm tra marker `Thành phố` phải giữ đúng `province` và không bịa `ward`. |

### 4.2. `Cat2_Teacher_Generator_Patterns` (15 ca — Mẫu sinh đề của Teacher v2)

| Case ID | Dict | Đầu vào (Input) | Kỳ vọng (`street \| ward \| province`) | Trạng thái (`c8287af`) | Ý nghĩa chi tiết (Meaning Detail) |
|---|---|---|---|---|---|
| `TV01_dropped_d_dac_lap_3` | `public` | `210 ắc Lập 3, Phường Thủy Xuân, Thành phố Huế` | `Đắc Lập 3 \| Thủy Xuân \| Huế` | **PASS** | Bẫy hàm `.lstrip('Đường ')` của thầy làm rơi chữ `'Đ'` ở đường có số (`ắc Lập 3` → `Đắc Lập 3`). |
| `TV02_dropped_d_dong_thanh_1` | `public` | `15 ông Thạnh 1, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Đông Thạnh 1 \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Mất `'Đ'` đầu đường có chữ số (`ông Thạnh 1` → `Đông Thạnh 1`), kiểm tra `guarded` index. |
| `TV03_dropped_d_dong_tra_1` | `public` | `15 ông Trà 1, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Đông Trà 1 \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Mất `'Đ'` đầu đường có chữ số (`ông Trà 1` → `Đông Trà 1`). |
| `TV04_dropped_d_dam_sen_22` | `public` | `15 ầm Sen 22, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Đầm Sen 22 \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Mất `'Đ'` đầu đường có chữ số (`ầm Sen 22` → `Đầm Sen 22`). |
| `TV05_dropped_d_dong_bai_3` | `public` | `15 ồng Bài 3, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Đồng Bài 3 \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Mất `'Đ'` đầu đường có chữ số (`ồng Bài 3` → `Đồng Bài 3`). |
| `TV06_dropped_d_dong_tri_2` | `public` | `15 ồng Trí 2, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Đồng Trí 2 \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Mất `'Đ'` đầu đường có chữ số (`ồng Trí 2` → `Đồng Trí 2`). |
| `TV07_dropped_d_dc_10` | `public` | `15 C 10, Phường Mường Lay, Tỉnh Điện Biên` | `ĐC 10 \| Mường Lay \| Điện Biên` | **PASS** | Mất `'Đ'` ở mã đường ngắn 2 chữ + số (`C 10` → `ĐC 10`). |
| `TV08_dropped_d_dcd_05` | `public` | `15 CD 05, Phường Mường Lay, Tỉnh Điện Biên` | `ĐCD 05 \| Mường Lay \| Điện Biên` | **PASS** | Mất `'Đ'` ở mã đường 3 chữ + số 0 đầu (`CD 05` → `ĐCD 05`). |
| `TV09_dropped_d_dx_049` | `public` | `15 X - 049, Phường Mường Lay, Tỉnh Điện Biên` | `ĐX - 049 \| Mường Lay \| Điện Biên` | **PASS** | Mất `'Đ'` ở mã đường có gạch nối `X - 049` → `ĐX - 049`. |
| `TV10_dropped_d_dinh_cong_trang` | `public` | `12 inh Công Tráng, Phường Bồ Đề, Thành phố Hà Nội` | `Đinh Công Tráng \| Bồ Đề \| Hà Nội` | **PASS** | Mất `'Đ'` gặp cặp gần dấu (`Đinh Công Tráng` vs `Đinh Cõng Tráng`) — kiểm tra tie-break dấu NFC. |
| `TV11_dropped_d_dinh_cong_trang_tilde` | `public` | `12 inh Cõng Tráng, Phường Bồ Đề, Thành phố Hà Nội` | `Đinh Cõng Tráng \| Bồ Đề \| Hà Nội` | **PASS** | Cặp đối xứng với `TV10`: giữ đúng dấu ngã `Cõng` thay vì hòa với `Công`. |
| `TV12_spaced_house_suffix_74_59_B_compact` | `public` | `74/59 B ÂuCơ, Phường Hồng Hà, Thành phố Hà Nội` | `Âu Cơ \| Hồng Hà \| Hà Nội` | **PASS** | Số nhà hậu tố tách rời `74/59 B` (mẫu dòng 125 `public.json`) + tên đường viết dính `ÂuCơ`. |
| `TV13_spaced_house_suffix_74_59_B_typo` | `public` | `74/59 B Lê Laj, Phường Hồng Hà, Thành phố Hà Nội` | `Lê Lai \| Hồng Hà \| Hà Nội` | **PASS** | Số nhà `74/59 B` + typo 1 chữ cuối `Lê Laj` → kiểm tra `name_start` bỏ `B`. |
| `TV14_attached_house_num_123Le` | `public` | `123Lê Duẩn, Phường Bồ Đề, Thành phố Hà Nội` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Số nhà dính liền tên đường `123Lê` → kiểm tra `split_house_prefix`. |
| `TV15_attached_house_slash_56_33Pham` | `public` | `56/33Phạm Viết Chánh, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Phạm Viết Chánh \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Số nhà xuyệt dính liền `56/33Phạm` → kiểm tra `ATTACHED_NUMBER`. |

### 4.3. `Cat3_SubAddress_Prefixes` (9 ca — Tiền tố phụ ngõ/ngách/kiệt/hẻm/tầng/lô/ấp/KP + typo)

| Case ID | Dict | Đầu vào (Input) | Kỳ vọng (`street \| ward \| province`) | Trạng thái (`c8287af`) | Ý nghĩa chi tiết (Meaning Detail) |
|---|---|---|---|---|---|
| `SA01_ngach_34_9_typo` | `public` | `Ngách 34/9 Nguyễn Khắc Việtn, Phường Việt Hưng, Thành phố Hà Nội` | `Nguyễn Khắc Viện \| Việt Hưng \| Hà Nội` | **PASS** | Tiền tố `Ngách 34/9` + typo tên đường → kiểm tra `name_start` bỏ được tiền tố + số có `/`. |
| `SA02_kiet_74_typo` | `public` | `Kiệt 74 Võ Văn Kiệtt, Phường An Hải, Thành phố Đà Nẵng` | `Võ Văn Kiệt \| An Hải \| Đà Nẵng` | **PASS** | Tiền tố miền Trung `Kiệt 74` + typo. |
| `SA03_hem_122_typo` | `public` | `Hẻm 122 Nguyễn Thái Họcc, Phường Quy Nhơn, Tỉnh Gia Lai` | `Nguyễn Thái Học \| Quy Nhơn \| Gia Lai` | **PASS** | Tiền tố miền Nam `Hẻm 122` + typo. |
| `SA04_ngo_76_typo` | `public` | `Ngõ 76 Yên Phuj, Phường Tây Hồ, Thành phố Hà Nội` | `Yên Phụ \| Tây Hồ \| Hà Nội` | **PASS** | Tiền tố miền Bắc `Ngõ 76` + typo/Telex `Phuj`. |
| `SA05_so_nha_56_typo` | `public` | `Số nhà 56 Lê Duẩnn, Phường Bồ Đề, Thành phố Hà Nội` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Cụm 2 từ `Số nhà 56` + typo. |
| `SA06_tang_2_typo` | `public` | `Tầng 2 số 56 Phạm Viết Chnáh, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Phạm Viết Chánh \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Tiền tố lồng nhau `Tầng 2 số 56` + typo đảo chữ. |
| `SA07_lo_a5_typo` | `public` | `Lô A5 Phạm Viết Chnáh, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Phạm Viết Chánh \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Tiền tố `Lô A5` (chữ + số) + typo. |
| `SA08_ap_3_typo` | `ap_kp` | `Ấp 3 Hòa Phuu, Cần Thơ` | ` \| Xã Hòa Phú \| Cần Thơ` | **FAIL** | `Ấp 3` chưa có trong `name_start`, khiến chữ số `3` dính vào span làm fail recovery `Xã Hòa Phú`. |
| `SA09_kp_2_typo` | `ap_kp` | `KP 2 Bến Thànhh, Thành phố Hồ Chí Minh` | ` \| Phường Bến Thành \| Thành phố Hồ Chí Minh` | **FAIL** | `KP 2` (Khu phố) chưa có trong `name_start`, làm fail recovery `Phường Bến Thành`. |

### 4.4. `Cat4_Markers_And_Embedded` (13 ca — Marker viết dính, đa dấu chấm & marker nhúng trong tên)

| Case ID | Dict | Đầu vào (Input) | Kỳ vọng (`street \| ward \| province`) | Trạng thái (`c8287af`) | Ý nghĩa chi tiết (Meaning Detail) |
|---|---|---|---|---|---|
| `MK01_multiword_joined_thanh_pho` | `public` | `Đường Phạm Viết Chánh, Phường Cẩm Lệ, ThànhphốĐà Nẵng` | `Phạm Viết Chánh \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Marker 2 từ viết dính nội bộ `ThànhphốĐà Nẵng` khi tỉnh không có prefix. |
| `MK02_multiword_joined_can_tho` | `public` | `Hẻm 50 Quang Trung, Phường Ninh Kiều, ThànhphốCần Thơ` | `Quang Trung \| Ninh Kiều \| Cần Thơ` | **PASS** | `ThànhphốCần Thơ` viết dính sau đường `Quang Trung`. |
| `MK03_multiword_joined_thi_tran` | `hue_alt` | `12 Lê Lợi, ThịtrấnCửa Tùng, Khánh Hòa` | `Lê Lợi \|  \| Khánh Hòa` | **PASS** | `ThịtrấnCửa Tùng` viết dính (lưu ý từ điển `hue_alt` không có `Cửa Tùng` nên kỳ vọng `ward=""`). |
| `MK04_multidot_tp_lao_cai` | `public` | `Phố Lê Khôi, T.P. Lào Cai` | `Lê Khôi \|  \| Lào Cai` | **PASS** | Bẫy `T.P.` tách thành `('t','p')` khiến chữ `p` đứng cạnh `Lào Cai` bị tưởng là `Phường Lào Cai`. |
| `MK05_multidot_tp_hn` | `public` | `12 Lê Duẩn, Phường Bồ Đề, T.P. HN` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | `T.P.` kết hợp viết tắt tỉnh `HN`. |
| `MK06_alt_marker_ph_phg` | `public` | `12 Lê Duẩn, Phg Cẩm Lệe, Thành phố Đà Nẵng` | `Lê Duẩn \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Marker viết tắt phổ biến `Phg` + typo trên tên phường. |
| `MK07_dac_khu_tier_2025` | `dac_khu` | `12 Lê Lợi, ĐK. Côn Đảo, TP. HCM` | `Lê Lợi \| Đặc khu Côn Đảo \| Thành phố Hồ Chí Minh` | **FAIL** | Đơn vị hành chính mới 2025 `Đặc khu` / `ĐK.` chưa có trong `WARD_PREFIX_PATTERNS` & `MARKER_ENDINGS`. |
| `MK08_tinh_hue_vs_tp_hue` | `hue_alt` | `10 Lê Lợi, Phường Thuận Hóa, Tỉnh Huế` | `Lê Lợi \| Phường Thuận Hóa \| Thành phố Huế` | **FAIL** | Khi input ghi nhầm `Tỉnh Huế` nhưng từ điển là `Thành phố Huế`, `accepts_marker` từ chối khớp. |
| `MK09_joined_guard_phuong_an` | `public` | `12 Lê Duẩn, PHương An, Thành phố Huế` | `Lê Duẩn \| Hương An \| Huế` | **PASS** | Marker 1 chữ `P` viết dính `Hương An` thành `PHương An` (dễ nhầm với chữ `phương`). |
| `MK10_embedded_marker_pho_hien` | `public` | `12 Lê Duẩn, Phường Phố Hiếns, Tỉnh Hưng Yên` | `Lê Duẩn \| Phố Hiến \| Hưng Yên` | **PASS** | Tên phường bắt đầu bằng từ `Phố` (`Phố Hiến`) + typo → tránh cắt nhầm `Phố` thành marker đường. |
| `MK11_embedded_abbreviated_duong` | `public` | `Ngõ Số 177 Đ. Quang Trung, Phường Quang Trung, Tỉnh Thanh Hóa` | `Ngõ Số 177 Đường Quang Trung \| Quang Trung \| Thanh Hóa` | **PASS** | Tên đường có chữ `Đ.` viết tắt nằm giữa (`Ngõ Số 177 Đ. Quang Trung`). |
| `MK12_embedded_xa_dan_typo` | `xadan` | `123 Xã Đànn, Phường Bến Thành, Hà Nội` | `Xã Đàn \| Phường Bến Thành \| Hà Nội` | **FAIL** | Tên đường `Xã Đàn` có chữ `Xã` ở đầu + typo → `extract_spans` cắt nhầm `Xã` làm marker `ward`, làm rớt `street`. |
| `MK13_joined_marker_abbrev_first_word` | `public` | `76 Pham V Chanh, PC L, TPD N` | `Phạm Viết Chánh \|  \| ` | **PASS** | Viết tắt nhiều nghiệm (`PC L`, `TPD N`) phải abstain thành `""` nhưng vẫn giữ được đường duy nhất `Phạm Viết Chánh`. |

### 4.5. `Cat5_Delimiters_And_Unicode` (12 ca — Dấu phân cách `/ - | .`, thiếu dấu phẩy & Unicode)

| Case ID | Dict | Đầu vào (Input) | Kỳ vọng (`street \| ward \| province`) | Trạng thái (`c8287af`) | Ý nghĩa chi tiết (Meaning Detail) |
|---|---|---|---|---|---|
| `DL01_unspaced_slash_sep` | `public` | `12 Lê Duẩn/Bồ Đề/Hà Nội` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Dấu `/` viết sát không khoảng trắng ngăn cách 3 trường (`FIELD_SLASH`). |
| `DL02_hyphen_sep_typo` | `public` | `12 Pham Viet Chnah - Cam Le - Da Nang` | `Phạm Viết Chánh \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Dấu ` - ` thay dấu phẩy kết hợp không dấu + typo (`FIELD_DASH`). |
| `DL03_pipe_sep_typo` | `public` | `12 Pham Viet Chnah \| Cam Le \| Da Nang` | `Phạm Viết Chánh \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Dấu `\|` thay dấu phẩy kết hợp không dấu + typo. |
| `DL04_dot_sep_typo` | `public` | `12 Pham Viet Chnah. Cam Le. Da Nang` | `Phạm Viết Chánh \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Dấu `.` ngăn cách các trường kết hợp typo. |
| `DL05_cross_hyphen_false_exact` | `vinh_nguyen` | `Phuong Vinh Nguyen - Hue` | ` \| Phường Vĩnh Nguyên \| Huế` | **PASS** | Bẫy `Nguyen - Hue` tạo khớp ảo `street="Nguyễn Huệ"` nếu không tách thành phần tại ` - `. |
| `DL06_nocomma_markerless_typo` | `public` | `12 le duan bo de ha noj` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Địa chỉ không dấu phẩy, không marker, không dấu tiếng Việt, kèm typo cuối (`ha noj`) → kiểm tra `infer_components`. |
| `DL07_trailing_exact_not_trimmed` | `public` | `12 Lê Duẩn, P. Bồ Đềe Hà Nội` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Phường bị typo dính liền với tỉnh ở phía sau không có dấu phẩy (`P. Bồ Đềe Hà Nội`). |
| `DL08_zwsp_inside_word` | `public` | `12 Lê\u200b Duẩn, Phường Bồ Đề, Thành phố Hà Nội` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Ký tự zero-width space (`U+200B`) chèn giữa từ do copy-paste web. |
| `DL09_zwsp_after_marker` | `public` | `12 Lê Duẩn, P.\u200b Bồ Đề, Thành phố Hà Nội` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Ký tự `U+200B` đứng ngay sau `P.` kiểm tra `is_valid_marker_delimiter`. |
| `DL10_latin_eth_confusable` | `public` | `12 Ðiện Biên Phủ, Phường Thanh Khê, Ðà Nẵng` | `Điện Biên Phủ \| Thanh Khê \| Đà Nẵng` | **PASS** | Ký tự Latin Eth `Ð` (`U+00D0`, giống hệt `Đ` `U+0110`) → kiểm tra chuẩn hóa không mất tỉnh/đường. |
| `DL11_cyrillic_homoglyph` | `public` | `12 Lê Duẩn, Phường Bồ Đề, ТP. НN` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **FAIL** | Ký tự Cyrillic `Т`, `Н` giống hệt ASCII `T`, `H` → viết tắt tỉnh `ТP. НN` không khớp ASCII. |
| `DL12_nfd_equal_ccc_order` | `public` | `12 Nguyẽ̂n Trãi, Phường Bồ Đề, Thành phố Hà Nội` | `Nguyễn Trãi \| Bồ Đề \| Hà Nội` | **PASS** | Chuỗi NFD có thứ tự dấu kết hợp ngang CCC (`e + ngã + mũ`) khác chuẩn NFC thông thường. |

### 4.6. `Cat6_Numeric_And_Ethnic` (9 ca — Đường số, mã bưu chính, viết tắt chữ-số & tiếng dân tộc)

| Case ID | Dict | Đầu vào (Input) | Kỳ vọng (`street \| ward \| province`) | Trạng thái (`c8287af`) | Ý nghĩa chi tiết (Meaning Detail) |
|---|---|---|---|---|---|
| `NM01_slash_vs_thang_3_2` | `public` | `120 Đường 3/2, Phường Hải Châu, Thành phố Đà Nẵng` | `3 Tháng 2 \| Hải Châu \| Đà Nẵng` | **PASS** | Viết tắt ngày tháng `3/2` ánh xạ sang nhãn chuẩn `3 Tháng 2` (`month_aliases`). |
| `NM02_hyphen_vs_slash_3_2` | `ethnic` | `120 Đường 3-2, Xã Ea H'leo, Đắk Lắk` | `3/2 \| Xã Ea H'leo \| Đắk Lắk` | **FAIL** | Đường `3-2` bị tách thành `('3','2')` nên không khớp nhãn `3/2` trong từ điển. |
| `NM03_leading_zero_dcd_5` | `public` | `Số 461 ĐCD 5, Phường Mường Lay, Tỉnh Điện Biên` | `ĐCD 05 \| Mường Lay \| Điện Biên` | **PASS** | Bỏ số 0 dẫn đầu ở mã đường (`ĐCD 5` → `ĐCD 05`, `unpadded_codes`). |
| `NM04_numeric_street_typo` | `public` | `123 Đường 3 Thangg 2, Phường Hải Châu, Thành phố Đà Nẵng` | `3 Tháng 2 \| Hải Châu \| Đà Nẵng` | **PASS** | Typo chữ cái bên trong tên đường chứa số (`3 Thangg 2`). |
| `NM05_numeric_street_postal_code` | `public` | `123 Đường 3 Tháng 2 700000, Phường Hải Châu, Thành phố Đà Nẵng` | `3 Tháng 2 \| Hải Châu \| Đà Nẵng` | **PASS** | Mã bưu chính 6 số `700000` đứng ngay sau đường số `3 Tháng 2`. |
| `NM06_alnum_abbrev_ql13` | `public` | `123 QL13, Phường Bình Dương, Thành phố Hồ Chí Minh` | `Quốc Lộ 13 \| Bình Dương \| Hồ Chí Minh` | **PASS** | Viết tắt chữ + số viết liền `QL13` → `Quốc Lộ 13` (`_body_initials`). |
| `NM07_alnum_abbrev_cmt8` | `public` | `123 CMT8, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Cách Mạng Tháng 8 \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Viết tắt chữ + số viết liền `CMT8` → `Cách Mạng Tháng 8`. |
| `NM08_ethnic_dran_no_apos` | `ethnic` | `12 Lê Lợi, TT. DRan, Lâm Đồng` | `Lê Lợi \| Thị trấn D'Ran \| Lâm Đồng` | **PASS** | Mất dấu nháy đơn trong tên dân tộc ngắn `D'Ran` (`DRan`). |
| `NM09_ethnic_ea_hleo_apos_vs_no_apos` | `ethnic_no_apos` | `12 Lê Lợi, Xã Ea H'leo, Đắk Lắk` | `Lê Lợi \| Xã Ea Hleo \| Đắk Lắk` | **PASS** | Input có dấu nháy đơn `Ea H'leo` nhưng từ điển viết liền `Ea Hleo`. |

### 4.7. `Cat7_Typing_And_Loanwords` (15 ca — Bộ gõ Telex/VNI, từ mượn tiếng Anh & dấu cũ/mới)

| Case ID | Dict | Đầu vào (Input) | Kỳ vọng (`street \| ward \| province`) | Trạng thái (`c8287af`) | Ý nghĩa chi tiết (Meaning Detail) |
|---|---|---|---|---|---|
| `TY01_loanword_unis_roads` | `public` | `12 UNIS Roads, Phường Tây Hồ, Thành phố Hà Nội` | `UNIS Road \| Tây Hồ \| Hà Nội` | **PASS** | Từ tiếng Anh có `'s'` cuối (`Roads`) — kiểm tra `NON_VIETNAMESE_ENDING` không bị `contradicts_tone` chặn nhầm. |
| `TY02_loanword_exports` | `public` | `12 Exports, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Export \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Từ tiếng Anh `Exports` tránh bị hiểu nhầm `'s'` là dấu sắc Telex. |
| `TY03_loanword_yersins` | `loanword_yersin` | `123 Yersins, Phường Bến Thành, Hà Nội` | `Yersin \| Phường Bến Thành \| Hà Nội` | **FAIL** | `Yersin` kết thúc bằng `'n'` (coda tiếng Việt hợp lệ) nên `Yersins` bị `contradicts_tone` coi là dấu sắc. |
| `TY04_short_telex_tp_hues` | `public` | `12 Lê Duẩn, Phường Phú Xuân, TP. Hues` | `Lê Duẩn \| Phú Xuân \| Huế` | **PASS** | Tên tỉnh ngắn 3 chữ `Huế` gõ Telex `Hues` có marker `TP.`. |
| `TY05_short_vni_tp_hue61` | `public` | `12 Lê Duẩn, Phường Phú Xuân, TP. Hue61` | `Lê Duẩn \| Phú Xuân \| Huế` | **PASS** | Tên tỉnh ngắn 3 chữ `Huế` gõ VNI `Hue61` có marker `TP.`. |
| `TY06_short_len2_ys` | `short_len2` | `123 Ys Yeen, Phường Ỷ La, Hà Nội` | `Ý Yên \| Phường Ỷ La \| Hà Nội` | **FAIL** | Âm tiết 2 ký tự `Ys` bị điều kiện `len(text) > 2` trong `decode_token` từ chối giải mã dấu sắc. |
| `TY07_literal_oo_plus_telex_muong_toong` | `public` | `12 Lê Duẩn, Phường muwowngf toong, Tỉnh Điện Biên` | `Lê Duẩn \| Mường Toong \| Điện Biên` | **PASS** | Chữ `'oo'` thật trong `Toong` đi kèm từ Telex `muwowngf` → kiểm tra nhánh biến thể giữ nguyên `'oo'`. |
| `TY08_telex_ooo_escape_boong` | `telex_ooo` | `10 Lê Lợi, Xã Boooongf, Lạng Sơn` | `Lê Lợi \| Xã Boòng \| Lạng Sơn` | **FAIL** | Gõ thoát `'ooo'` trong Unikey (`Boooongf`) bị `replace('oo', 'ô')` đổi sai thành `'bôoong'`. |
| `TY09_telex_free_w_truong_son` | `public` | `12 Đường Truongwf Sơn, Phường Cẩm Lệ, Thành phố Đà Nẵng` | `Trường Sơn \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Gõ tự do chữ `'w'` đặt cuối từ (`Truongwf`) thay vì ngay sau `'u'`/`'o'`. |
| `TY10_telex_standalone_w_tu` | `public` | `10 Lý Twj Trọng, Phường Bồ Đề, Thành phố Hà Nội` | `Lý Tự Trọng \| Bồ Đề \| Hà Nội` | **PASS** | Chữ `'w'` đứng một mình thay `'ư'` (`Twj` → `Tự`). |
| `TY11_vni_mid_syllable_digits` | `public` | `123 Nguye4n Trãi, Phường Bồ Đề, Thành phố Hà Nội` | `Nguyễn Trãi \| Bồ Đề \| Hà Nội` | **PASS** | Gõ VNI đặt số dấu thanh giữa âm tiết (`Nguye4n`) qua `VNI_INNER_TONE`. |
| `TY12_combined_compact_plus_telex` | `public` | `12 Lê Duẩn, PhuongfCamLe, Thành phố Đà Nẵng` | `Lê Duẩn \| Cẩm Lệ \| Đà Nẵng` | **PASS** | Kết hợp vừa viết dính vừa gõ Telex marker (`PhuongfCamLe`). |
| `TY13_telex_marker_dduowngf` | `public` | `10 Dduowngf Lê Duẩn, Phường Bồ Đề, Thành phố Hà Nội` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Marker đường gõ Telex `Dduowngf` → kiểm tra `TYPED_MARKERS` trong `typed_markers`. |
| `TY14_old_vs_new_tone_tie` | `tone_tie` | `10 Lê Lợi, Phường An Hoà, Khánh Hòa` | `Lê Lợi \| Phường An Hòa \| Khánh Hòa` | **FAIL** | Dấu kiểu cũ `Hoà` khác NFC kiểu mới `Hòa` → rớt xuống `folded` và tự hòa điểm với `Phường An Hóa`. |
| `TY15_contradicts_tone_false_neg_mid` | `public` | `12 Lê Duẩn, Phường Thuyr Xuân, Thành phố Huế` | `Lê Duẩn \| Thủy Xuân \| Huế` | **PASS** | Kiểm tra gõ Telex thanh điệu `Thuyr` kết hợp với `contradicts_tone`. |

### 4.8. `Cat8_Selection_And_Legacy` (8 ca — Bẫy chọn lọc `select.py`, ghi chú giao hàng & địa danh 3 cấp cũ)

| Case ID | Dict | Đầu vào (Input) | Kỳ vọng (`street \| ward \| province`) | Trạng thái (`c8287af`) | Ý nghĩa chi tiết (Meaning Detail) |
|---|---|---|---|---|---|
| `SL01_delivery_note_marked_street` | `public` | `12 Lê Duẩn, Phường Bồ Đề, Thành phố Hà Nội (gần đường Quang Trung)` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Ghi chú `(gần đường Quang Trung)` có marker đường (`120.0`) có thắng được đường thật không marker `Lê Duẩn` (`100.0`) không (`DELIVERY_NOTE`). |
| `SL02_delivery_note_province_vs_initials` | `public` | `12 Lê Duẩn, Phường Bồ Đề, TP. HCM (gửi từ Hà Nội)` | `Lê Duẩn \| Bồ Đề \| Hồ Chí Minh` | **PASS** | Ghi chú `(gửi từ Hà Nội)` nếu không bị cắt sẽ thắng viết tắt thật `TP. HCM`. |
| `SL03_legacy_district_hijacks_ward` | `public` | `12 Đường Lý Thường Kiệt, Phường Hàng Đào, Quận Hoàn Kiếm, Hà Nội` | `Lý Thường Kiệt \|  \| Hà Nội` | **PASS** | Địa chỉ 3 cấp cũ có phường ngoài từ điển + `Quận Hoàn Kiếm` không được cướp vào `ward`. |
| `SL04_legacy_tp_nha_trang_hijacks` | `legacy_3tier` | `10 Trần Phú, TP. Nha Trang, Khánh Hòa` | `Trần Phú \|  \| Khánh Hòa` | **PASS** | Thành phố thuộc tỉnh cũ `TP. Nha Trang` không được lọt vào `ward="Nha Trang"` nhờ `conflicts_with_marker`. |
| `SL05_folded_longer_kills_exact_shorter` | `tone_tie` | `123 Trần Hưng Đạo, Phường An Bình Đống, Hà Nội` | `Trần Hưng Đạo \| Phường An Bình \| Hà Nội` | **FAIL** | Ứng viên `folded` dài hơn (`Phường An Bình Đồng`, `75.0`) xóa ứng viên `exact` cao điểm hơn (`Phường An Bình`, `125.0`) bất chấp mâu thuẫn dấu `'Đống'` vs `'Đồng'`. |
| `SL06_conjunction_ampersand_asymmetry` | `lang_conj` | `Góc đường Láng & Trần Hưng Đạo, Hà Nội` | ` \|  \| Hà Nội` | **PASS** | Liên từ `&` phải lan truyền marker `đường` cho cả 2 tên đường để tự hòa điểm & abstain `street`. |
| `SL07_conjunction_has_prefix_asymmetry` | `lang_conj` | `Góc đường Láng và Trần Hưng Đạo, Hà Nội` | ` \|  \| Hà Nội` | **PASS** | Liên từ `và` phải lan truyền đồng đều kể cả bonus `has_prefix=+5.0` để `Đường Láng` không thắng `Trần Hưng Đạo`. |
| `SL08_topk8_overflow_ties_prunes_field` | `public` | `12 Lê Duẩn, Phường Bồ Đề, Hà Nội, Hà Nội, ... (9 lần)` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | Khi cùng 1 nhãn lặp lại `9` lần (`> top_k=8`), kiểm tra `select.py` gộp lặp đồng nhất thay vì prune mất trắng `province`. |

### 4.9. `Cat9_FastPath_And_Budgets` (4 ca — Bẫy Fast-Path & Cạn ngân sách Stage D)

| Case ID | Dict | Đầu vào (Input) | Kỳ vọng (`street \| ward \| province`) | Trạng thái (`c8287af`) | Ý nghĩa chi tiết (Meaning Detail) |
|---|---|---|---|---|---|
| `FP01_fastpath_so_blocks_extension` | `fastpath_so` | `123 Lê Lợi, Phường An Sơ, Hà Nội` | `Lê Lợi \| Phường An Sơn \| Hà Nội` | **PASS** | Bẫy `token.folded == "so"` được miễn phủ trong `_is_full_exact_fast_path` → kiểm tra không được bỏ qua bước mở rộng `Phường An Sơ → Phường An Sơn`. |
| `FP02_fastpath_crossfield_losers` | `fastpath_cross` | `123 An Ha, Phường Bến Thành, Hà Nội` | `An Hòa \| Phường Bến Thành \| Hà Nội` | **FAIL** | Hai mảnh thua cuộc khác trường (`Phường An` + `Phường Hà`) phủ kín token `'An Ha'`, đánh lừa Fast-Path bỏ qua bước recovery `'An Hòa'`. |
| `BG01_budget_128_spans_kills_fuzzy` | `public` | `a,a,...(128 lần)...,123 Lê Duẩnn, Phường Bồ Đề, Thành phố Hà Nội` | `Lê Duẩn \| Bồ Đề \| Hà Nội` | **PASS** | 128 span rác `'a'` thử làm cạn `max_fuzzy_spans=128` trước khi tới phần địa chỉ thật ở cuối. |
| `BG02_short_name_telex_self_dos` | `public` | `123 Kim Max, Phường Bồ Đề, Thành phố Hà Nội` | `Kim Mã \| Bồ Đề \| Hà Nội` | **PASS** | Tên ngắn 6 ký tự gõ Telex (`Kim Max` → `Kim Mã`) kiểm tra không bị chạm trần `candidates_per_span`. |

---

## 5. Chi Tiết Gate 3B: 11 Kịch Bản Perturbation & 35+10 Kịch Bản `probe_teacher_v2.py`

### 5.1. 11 Kịch Bản Perturbation trên `public.json` (200 địa chỉ × 3 trường = 600 trường/kịch bản)

| Kịch bản (`scenario`) | Cách sinh dữ liệu biến đổi từ `public.json` | Kết quả (`c8287af`) | Ý nghĩa kiểm thử & Ghi chú đo đạc |
|---|---|---|---|
| `clean_public` | Giữ nguyên 200 địa chỉ chuẩn trong `public.json`. | **600/600** (10.00) | Đường cơ sở chuẩn (baseline). |
| `missing_street_removed` | Chỉ giữ `Phường <ward>, Tỉnh <province>`. | **600/600** (10.00) | Kiểm tra khi khuyết hoàn toàn đường thì `street` phải là `""`. |
| `missing_ward_removed` | Xóa thành phần chứa `ward` khỏi chuỗi gốc. | **588/600** (9.80) | Bẫy khuyết phường (`12` miss gồm `7` ca `Hẻm/Kiệt <số>` + `5` ca lỗi đo của script QA xóa nhầm tỉnh `Lào Cai`). |
| `missing_ward_unlisted_replaced` | Thay phường thật bằng 5 phường ngoài từ điển (`Tân Định`, `Bến Thành`, `Đa Kao`, `Hàng Đào`, `Tràng Tiền`). | **515/600** (8.58) | Đo trực tiếp tỷ lệ ảo giác (`80` ca bịa nhãn phường ở Stage D). |
| `missing_province_removed` | Chỉ giữ `Đường <street>, Phường <ward>`. | **600/600** (10.00) | Kiểm tra khi khuyết tỉnh không được bịa nhãn tỉnh. |
| `alley_12A_plus_street_typo` | Đổi thành `Ngõ 12A <street_typo>, Phường <ward>, Tỉnh <province>`. | **567/600** (9.45) | Kiểm tra `name_start` bỏ `Ngõ 12A` + khôi phục typo (`32` ca sót chủ yếu là đường siêu ngắn/số như `B5z`, `Số z`, `Hải Âu z`). |
| `hyphen_delim_and_slash_sep` | Thay `, ` xen kẽ bằng ` - ` hoặc `/`. | **600/600** (10.00) | Kiểm tra `address_view` xử lý dấu phân cách `-` và `/`. |
| `parenthetical_delivery_note` | Nối thêm `(gần đường Quang Trung)` vào cuối câu. | **600/600** (10.00) | Kiểm tra `DELIVERY_NOTE` cắt sạch nhiễu giao hàng. |
| `legacy_3tier_district_inserted` | Chèn Quận/Huyện cũ (`Quận Hoàn Kiếm`, `Huyện An Phú`...) vào giữa phường và tỉnh. | **600/600** (10.00) | Kiểm tra `conflicts_with_marker` chặn địa danh cấp huyện cũ. |
| `telex_terminal_all` | Chuyển toàn bộ từ sang Telex đặt dấu cuối âm tiết. | **544/600** (9.07) | Đo hồi phục Telex toàn câu *(có nhiễu từ script QA gắn dấu ra sau dấu phẩy như `Linh,x`)*. |
| `telex_midword_all` | Chuyển toàn bộ từ sang Telex đặt dấu trước phụ âm cuối. | **123/600** (2.05) | Stress test cực đoan cho Telex giữa âm (hiện decoder chưa hỗ trợ chế độ này). |

### 5.2. 35 Kịch Bản Chuẩn & 10 Kịch Bản `--boundaries` trong [`probe_teacher_v2.py`](../tools/probe_teacher_v2.py)
Công cụ `probe_teacher_v2.py` sinh biến thể trực tiếp từ `public.json` + `public_list_*`, lưu `input_sha256` để so hồi quy qua `--baseline`:
- **35 kịch bản chuẩn (`build_groups`)**: `public`, `folded`, `no_comma`, `dash`, `slash`, `bare`, `bare_no_comma`, `compact_names`, `telex_names`, `telex_original` *(đạt `573/600` trên `c8287af`)*, `without_ward` *(`593/600`)*, `joined_city`, `dotted_city`, `initial_control`, `lost_initial`, `house_control`, `attached_house`, `house_slash_fields`, `bare_street_typo`, `bare_ward_typo`, `bare_province_typo`, `three_typos` *(`593/600`)*, `typos_no_comma`, `typos_folded` *(`587/600`)*, `typos_folded_no_comma` *(`594/600`)*, `number_clean`, `number_typo`, `alley_clean`, `alley_typo`, `suffix_clean`, `suffix_typo`, `ward_typo`, `province_typo`, `original_alley_typo`, và **`mixed_fields`** (`600/600` — ghép ngẫu nhiên 3 trường từ 3 dòng khác nhau để kiểm chứng luật bỏ phân cấp địa lý ngày 22/12/2026).
- **10 kịch bản mở rộng (`--boundaries` / `boundary_groups`)**: `slash_first`, `slash_second`, `compact_no_comma`, `comma_before_ward`, `comma_after_ward`, `attached_alley`, `attached_after_so`, `house_4A`, và `joined_street` (`Đường` + toàn bộ tên đường trong `public_list_street.txt`).

---

## 6. Chi Tiết Gate 4: 6 Runtime Workloads, Profiling Top-15 & Cách Đọc Biểu Đồ

| Workload | Số mẫu (`n`) | Từ điển sử dụng | Ý nghĩa đo hiệu năng |
|---|---:|---|---|
| `public` | 600 | `public` | Chạy 3 vòng × 200 câu `public.json` để đo tốc độ trung bình & warm-cache thực tế (`0.404 ms` avg @ `c8287af`). |
| `qa_corner_cases` | 103 | 20 dict trong QA | Đo latency trên các ca bẫy biên/dị biệt (`0.709 ms` avg @ `c8287af`). |
| `public_perturbed` | 2,200 | `public` | Đo latency khi kết hợp đủ 11 phép biến đổi trên `public.json` (`0.996 ms` avg @ `c8287af`). |
| `scale_23.8k_exact` | 200 | `scale_23.8k` | Kiểm tra khả năng mở rộng Stage C khi từ điển đường tăng lên `23,800` mục (`10.299 ms` avg @ `c8287af`). |
| `scale_23.8k_recovery` | 60 | `scale_23.8k` | Stress test Stage D gồm 55 typo ngẫu nhiên + 5 ca họ phổ biến (`Nguyen`, `Tran`, `Le`, `Pham`) (`47.072 ms` avg / `134.988 ms` max @ `c8287af`). |
| `noisy_long` | 16 | `noisy` | Chuỗi lặp rác dài từ `205` đến `41,006` ký tự từ `stress_workload("noisy")` (`2.840 ms` avg / `8.065 ms` max @ `c8287af`). |

- **Cách gắn nhãn Top-15 Bottleneck (`profile_slowest_cases`)**: Chạy lại `identify_with_trace()` cho 15 ca chậm nhất và tự phân loại theo ngưỡng: `len >= 2000` (scan chuỗi dài), `postings >= 500 or verifications >= 100` (bucket dày / OSA Stage D), `retrieved >= 12` (Stage C + `select.py`), hoặc overhead tổng hợp.
- **Cách đọc 2 biểu đồ**: `runtime_histogram.png` vẽ phân bố log-scale kèm vạch đứt `10 ms` (Avg Limit) và `100 ms` (Max Limit) — tiêu đề màu xanh là đạt, đỏ là `VIOLATE`; `slowest_cases.png` xếp hạng 15 ca chậm nhất kèm số `postings` và `verifications` để Dev khoanh vùng tối ưu.

---

## 7. Bản Đồ 17 File Unit Test Native Của Repo (`228 tests`)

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
| [`test_typing.py`](../tests/test_typing.py) | 8 | Chế độ `compact`, `telex`, `vni`, `contradicts_tone` và giới hạn work budget Stage E. |
| [`test_input_recovery.py`](../tests/test_input_recovery.py) | 16 | Hồi quy khôi phục đầu vào (dấu gạch, xuyệt, marker dính, typo) trên bộ từ điển Teacher v2. |
| [`test_teacher_v2.py`](../tests/test_teacher_v2.py) | 7 | Kiểm tra `joined_markers`, bộ dữ liệu Teacher v2 và cấu trúc đóng gói `Group_01`. |
| [`test_probe_teacher_v2.py`](../tests/test_probe_teacher_v2.py) | 5 | Tự kiểm tra trình sinh biến thể `probe_teacher_v2.py` (không phụ thuộc độ chính xác matcher). |
| [`test_prepared.py`](../tests/test_prepared.py) | 11 | Kiểm thử biên dịch từ điển `PreparedMatcher` *(1 error trên Python 3.12 do `marshal allow_code=False`)*. |
| [`test_qa_corner_cases.py`](../tests/test_qa_corner_cases.py) | 12 | Bộ regression 103 corner cases QA + 3 test crash `__init__` nhắm trực tiếp vào `Group_01.Solution`. |
