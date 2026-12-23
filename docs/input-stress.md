# Kiểm tra đầu vào và thời gian của Solution v2

Đo cục bộ ngày 23/12/2026 trên CPython 3.12.3. Đồng hồ chỉ bao quanh
`Solution.process`, tính cả lần gọi đầu. Ngưỡng của repo là trung bình
≤ 10 ms và từng lần ≤ 100 ms. Kết quả dưới đây phụ thuộc máy và tải lúc chạy.

| Bộ thử | Lượt gọi tính giờ | Trung bình (ms) | Lớn nhất (ms) | Kiểm tra |
|---|---:|---:|---:|---|
| Public, 5 lượt | 1.000 | 0,96 | 2,07 | Đúng 600/600 trường mỗi lượt |
| Nhiễu dài có sẵn, 5 lượt | 80 | 1,54 | 3,59 | Đúng 48/48 trường mỗi lượt |
| Từ điển tổng hợp 23.800 đường, 340 phường, 34 tỉnh, 2 lượt | 400 | 2,63 | 7,48 | Đúng 564/600 trường mỗi lượt, giữ nguyên dự đoán cũ |
| Đầu vào cực đoan, 34 chuỗi × 5 | 170 | 1,64 | 7,04 | Đúng 35/35 lượt có nhãn ở hai đầu |
| Tiền tố viết dính, 3 kiểu × 2.045 tổ hợp | 6.135 | 1,48 | 4,21 | Đúng cả ba trường ở tất cả các lượt |
| Viết dính, dấu Unicode tách rời (NFD) | 2.045 | 2,06 | 5,31 | Đúng 2.045/2.045 địa chỉ |
| Hai trường trùng tên, có hai vị trí riêng | 50 | 1,34 | 2,55 | Đúng 50/50 địa chỉ |
| Lần lượt bỏ đường, phường hoặc tỉnh | 6.135 | 1,02 | 3,43 | Đúng 6.135/6.135 địa chỉ |
| Chuỗi ngẫu nhiên, seed 88 | 10.000 | 5,23 | 70,75 | Đúng cấu trúc và thuộc từ điển hoặc null, không chấm độ chính xác |

Sáu nhóm cuối dùng [stress_inputs](../tools/stress_inputs.py). Nhóm NFD,
trùng tên và thiếu trường đo trên bản Python, ba nhóm còn lại đo trên notebook.
Mỗi chuỗi còn được gọi trực tiếp qua matcher ngoài phần đo giờ để phát hiện
exception mà `process` có thể đã bắt. Không gặp exception hoặc kết quả khác
nhau giữa hai lần gọi. Đo riêng bằng `tracemalloc`, đỉnh cấp phát Python
cho lô cực đoan là 49,8 KiB khi chuỗi và chỉ mục đã có sẵn. Đỉnh khi khởi
tạo trên public là 2,07 MiB và trên bộ tổng hợp là 120,05 MiB. Các số này
không bao gồm toàn bộ RAM của tiến trình, notebook hoặc dữ liệu của trình chấm.

## Lỗi đã tái hiện

- Bản `2db23ee` mất khoảng 466 ms cho `"x/2" * 5000`, 202 ms cho một chữ
  kèm 16.000 dấu Unicode cần sắp xếp lại, 270 ms cho 1.500 lần ghi Lê Duẩn
  kèm số khác nhau. Giới hạn số từ cũ được áp dụng sau chuẩn hóa và vẫn cho
  phép bước đoán tên chạy trên toàn văn bản.
- Với 800 tên đường cùng viết tắt NTT, `Đường NTT, Phường Bồ Đề, Tỉnh Hải Dương`
  mất khoảng 133 ms do so sánh từng cặp ứng viên cùng vị trí. Sau khi giới hạn
  nhóm ứng viên, vẫn lấy được phường và tỉnh trong khoảng 2–3 ms.
- Khi ba danh sách được xáo độc lập, bản cũ sai 133 địa chỉ có `Phường` và
  `Tỉnh` viết dính, 177 địa chỉ có `P.` và `TP.` viết dính, 133 địa chỉ có
  `Phuong` và `Tinh` viết dính. Tách ngay tại tiền tố giữ được cả mã như
  `D3-5E` và tên dài như `Quy Nhơn Tây`. Không dùng quan hệ địa lý.
