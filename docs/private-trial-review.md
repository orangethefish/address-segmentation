# Lần chấm thử v2 · Điều tra, kế hoạch và kết quả sửa

Ngày 22/12/2026 · Nhánh `main` sau khi fetch · Đo thời gian trên CPython 3.12.3

## Kiểm tra bổ sung sau mốc `f7bc876`

Giữ nguyên ba danh sách public. Trên 35 nhóm cũ, **6.187 lượt gọi không có trường nào từ đúng thành sai**. Chín nhóm mới của [probe](../tools/probe_teacher_v2.py) có 1.807 lượt gọi ngoài public gốc. Bản mới khôi phục thêm 1.951 trường và khớp cả ba trường trên 1.807 lượt. Các nhóm dùng lại dòng nguồn, không đại diện cho phân bố private.

| Biến thể | Số địa chỉ đúng trước | Sau |
|---|---:|---:|
| Chỉ thay dấu phẩy đầu bằng `/` | 13/200 | 200/200 |
| Chỉ thay dấu phẩy cuối bằng `/` | 21/200 | 200/200 |
| Tên phường đảo hai chữ, chỉ còn dấu phẩy trước phường | 0/200 | 200/200 |
| Cùng lỗi gõ, chỉ còn dấu phẩy sau phường | 0/200 | 200/200 |
| Viết liền từng tên và bỏ hai dấu phẩy | 0/200 | 200/200 |
| `Số 74/59` dính tên đường | 0/199 | 199/199 |
| `Số 4A Đường` trước tên không dấu, đã loại các tên trùng sau khi bỏ dấu | 1/187 | 187/187 |
| Bỏ khoảng trắng giữa số ngõ, hẻm, kiệt hoặc ngách và tên đường gốc | 0/12 | 12/12 |
| Ghép `Đường` với từng nhãn đường, hai trường còn lại để trống | 408/409 | 409/409 |

**MK13** được phân loại `AMBIGUOUS`. QA vẫn kiểm tra đầu ra `Phạm Viết Chánh` và hai chuỗi rỗng. Đổi cách phân loại và kỳ vọng đã giải quyết mâu thuẫn giữa hai test. Dự đoán MK13 giữ nguyên. Hai lỗi liên từ SL06 và SL07 đã được sửa trong matcher.

### Giới hạn và thời gian

| Bộ đo trên `Solution.process` | Trung bình | Lớn nhất |
|---|---:|---:|
| Public, 5 lượt, CPython 3.12 | 0,83 ms | 6,02 ms |
| Public, 5 lượt, CPython 3.14 | 0,30 ms | 0,81 ms |
| Nhiễu dài tổng hợp của `benchmark_solution`, 5 lượt, CPython 3.12 | 3,69 ms | 12,63 ms |

Mỗi lượt public đúng 600/600 trường. Trong 35 nhóm cũ trên CPython 3.12, trung bình cao nhất của một nhóm là 4,01 ms và lượt gọi chậm nhất là 21,82 ms. Trong chín nhóm mới hai số này là 1,40 ms và 2,14 ms. Số đo cục bộ phụ thuộc máy và tải, chưa đo trên máy chấm private.

- [Suy luận ranh giới](../address_segmentation/approximate.py) xét tối đa 18 từ đầu vào và 15 từ sau số nhà, mỗi tên tối đa 8 từ. Khi đã có một dấu phân cách, giữ nguyên vị trí đó. Với tên viết liền, chỉ dùng tối đa 8 bản ghi cho mỗi khóa để đề xuất ranh giới, bỏ gợi ý nếu còn bản ghi thứ 9. Sau khi chia, tên vẫn qua xác minh và các hạn mức phục hồi cũ.
- [Chuẩn hóa](../address_segmentation/normalize.py) rút gọn các đoạn lặp liên tiếp từ 12 lần, mỗi đoạn tối đa 64 ký tự có dấu phân cách cuối, trên đầu vào từ 512 ký tự. Khoảng trắng bù giữ vị trí gốc. Số bản sao giữ lại đủ cho cửa sổ tên dài nhất và kiểm tra vượt `top_k`.
- Nếu vẫn còn hơn 160 từ, [matcher](../address_segmentation/matcher.py) giữ bước tra tên trên toàn chuỗi, bỏ dò tên viết tắt theo từng từ và phục hồi gần đúng. Trace đánh dấu `input_tokens`. Trên đầu vào quá dài, một tên chỉ có thể khôi phục nhờ các bước này có thể bị bỏ trống.

