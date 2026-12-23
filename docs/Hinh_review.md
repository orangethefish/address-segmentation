# Báo Cáo Kiểm Chứng Cuối & So Sánh Đối Chiếu (`main` @ `24374af`)

- **Nhánh kiểm chứng:** `main` (`origin/main` @ `24374af` — `fix: stress test the application and fix some small cases`)
- **Môi trường:** Python 3.12.3
- **Phạm vi thay đổi code trong lần review này:** **0 file code bị sửa** (chỉ bổ sung báo cáo `docs/Hinh_review.md` để tracking).
- **Đối tượng nộp bài kiểm chứng:**
  - [Group_01.ipynb](../Group_01/Group_01.ipynb) (`218,472 B`)
  - [Group_01.py](../Group_01/Group_01.py) (`188,925 B`)

---

## 1. Tóm Tắt Thay Đổi Trên `main` So Với `backup/main-b7cddfc`

Từ mốc `b7cddfc` đến `24374af` (`33 files changed, +2953/-677`), `origin/main` gồm các commit chính:

- `1df4e02`: Cập nhật notebook nộp bài `Group_01` và [build_submission.py](../tools/build_submission.py).
- `829740d` (PR #2 `feat/Nhat`):
  - `60b0a19`: Chuẩn hóa hợp đồng trả về `None` nội bộ cho trường thiếu + bọc bảo vệ ngoại lệ trong `process()`; bổ sung `address_segmentation/guess.py` (`enable_guess=True` trong `build_submission.py`); xử lý lỗi Telex stray-tone, accent-guard, containment, no-ward/no-comma.
  - `46737cc`: Hỗ trợ tên viết tắt / không phân biệt hoa thường (`hcm`/`SG`/`HN`/`ĐN`/`TTH`, `đường nvc`, `Phường qnb`, `đường BT Ngô`; `Dinh Cong Trang` -> `Đinh Công Tráng`).
  - `2496e7f`: Cập nhật tài liệu (`README.md`, `docs/code-flow-diagrams.md`, `docs/qa-testing-guide.md`).
- `2db23ee`: Sửa các điểm nghẽn $O(n^2)$ và crash trên `guess.py`, `approximate.py`, `matcher.py`, `normalize.py`, `retrieve.py`, `prepared.py`, `model.py`, bộ test/probe/dictionary; build lại `Group_01`.
- `24374af`: Bổ sung [stress_inputs.py](../tools/stress_inputs.py) & [input-stress.md](input-stress.md), thêm kiểm tra giới hạn `len(item) > self.MAX_INPUT_CHARS` trong `build_submission.py`, gia cố `normalize.py`/`matcher.py`/`approximate.py`/`retrieve.py`/`guess.py`, mở rộng unit tests và build lại `Group_01`.

---

## 2. Kiểm Tra Tuân Thủ Quy Định Của Thầy (Format & Rule-Set Audit)

Đối chiếu với [GettingStarted_v2.ipynb](../teacher-info/GettingStarted_v2.ipynb) và [Quick start_v2.docx](../teacher-info/Quick%20start_v2.docx) — **TẤT CẢ ĐỀU ĐẠT (PASS):**

| Hạng mục kiểm tra | Kết quả trên `24374af` | Trạng thái |
|---|---|---|
| Cấu trúc Notebook | `nbformat=4`, `nbformat_minor=0`, đúng **7 code cell** | PASS |
| Trạng thái Output & Metadata | Cả 7 cell có `outputs == []`, `execution_count is None`, metadata chỉ có `['id']` | PASS |
| Cell 1 | `"TEAM_NAME = 'Group_01'\n"` | PASS |
| Cell 2 & Cell 3 | Chỉ chứa comment stub (không có `drive.mount`, `!pip`, `!gdown`) | PASS |
| Cell 4 (Imports) | Chỉ dùng stdlib, **0 trùng lặp** — 11 câu lệnh / 16 tên (`gc`, `math`, `re`, `unicodedata`, `bisect.{bisect_left,bisect_right}`, `collections.Counter`, `collections.abc.{Iterator,Sequence,Set}`, `dataclasses.{dataclass,replace}`, `difflib.{SequenceMatcher,get_close_matches}`, `itertools.islice`, `typing.Any`) | PASS |
| Cell 5 (Solution) | AST top-level chỉ có `['ClassDef:Solution']`, đúng chữ ký `__init__(self, list_province: list[str], list_ward: list[str], list_street: list[str])` và `process(self, s: str)` | PASS |
| Cell 6 & Cell 7 | **Khớp từng byte (byte-for-byte)** với `GettingStarted_v2.ipynb` (Cell 6: `511 B`, Cell 7: `4,355 B`) | PASS |
| Quét token cấm/nghi vấn (Cells 1–5) | **0 phát hiện** | PASS |
| Tính nhất quán build (`matching_source()`) | `tools.build_submission.matching_source()` khớp từng byte với `.py` (`188,925 B`) và `.ipynb` (`218,472 B`); Cells 1–5 của `.ipynb` khớp từng byte với phần trước `if __name__ == '__main__':` của `.py` (dòng `3003`, `183,148 B`) | PASS |

---

## 3. Kiểm Chứng Độc Lập `.ipynb` vs `.py` Qua Cell 7 Grader

Chạy trong môi trường cô lập `python3 -I -S`, `cwd=/tmp`, `find_spec('address_segmentation') is None` trên 200 mẫu:

- **Độ khớp đầu ra:** **200/200 khớp tuyệt đối**, **0 ngoại lệ**.
- **`Group_01.ipynb`:**
  - Pass 1: `600/600` (`10.0`), `init=51.630 ms`, `avg=0.5674 ms`, `max=3.8336 ms`
  - Pass 2: `init=47.868 ms`, `avg=0.4410 ms`, `max=1.2103 ms`
  - Pass 3: `init=48.143 ms`, `avg=0.5021 ms`, `max=1.8681 ms`
- **`Group_01.py`:**
  - Pass 1: `600/600` (`10.0`), `init=47.466 ms`, `avg=0.3940 ms`, `max=1.0740 ms`
  - Pass 2: `init=37.236 ms`, `avg=0.3975 ms`, `max=0.8995 ms`
  - Pass 3: `init=41.148 ms`, `avg=0.5551 ms`, `max=2.6548 ms`

---

## 4. Kết Quả QA, Unit Test, Probe, Benchmark & Stress Trên `24374af`

Không có bất kỳ sai lệch kết quả chức năng nào (`0 mismatches`) giữa `.ipynb` và `.py` trên toàn bộ bộ kiểm thử.

### 4.1. Unit Tests & QA Functional Suites

- **`unittest`:** **255/255 PASS** (`30.788s`: `231/231` native qua 16 module + `12/12` `test_qa_corner_cases.py` trên `.ipynb` + `12/12` `test_prepared.py`).
- **`qa_release_checker.py` (16 contract checks):** `15 PASS`, `1 SUSPECT/P2` (`INIT06_whitespace_padded_label`), `0/16` mismatch giữa `.ipynb` và `.py`.
- **103 Corner Cases:** **100 PASS**, `2 BUG` (`SL05`, `SL07`), `1 SUSPECT_FAILED` (`MF15`), `0` mismatch.
- **11 Perturbations (600 trường/bộ):**
  - **8/11** đạt `600/600` (`10.00/10`), bao gồm `missing_ward_unlisted_replaced` (`600/600`, `0` hallucination).
  - `alley_12A_plus_street_typo`: `587/600` (`9.78/10`)
  - `telex_terminal_all`: `590/600` (`9.83/10`)
  - `telex_midword_all`: `577/600` (`9.62/10`)
- **`probe_teacher_v2`:** **18,555 / 18,561** (`32/35` kịch bản đạt 100%; còn 2 lỗi mỗi kịch bản ở `folded`, `typos_folded`, `typos_folded_no_comma`), `0` sai khác giữa `.ipynb` và `.py`.
- **`probe_teacher_v2 --boundaries` (10 kịch bản):** **6,021 / 6,021 (100%)**.

### 4.2. Độ Trễ 6 Workload QA (Ngưỡng: `Avg <= 10.0 ms`, `Max <= 100.0 ms` — **6/6 PASS**)

| Workload | `n` | `.ipynb` (`avg / p95 / max`) | `.py` (`avg / p95 / max`) | Đánh giá |
|---|---:|---|---|---|
| `qa_corner_cases` | 103 | `0.785 / 2.087 / 3.099 ms` | `0.892 / 2.207 / 6.658 ms` | PASS |
| `public_perturbed` | 2,200 | `0.815 / 2.248 / 7.965 ms` | `0.917 / 2.692 / 12.259 ms` | PASS |
| `public` | 600 | `0.402 / 0.761 / 2.336 ms` | `0.851 / 2.003 / 6.394 ms` | PASS |
| `scale_23.8k_exact` | 200 | `1.032 / 2.424 / 5.678 ms` | `1.153 / 3.255 / 8.868 ms` | PASS |
| `scale_23.8k_recovery` | 60 | `3.326 / 6.849 / 8.189 ms` | `3.538 / 7.821 / 9.811 ms` | PASS |
| `noisy_long` | 16 | `0.790 / 2.139 / 2.139 ms` | `0.485 / 1.104 / 1.104 ms` | PASS |

### 4.3. `benchmark_solution` (5 passes/workload, `within_limits=True`, `stable=True`, `exc=0`)

| Workload | Điểm | `.ipynb` (`avg / p95 / max`) | `.py` (`avg / p95 / max`) |
|---|---|---|---|
| `public` | `600/600` | `0.331 / 0.583 / 1.481 ms` | `0.366 / 0.669 / 1.630 ms` |
| `scale` | `564/600` | `0.838 / 2.297 / 4.456 ms` | `1.252 / 3.809 / 14.745 ms` |
| `noisy` | `48/48` | `0.519 / 1.021 / 1.323 ms` | `0.550 / 1.090 / 1.729 ms` |

### 4.4. `stress_inputs.py` (PASS — bộ nhớ đỉnh `49.8 KiB` trên cả `.ipynb` và `.py`)

| Nhóm Stress | Kết quả | `.ipynb` (`avg / p95 / max`) | `.py` (`avg / p95 / max`) |
|---|---|---|---|
| `extreme` (`170`) | `35/35` | `0.689 / 2.899 / 2.999 ms` | `0.691 / 3.189 / 3.191 ms` |
| `joined` | `6135/6135` | `0.617 / 1.436 / 11.564 ms` | `0.612 / 1.619 / 4.869 ms` |
| `nfd` | `2045/2045` | `1.143 / 8.407 / 29.610 ms` | `0.590 / 1.295 / 2.723 ms` |
| `repeat` | `50/50` | `0.449 / 1.152 / 1.152 ms` | `0.447 / 1.103 / 1.103 ms` |
| `missing` | `6135/6135` | `0.377 / 1.076 / 11.660 ms` | `0.322 / 0.810 / 2.822 ms` |
| `random` (`1000`) | `—` | `2.000 / 5.236 / 7.205 ms` | `2.828 / 14.776 / 75.404 ms` |

---

## 5. Bảng So Sánh Qua 4 Mốc (`0a73556` -> `c8287af` -> `b7cddfc` -> `24374af`)

| Chỉ số | `0a73556` (Ban đầu) | `c8287af` | `b7cddfc` (Lần trước) | `24374af` (`main` hiện tại) |
|---|---|---|---|---|
| `unittest` | `—` | `204/228` | `222/228` | **`255/255` (100%)** |
| 103 Corner Cases | `24/103` | `81/103` | `97/103` | **`100/103`** |
| `missing_ward_unlisted_replaced` | `515/600` (80 halluc) | `515/600` (80 halluc) | `596/600` (0 halluc) | **`600/600` (0 halluc)** |
| `telex_midword_all` | `114/600` | `123/600` | `521/600` | **`577/600`** |
| `probe_teacher_v2` (35 kịch bản) | `—` | `27/35` | `30/35` | **`32/35` (100%, `18,555/18,561`)** |
| `scale_23.8k_exact` (avg / max) | `47.21 / 148.70 ms` | `10.30 / 68.70 ms` | `0.63 / 2.58 ms` | **`1.03 / 5.68 ms` (PASS)** |
| `scale_23.8k_recovery` (avg / max) | `68.37 / 215.46 ms` | `47.07 / 134.99 ms` | `2.99 / 5.44 ms` | **`3.33 / 8.19 ms` (PASS)** |

---

## 6. Kết Luận

- Phiên bản `main` (`24374af`) tuân thủ đầy đủ định dạng và quy định của thầy trong `GettingStarted_v2.ipynb` và `Quick start_v2.docx`.
- `Group_01.ipynb` và `Group_01.py` đồng bộ tuyệt đối về nội dung nguồn cũng như kết quả đầu ra (`0 mismatches`), chạy độc lập hoàn toàn qua Cell 7 grader (`200/200`).
- Toàn bộ 6 workload QA, `benchmark_solution` và `stress_inputs.py` đều đạt ngưỡng thời gian (`Avg <= 10.0 ms`, `Max <= 100.0 ms`), không còn điểm nghẽn $O(n^2)$ hay hallucination ở case khuyết phường (`600/600`, `0` hallucination).