- Với `461 ại lộ Bình Dương, TPHồ Chí Minh`, lần dò lại từng dùng phần
  `Bình Dương` trong tên đường làm phường. Giờ chỉ điền phường khi có đoạn
  chữ riêng. Ba bộ probe cũ gồm 20.058 lượt kể cả các dòng public lặp lại,
  có thêm một trường đúng và không mất trường đúng nào. Sáu trường sai còn
  lại là các biến thể mất dấu của hai cặp Trần/Trấn Hưng Đạo và Đinh
  Công/Cõng Tráng. Không có dữ kiện để phân biệt hai nhãn trong mỗi cặp.
- Bộ QA khớp 94/96 ca thuộc hai nhóm `BUG` và `AMBIGUOUS`. Năm ca từng sai
  nay khớp đáp án, gồm hai phường ngoài danh sách, chỉ dẫn gần một địa danh,
  ký tự Cyrillic lẫn trong chữ viết tắt và thành phố cũ đứng trước tỉnh.
  Hai ca còn khác kỳ vọng là `SL05` (An Bình Đống) và `SL07` (giao lộ có hai
  đường). Bộ unit test vẫn ghi nhận riêng hai ca này.

## Đánh đổi để giới hạn chi phí

- Trên 769 ký tự, chỉ xét tối đa 384 ký tự mỗi đầu, bỏ phần từ bị cắt và
  ngăn hai đoạn ghép thành tên giả. Dòng từ điển dài hơn 769 ký tự bị bỏ
  qua trong bản nộp. Trên 60 từ sau khi xử lý lặp, giữ 30 từ mỗi đầu.
  Tên nằm giữa có thể bị mất. Vị trí trong trace vẫn tham chiếu chuỗi gốc.
- Khi cắt chuỗi, khi còn trên 40 từ hoặc có từ dài hơn 96 ký tự, giữ các
  phép tra trực tiếp và bỏ phục hồi gần đúng cùng bước đoán cuối. Dò lại
  sau khi bỏ dấu phẩy chỉ chạy khi còn ngân sách và có tối đa 24 từ.
- Bỏ cả nhóm tra cứu có trên 32 ứng viên cùng khóa trước khi so sánh từng
  cặp. Dừng dò gần đúng khi danh sách vượt hạn mức của đoạn. Bước đoán
  giới hạn 3.000 lượt lọc và 64 phép tính tương đồng đầy đủ khi xếp hạng
  tên, bỏ xếp hạng nếu có hơn 6 đoạn chưa giải thích. Có thể bỏ sót tên
  viết tắt hoặc lỗi gõ hiếm trên từ điển nhiều nhãn gần nhau.
- Đây là các giới hạn công việc. Dung lượng chỉ mục vẫn phụ thuộc từ điển,
  thời gian thực tế còn phụ thuộc tải máy. Chưa đo trên máy chấm private.

## Chạy lại từ thư mục gốc

```sh
python3.14 -m tools.build_submission --group Group_01
python3.12 -m unittest discover -s tests
python3.12 -m tools.stress_inputs --solution Group_01/Group_01.py --fuzz 10000
python3.12 -m tools.stress_inputs --solution Group_01/Group_01.ipynb --fuzz 10000
python3.12 -m tools.probe_teacher_v2 --output reports/robustness/default.json
python3.12 -m tools.probe_teacher_v2 --boundaries --output reports/robustness/bnd.json
python3.12 -m tools.probe_teacher_v2 --recombined --output reports/robustness/final.json
python3.12 -m tools.benchmark_solution --solution Group_01/Group_01.ipynb --output reports/robustness/public.json
python3.12 -m tools.benchmark_solution --solution Group_01/Group_01.py --workload noisy --output reports/robustness/noisy.json
python3.12 -m tools.benchmark_solution --solution Group_01/Group_01.py --workload scale --passes 2 --output reports/robustness/scale.json
```