### Chạy lại

```sh
mkdir -p reports/boundary-review
git show f7bc876:Group_01/Group_01.py > reports/boundary-review/before.py
python3.14 -m tools.build_submission --group Group_01
python3.12 -m tools.probe_teacher_v2 --boundaries --solution reports/boundary-review/before.py --output reports/boundary-review/extra-before.json
python3.12 -m tools.probe_teacher_v2 --boundaries --baseline reports/boundary-review/extra-before.json --output reports/boundary-review/extra-after.json
python3.12 -m tools.benchmark_solution --solution Group_01/Group_01.py --output reports/boundary-review/public.json
python3.12 -m tools.benchmark_solution --solution Group_01/Group_01.py --workload noisy --output reports/boundary-review/noisy.json
```

Bỏ `--boundaries` ở cả hai lệnh so sánh và dùng tên tệp khác để chạy 35 nhóm cũ. Các mục bên dưới ghi lại kết quả ở những mốc trước.

## Cập nhật quy tắc chấm ngày 22/12/2026

**Giảng viên đã bỏ điều kiện đường, phường và tỉnh phải có quan hệ địa lý.** Theo thông báo mới do nhóm chuyển lại, ba trường của cùng một địa chỉ có thể thuộc ba nơi hoàn toàn khác nhau. Thay đổi này nhằm tránh việc sinh trước các biến thể của mọi địa chỉ có thật rồi tra cứu nguyên chuỗi. Thông báo thay thế phần trả lời về quan hệ địa lý trong [Quick start v2](../teacher-info/Quick%20start_v2.docx). Xem thêm [kế hoạch v2](teacher-v2-implementation-plan.md#1-objective-and-agreed-direction).

Khi chấm từng trường, chỉ dùng nội dung chuỗi và danh sách nhãn tương ứng. Không loại ứng viên, cộng điểm hoặc phá hòa dựa vào địa giới hay tần suất đi cùng nhau trong public. Vẫn dùng vị trí trong chuỗi để tránh gán cùng một đoạn cho hai trường. Với `MK13`, biết tên đường cũng không đủ để chọn duy nhất phường và tỉnh.

Nhóm kiểm thử `mixed_fields` giữ nguyên phần đường và số nhà của dòng hiện tại, lấy phần phường từ dòng sau và phần tỉnh từ dòng trước, quay vòng ở hai đầu. Giữ nguyên tiền tố của từng phần và đối chiếu với nhãn của đúng dòng nguồn. Trong 200 chuỗi ghép có 199 bộ ba chưa xuất hiện trong public. Bản mới đạt **600/600 trường** trên nhóm này.

## Phạm vi đã thống nhất

Bộ dữ liệu chấm của giảng viên đã chốt và giữ nguyên giữa các lần chấm. Khi kiểm thử local, giữ nguyên ba danh sách public và chỉ thay đổi chuỗi đầu vào. Dùng public gốc làm chuẩn hồi quy. Các biến thể giúp phát hiện lỗi và đo thời gian. Private chưa công bố nên chưa thể tái hiện điểm private hay khẳng định ba danh sách private giống hệt public.

Loại các thử nghiệm tăng kích thước từ điển, thay danh sách và tạo nhãn hỏng khỏi tiêu chí nộp bài. Kết quả 23.800 đường trong báo cáo QA cũ chỉ có giá trị tham khảo. Hoãn tối ưu riêng cho từ điển lớn.

## Kết quả sau khi sửa

**Giữ 600/600 public trong cả 5 lượt chạy.** Trong [76 ca QA dùng danh sách public](../tools/qa_release_checker.py), số ca đúng toàn bộ địa chỉ tăng từ 17 lên 70. Riêng nhóm `BUG` tăng từ 12/69 lên 65/69, sửa được **53 trong 57 ca từng sai**. Nhóm `SUSPECT` giữ 5/7. Các phép đo này chỉ xác nhận việc sửa trên đầu vào đã biết. Điểm private gần nhất vẫn là **187/300**, cần lần chấm tiếp theo để biết thay đổi thực tế.

[Probe](../tools/probe_teacher_v2.py) đối chiếu bản `2190bdc` với [bản Python mới](../Group_01/Group_01.py) theo nhóm, ID nguồn và tên trường. **Không có trường nào chuyển từ đúng thành sai và không có ngoại lệ** trong 6.187 lượt gọi thuộc 35 nhóm. Bảng dưới chọn các nhóm tiêu biểu và tính điểm theo trường.

| Chuỗi đầu vào | Trước | Sau |
|---|---:|---:|
| Public gốc | 600/600 | 600/600 |
| Ghép đường, phường, tỉnh từ ba dòng khác nhau | 600/600 | 600/600 |
| Bỏ dấu phẩy trên địa chỉ gốc | 587/600 | 591/600 |
| Dùng `/` ngăn các trường | 121/600 | 600/600 |
| Số nhà `74/59` và `/` ngăn trường | 86/597 | 597/597 |
| Số nhà dính liền tên đường | 395/597 | 597/597 |
| Không tiền tố hành chính, không dấu phẩy, chỉ sai đường | 359/594 | 594/594 |
| Cùng mẫu, chỉ sai phường | 378/600 | 600/600 |
| Cùng mẫu, chỉ sai tỉnh | 381/600 | 600/600 |
| Cùng mẫu, đảo chữ trong mỗi tên khi có thể | 4/600 | 600/600 |
| Thêm bước bỏ dấu tiếng Việt vào dòng trên | 4/600 | 594/600 |
| Giữ tiền tố ngõ/hẻm gốc và đảo chữ trong tên đường | 76/90 | 90/90 |
| Mất chữ Đ đầu tên đường | 61/66 | 66/66 |
| Viết liền từng tên | 564/600 | 600/600 |
| Telex cả địa chỉ gốc | 242/600 | 573/600 |
| Chủ động bỏ phường | 593/600 | 593/600 |

### Thay đổi chính

- [Tách trường](../address_segmentation/approximate.py) khi mất cả hai dấu phẩy bằng cách thử chia phần tên thành ba đoạn thuộc ba trường khác nhau. Chỉ xét phần tên dài 5–15 từ, mỗi đoạn tối đa 8 từ. Ưu tiên khớp nguyên cụm sau khi bỏ dấu, dùng chỉ mục che một từ để tìm các ranh giới còn khả thi. Khi nhiều cách cắt tốt nhất cùng điểm, giữ chuỗi cũ. Sau khi tách, từng tên vẫn phải qua kiểm tra riêng. Các mốc thay thế khoảng trắng trên bản sao giữ đúng vị trí trong chuỗi gốc.
- [Nhận diện số nhà và dấu phân cách](../address_segmentation/normalize.py), [tra cứu tiền tố](../address_segmentation/retrieve.py) và xử lý hậu tố rời như `74/59 B`. Phân biệt dấu gạch trong số nhà với dấu ngăn trường. Chỉ mở rộng `Đ.` ở giữa tên khi cả nhãn sau khi mở rộng có trong danh sách. Với tên đường kết thúc bằng số, chỉ bỏ qua cụm 5–6 chữ số rời ngay trước dấu phẩy khi có tiền tố đường và tên nhiều từ khớp nguyên văn.
- Giữ cả vị trí lẫn cách viết cụm số khi tìm gần đúng. Cho phép một lỗi ở phần chữ của tên có số. Dùng khoảng cách có dấu để phân biệt `Đinh Công Tráng` với `Đinh Cõng Tráng`. Với tên tỉnh ngắn như `Huế`, yêu cầu thêm dấu hiệu về trường và chỉ phục hồi lỗi đảo chữ khi tìm gần đúng.
- [Xử lý Telex/VNI](../address_segmentation/typing.py), tên viết liền và một số tiền tố gõ dính. [Gộp các lần lặp](../address_segmentation/select.py) của cùng nhãn khi toàn chuỗi đã được nhận diện và lựa chọn tốt nhất không xung đột với trường khác. Không tăng giới hạn số đoạn, số ứng viên, số lượt đọc chỉ mục hay số lần xác minh.
- Đồng bộ chỉ mục với [bộ biên dịch từ điển](../tools/compile_dictionary.py) và [bộ đọc](../address_segmentation/prepared.py). Đã xuất lại [notebook](../Group_01/Group_01.ipynb) và file Python bằng công cụ của dự án. Giữ nguyên mã hai cell chấm.

### NM03 · Khôi phục số 0 ở đầu mã đường

`Số 461 ĐCD 5, Phường Mường Lay, Tỉnh Điện Biên` hiện trả đúng `ĐCD 05`, `Mường Lay`, `Điện Biên`. Đây là ca duy nhất thay đổi dự đoán trong 76 ca QA so với bản ngay trước khi sửa NM03. Điểm tăng từ 69 lên 70 ca đúng. 35 nhóm probe không chứa NM03 nên được đối chiếu riêng.

- [Catalog](../address_segmentation/catalog.py) lập chỉ mục khi khởi tạo cho mã đường có phần chữ viết hoa từ hai ký tự và một cụm số bắt đầu bằng 0. Hai ánh xạ trên danh sách public là `ĐCD 5` → `ĐCD 05` và `ĐX 49` → `ĐX - 049`. Nếu có nhãn nguyên văn hoặc nhiều cách thêm số 0, bỏ ánh xạ.
- [Bước tra cứu](../address_segmentation/retrieve.py) yêu cầu khớp phần chữ sau khi chuẩn hóa hoa thường và Đ/D. Giá trị số phải giữ nguyên. Không áp dụng cho số nhà, ngày tháng hay tên đường bất kỳ. Các đối chứng `ĐCD 50`, `ĐCD 5/2`, `ĐCD 5-2`, `Phường ĐCD 5` đều không sinh ứng viên đường.
- [Test hồi quy](../tests/test_input_recovery.py) kiểm tra thêm `ĐCD 5, Phường Cẩm Lệ, TP Hà Nội`. Kết quả đường vẫn là `ĐCD 05` dù hai trường đi kèm thay đổi.

### Những lỗi và giới hạn còn lại

- `MF01`, `MF08` vẫn gán nhầm tên gần giống cho phường ngoài danh sách, chẳng hạn `Tân Định` thành `Tân Ninh`. `MF02` và `MF15` là hai ca nghi vấn về tên ngoài danh sách và tên người nhận. Chưa có bằng chứng về cách chấm các trường này trong private.
- `MK13` có nhiều cách hiểu từ chữ viết tắt. `PC L` phù hợp với Cẩm Lệ, Chí Linh và Cửa Lò. `TPD N` phù hợp với Đà Nẵng và Đồng Nai. Giữ trống hai trường vì ba danh sách phẳng không đủ để chọn. Không dùng bộ ba đáp án public để quyết định.
- `DL11` chứa chữ Cyrillic trông giống chữ Latin.Chưa chuyển đổi ký tự khác bảng chữ cái.
- Trong nhóm Telex gốc còn mất 27 trường, chủ yếu khi viết dính tiền tố với tên hoặc cùng lúc mất chữ Đ. Khi bỏ dấu phẩy ở địa chỉ gốc còn 9 trường sai. Nên ưu tiên các đầu vào kết hợp nhiều lỗi này nếu có thêm phản hồi từ giảng viên.

## Phân tích lần chấm thử trước khi sửa

**Có những lỗi QA tái hiện được với ba danh sách public.** Trong 77 ca gắn nhãn `BUG` bị sai, 57 dùng nguyên từ điển public, 20 dùng từ điển tự dựng. Trong 57 ca đó, 20 có cả ba nhãn kỳ vọng trùng một bộ ba trong public. Theo quy tắc mới, việc trùng bộ ba không còn là tiêu chí ước lượng khả năng gặp trong private.

| Bộ chấm của giảng viên | Đúng theo trường | Trung bình | Lớn nhất |
|---|---:|---:|---:|
| Public | 600/600 | 0,9 ms | 1,8 ms |
| Private | 187/300 (62,33%) | 1,4 ms | 2,3 ms |
| Giới hạn dự án theo [quy định ghi lại từ slide](address-segmentation-plan.md#2-requirements-and-evaluation-rules) | | ≤10 ms | ≤100 ms |

Theo [notebook v2](../teacher-info/GettingStarted_v2.ipynb), 300 trường tương ứng 100 địa chỉ. **Sai 113 trường nên có ít nhất 38 địa chỉ sai, ít nhất 13 lỗi nằm ở phường hoặc tỉnh và ít nhất 7 địa chỉ sai từ hai trường trở lên.** Ngay cả khi sai toàn bộ tên đường thì vẫn còn ít nhất 13 lỗi khác. Không thể suy ra trường nào sai nhiều nhất, tần suất từng mẫu hay điểm sau sửa từ số tổng. Thời gian thầy báo nằm trong giới hạn. Không có bằng chứng bị trừ điểm vì thời gian. Vòng chấm chỉ ghi thời gian với lời gọi trả về thành công, nên số đo cũng không loại trừ ngoại lệ riêng lẻ.

### Mốc code đã kiểm tra

- `2964950` là mốc đối chiếu của cả local và `origin/main`. Commit thêm [báo cáo QA](qa-pre-release-discussion.md), [checker](../tools/qa_release_checker.py) và [test](../tests/test_qa_corner_cases.py). Báo cáo đo trên `0a73556` của nhánh khác.
- `2190bdc` là commit gần nhất đổi matcher và cả hai file nộp. [select.py](../address_segmentation/select.py) ưu tiên nhãn nguyên văn như `Phố Hòa Bình` khi cách hiểu theo tiền tố của `Đường Hòa Bình` chiếm cùng đoạn, cùng trường và cũng khớp chính xác. Thay đổi này không xử lý hai nhãn gần đúng khác dấu. Bản đối chiếu cũng đã có các thay đổi về tìm ứng viên và chia ngân sách sau mốc QA.
- Đã chạy lại trực tiếp `Group_01.py` tại mốc đối chiếu, SHA-256 `b7c70ebfebc3d8126ab76508c4a6abcb5af561ac57d7890c36dc3b255345a7d5`. Checker cho 24/103 ca đạt, 77 `BUG`, 2 `SUSPECT_FAILED`. Bốn lỗi khởi tạo là kiểm tra hợp đồng riêng, trong đó ba có mặt trong unittest. Lúc đó, suite QA báo 77 subtest fail và 3 lỗi khởi tạo. Các số này được ghi trước khi sửa.

## Rủi ro nào đáng sửa trước?

[Hướng dẫn v2](../teacher-info/Quick%20start_v2.docx) cho biết số nhà được sinh thêm. Điều kiện địa lý trong tài liệu này đã được giảng viên bỏ. Public có 200/200 dòng đủ ba trường, đều có hai dấu phẩy, dài nhất 72 ký tự. Có 30 dòng bắt đầu bằng Ngõ, Ngách, Hẻm hoặc Kiệt, 32 tên đường có chữ số và 43 dòng có ít nhất một tiền tố hành chính dính trực tiếp vào tên. 32 địa chỉ chứa `/`, tất cả dấu này đều nằm giữa các chữ số. Các số thứ tự trong tài liệu tính từ 1.

[Probe mới](../tools/probe_teacher_v2.py) dùng cùng ba danh sách 409 đường, 125 phường, 32 tỉnh và giữ bộ ba nhãn gốc, trừ hai nhóm chủ động bỏ phường hoặc ghép trường từ các dòng khác nhau. Những biến thể có thể mất thông tin hoặc trở nên mơ hồ. Bảng đo khả năng khôi phục nhãn nguồn, không phải ước lượng phân bố private. Các nhóm tái sử dụng cùng dòng, không cộng điểm giữa các nhóm.

| Nhóm QA | Bằng chứng và kết quả trước khi sửa | Quyết định |
|---|---|---|
| 3, 7 · Mất Đ và tên có số | Public 108, 145, 158, 177, 197 đã mất Đ. Áp dụng cùng cách viết cho cả 22 dòng có tên đường bắt đầu bằng Đ, đường đúng 17/22 so với 22/22 đối chứng. Sai đúng ba tên có số và hai tên gần dấu. `12A Số 8` cùng sáu ca tương tự cũng mất đường. | Ưu tiên cao. Giữ nguyên số, chỉ sửa phần chữ khi có đủ bằng chứng. |
| 4 · Tiền tố ngõ và số nhà | Đảo cặp chữ cuối có thể đảo của tên đường, giữ tiền tố gốc, đường đúng 16/30. Cùng 198 tên bị đảo, đặt sau `12A` đúng 154, sau `Ngõ 12A` hoặc `74/59 B` chỉ đúng 1. Public 126 có `74/59 B Đường Âu Cơ`. | Ưu tiên cao. Cần phân biệt tiền tố ngoài tên và từ thuộc nhãn chuẩn. |
| 5 · Phường, tỉnh và tiền tố | Đảo chữ riêng ở phường đúng 194/200 phường, tỉnh đúng 193/200 tỉnh. Năm phường có số, một `Phố Hiến` và bảy lượt `Huế` bị mất. Với 65 dòng có `Thành phố`, cả `Thànhphố…` và `T.P. …` đều đúng 0/65 tỉnh. | Sửa cả ba trường. Public có `Thành phốHà Nội`, chưa thấy hai cách viết thử thêm. |
| 3, 6 · Biên từ | Dính số nhà `74/59` vào đầu tên làm kết quả đường từ 199/199 xuống 0/199. Thay `, ` bằng ` - ` đạt 587/600 trường, bằng `/` chỉ 121/600. Bỏ dấu phẩy đạt 587/600. | Tác động lớn nếu xuất hiện. Chưa thấy dạng dính số nhà vào tên hoặc dùng `/` ngăn trường ở public. |
| 8 · Gõ tiếng Việt | Bỏ dấu và chuyển thường đạt 594/600. Viết liền từng tên trong mẫu `123 đường, phường, tỉnh` đạt 564/600. Telex riêng tên đạt 557/600, Telex cả địa chỉ gốc gồm tiền tố đạt 242/600. | Ưu tiên nhận diện tiền tố và tên ngắn trước khi mở rộng bộ gõ. Hai mẫu Telex có cấu trúc khác nhau. |
| 2 · Khuyết trường | Bỏ đúng thành phần giữa và giả sử nhãn thiếu là chuỗi rỗng đạt 593/600. Bốn tên đường đồng âm với phường và ba lượt `Lào Cai` mất do hòa điểm. | Giữ cơ chế từ chối khi mơ hồ. Chưa có bằng chứng về quy ước nhãn thiếu của private. |
| 1 · Khởi tạo | Notebook dùng `.strip().splitlines()`, loại dòng trống đầu file. Đọc file văn bản không sinh phần tử Python `None`. Dòng trống giữa file và nhãn chỉ có dấu câu vẫn có thể làm hỏng khởi tạo. | Cả hai bộ chấm đã qua bước khởi tạo. Bỏ qua các ca buộc thay đổi danh sách đầu vào. |
| 9, 10 · Ghi chú, hòa điểm, vượt ngân sách | Ghi chú có địa danh thứ hai có thể chiếm trường. Các ca lặp chín tỉnh, 128 mảnh rác và từ điển dựng cho fast path chưa có đối chứng public. | Chỉ thử biến thể của chuỗi địa chỉ trên danh sách gốc. Chưa có lý do tăng `top_k`, số đoạn hoặc số ứng viên. |

### Những điểm cần đọc lại trong báo cáo QA cũ

- `drop_component` xóa mọi phần chứa tên phường, kể cả đường hoặc tỉnh trùng tên. Sáu dòng public có lặp tên phường. Xóa theo vị trí cho 593/600 thay vì 588/600. Thay phường bằng một tên ngoài danh sách còn đòi hỏi xác định cách giảng viên chấm nhãn ngoài danh sách.
- Điểm 353/600 trộn hai loại phân cách khác nhau. Với Telex cuối âm, checker cũ tách theo khoảng trắng nên có thể gắn phím dấu sau dấu phẩy. Probe mới mã hóa từng chuỗi chữ, giữ dấu câu ở ngoài.

## Thử nghiệm trước khi sửa trên từ điển cố định

Trước khi bổ sung `mixed_fields`, probe có 34 nhóm với 5.987 lượt gọi. Các dòng dưới dùng cùng dạng `123 <đường> <phường> <tỉnh>` không có tiền tố hành chính. Mỗi lỗi gõ đảo một cặp chữ cái liền kề trong tên. Hai tên đường không có cặp phù hợp nên nhóm chỉ sửa đường có 198 dòng.

| Biến thể | Đường đúng | Phường đúng | Tỉnh đúng | Tổng trường đúng |
|---|---:|---:|---:|---:|
| Có dấu phẩy, tên gốc | 200 | 200 | 200 | 600/600 |
| Bỏ dấu phẩy, tên gốc | 190 | 195 | 191 | 576/600 |
| Bỏ dấu phẩy, chỉ sai đường | 2 | 170 | 187 | 359/594 |
| Bỏ dấu phẩy, chỉ sai phường | 185 | 0 | 193 | 378/600 |
| Bỏ dấu phẩy, chỉ sai tỉnh | 190 | 191 | 0 | 381/600 |
| Có dấu phẩy, đảo chữ ở mỗi tên khi có thể | 155 | 194 | 193 | 542/600 |
| Bỏ dấu phẩy, cùng lỗi gõ như dòng trên | 4 | 0 | 0 | 4/600 |

Đối chiếu theo ID với mẫu bỏ dấu phẩy giữ tên gốc, khi chỉ sửa đường có thêm 29 trường phường hoặc tỉnh từ đúng thành sai và 4 trường đổi theo chiều ngược lại. Hai lượt thử thêm với chữ thường không dấu ở hai dòng cuối vẫn đạt lần lượt 542/600 và 4/600. Một nhóm khác giữ nguyên số nhà `74/59` nhưng dùng thêm `/` giữa các trường, giảm từ 597/597 xuống 86/597.

Trace của `123 Phạm Viết Cháhn, Cẩm ệL, Đà Nẵgn` cho ba đoạn cần phục hồi và ba lượt xác minh. Bỏ hai dấu phẩy khiến [extract_spans](../address_segmentation/approximate.py) tạo một đoạn dài, không có ứng viên nào được xác minh và ngân sách vẫn còn. Đây là điểm yếu khi thiếu ranh giới giữa các trường. Cả 200 dòng public đều có dấu phẩy, nên chưa thể gán lỗi này cho private dù một số tỷ lệ đúng gần điểm lần chấm thử.

## Nguyên nhân và kế hoạch đã triển khai

1. **Cô lập từng trường khi thiếu dấu phân cách.** Ưu tiên trường hợp một tên bị lỗi và hai tên còn lại khớp rõ. Dùng vị trí các tên khớp làm mốc, thử phục hồi phần còn lại theo trường còn thiếu. Khi còn nhiều cách chia, chỉ xét một số đoạn phù hợp độ dài tên trong danh sách, giữ cách đọc gốc và giới hạn tìm kiếm hiện tại. Kiểm tra riêng địa danh trùng tên, số nhà có dấu gạch chéo, thứ tự đảo và trường khuyết để tránh gán nhầm. Đo số trường được sửa và số trường từ đúng thành sai theo cùng ID.
2. **Sửa biên số nhà và chữ Đ.** Trong [normalize.py](../address_segmentation/normalize.py), [retrieve.py](../address_segmentation/retrieve.py) và [extract_spans](../address_segmentation/approximate.py), thêm một cách tách có điều kiện cho số nhà có chữ, hậu tố tách rời và tiền tố ngõ kèm số. Giữ cách đọc gốc cho `Ngõ Hợp Nhất`, `B5`, `D3-5E`, `3/2`, `53/2`, `Số 2`. Trước khi bỏ một chữ rời như `C`, thử tra nguyên văn tên sau số nhà với Đ được khôi phục. Chỉ nhận nếu duy nhất và không lấn khớp nguyên văn. Thử riêng bước tra này khôi phục 22/22, gồm `ĐC 10` và cặp `Đinh Công Tráng` / `Đinh Cõng Tráng`. Bỏ chữ rời trước làm hỏng `123 C 10`.
3. **Sửa tìm gần đúng cho trường có số, tiền tố nhúng và tên ngắn.** [ApproximateIndex](../address_segmentation/approximate.py) và [bộ lọc truy vấn](../address_segmentation/approximate.py) đều loại tên có số. Trace của `ồng Bài 3` có 0 lần duyệt ứng viên. Hai tên `inh Công Tráng` và `inh Cõng Tráng` lại cùng 40 điểm sau bỏ dấu. Lập chỉ mục phụ theo trường và cụm số nguyên văn, chỉ cho một lỗi phần chữ với bằng chứng đủ mạnh. Giữ nguyên số khi tìm gần đúng. Riêng mã đường thiếu số 0 được xử lý qua chỉ mục NM03. Với từ giống tiền tố nằm trong tên, thử thêm một đoạn nguyên vẹn trong cùng trường. Trace cắt `An Dương Vươgn` thành `an` và `vuogn`, còn `P.Phố Hinế` chỉ giữ `hine` ở trường đường. Trong thử nghiệm bỏ tiền tố ngõ trước số, 16/30 đường tăng lên 28/30, hai ca còn lại cùng là `An Dương Vương`. Với `Huế` ngắn hơn ngưỡng 5, chỉ mở tra cứu hẹp khi có dấu hiệu tỉnh rõ và duy nhất.
4. **Bổ sung biến thể tiền tố và dấu phân cách.** [joined_markers](../address_segmentation/retrieve.py) yêu cầu `Thành` là token riêng, còn `T.P.` tách thành `T` và `P`. Thêm cách đọc có kiểm tra loại trường và tên theo sau. Dùng nhất quán biên thành phần ở tra chính xác, viết tắt và gần đúng. Thử tách `/` giữa các tên khi có bằng chứng hai phía, bảo vệ số nhà, ngày tháng và nhãn nguyên văn. Không thay toàn bộ dấu gạch trong dữ liệu. Sau đó đo riêng phần tiền tố Telex, viết tắt chữ số, ghi chú và nhãn ngoài từ điển. Không suy diễn địa giới từ các bộ ba public.
5. **Kiểm tra hồi quy và đóng gói.** Mỗi nhóm sửa cần đối chứng dương và âm, so diff từng trường theo ID, giữ các trường độc lập đúng, không đoán khi thật sự hòa. Chạy lại public và các biến thể đầu vào với cùng danh sách gốc. Sửa nguồn trong `address_segmentation/`, xuất lại cả hai file bằng `tools.build_submission`, kiểm tra đồng nhất notebook/Python và chấm lại bản xuất. Không sửa hai cell chấm.

## Ngân sách thời gian và kiểm tra bản xuất

Đo bằng `perf_counter_ns` quanh `Solution.process`, kể cả lần gọi đầu, ngoài khởi tạo. Mỗi lượt public dùng một đối tượng `Solution` cho 200 địa chỉ. Mỗi nhóm biến thể dùng một đối tượng với cùng ba danh sách. Máy local chạy CPython 3.12.3. Các giá trị hiển thị đã làm tròn, công cụ kiểm tra giới hạn theo nano giây.

| Lần chạy | Trung bình | Lớn nhất |
|---|---:|---:|
| Public trước sửa, một lượt trong probe | 1,328 ms | 4,072 ms |
| Public sau sửa, một lượt trong probe | 1,364 ms | 2,701 ms |
| Public sau sửa, 5 lượt benchmark | 1,367 ms | 6,660 ms |
| 35 nhóm trước sửa, lấy trung bình nhóm cao nhất và max toàn bộ | 2,648 ms | 11,677 ms |
| 35 nhóm sau sửa, lấy trung bình nhóm cao nhất và max toàn bộ | 3,338 ms | 19,462 ms |
| Giới hạn | 10 ms | 100 ms |

Cả 5 lượt public cho cùng dự đoán. SHA-256 của file Python sau sửa là `45ae461688404853576345d4898585e6b79f33b3e064f0ad5f4f13c8fec44e84`. Thời gian phụ thuộc máy chạy và tải hệ thống. Số đo local cho thấy còn dư thời gian trên các chuỗi đã thử. Chưa đo được trên máy chấm với private.

Đã kiểm tra bản xuất lại trong thư mục tạm trùng từng byte với cả hai file nộp. Trên CPython 3.14, 219 test đạt khi loại suite QA tổng hợp và `test_scale_fuzzy_recovery`. Các ca QA có `dict_key == "public"` được đối chiếu riêng ở đầu tài liệu. Trên CPython 3.12.3, 7 test tích hợp v2 và 10 test hồi quy đầu vào đều đạt. Không chạy lại stress test thay đổi từ điển.

## Tái hiện trên bản nộp

Chạy từ thư mục gốc. Probe so sánh mã băm của nguồn và từng nhóm đầu vào, ghi trường được sửa và trường bị mất theo ID vào `changes`. Khi dùng `--baseline`, công cụ trả mã lỗi nếu phát sinh trường từ đúng thành sai. Điểm public, ngoại lệ và giới hạn thời gian luôn được kiểm tra.

```sh
mkdir -p reports/private-review
git show 2190bdc:Group_01/Group_01.py > reports/private-review/before.py
python3.14 -m tools.build_submission --group Group_01
python3.12 -m tools.probe_teacher_v2 --solution reports/private-review/before.py --output reports/private-review/before.json
python3.12 -m tools.probe_teacher_v2 --baseline reports/private-review/before.json --output reports/private-review/after.json
python3.12 -m tools.benchmark_solution --solution Group_01/Group_01.py --passes 5 --output reports/private-review/bench-after.json
python3.12 -m unittest discover -s tests -p 'test_probe_teacher_v2.py' -v
python3.12 -m unittest discover -s tests -p 'test_input_recovery.py' -v
python3.12 -m unittest discover -s tests -p 'test_teacher_v2.py' -v
```

Để đối chiếu riêng các ca QA giữ nguyên danh sách public, chạy tiếp trong cùng thư mục.

```sh
python3.12 - <<'PY'
from collections import Counter
from runpy import run_path
from tools.qa_release_checker import build_corner_cases, load_public_inventories

lists, rows = load_public_inventories()
old, new = [run_path(path)["Solution"](lists["province"], lists["ward"], lists["street"])
            for path in ("reports/private-review/before.py", "Group_01/Group_01.py")]
results = [(c, old.process(c.address) == c.expected, new.process(c.address) == c.expected)
           for c in build_corner_cases() if c.dict_key == "public"]
print(Counter((c.kind, before, after) for c, before, after in results))
print(Counter((c.kind, before, after) for c, before, after in results
              if any(c.expected == row["result"] for row in rows)))
print([c.case_id for c, before, after in results if not after])
PY
```
