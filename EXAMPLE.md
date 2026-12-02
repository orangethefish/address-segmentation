# Ví dụ Minh họa Pipeline `Group_01.ipynb`

Tài liệu này dùng **một ví dụ đơn giản, trực quan** để minh họa toàn bộ đường đi của dữ liệu qua các công đoạn trong [`Group_01/Group_01.ipynb`](Group_01/Group_01.ipynb) (tương ứng mã nguồn [`Group_01/Group_01.py`](Group_01/Group_01.py)).

Ở mỗi công đoạn, phần **Công dụng** được viết ngắn gọn, phi kỹ thuật để người không có nền tảng Toán/Khoa học máy tính vẫn nắm được bức tranh tổng thể. Nếu muốn xem chi tiết công thức toán học và thuật toán, xem thêm [`PIPELINE.md`](PIPELINE.md).

---

## Bài toán & Dữ liệu đầu vào

Giả sử hệ thống được nạp một **từ điển nhỏ** gồm 3 danh sách:

```python
list_province = ["Thành phố Hồ Chí Minh", "Thành phố Hà Nội"]
list_ward     = ["Phường Bến Thành", "Phường An Phú"]
list_street   = ["Nam Kỳ Khởi Nghĩa", "3/2"]
```

Và người dùng nhập một chuỗi **địa chỉ thực tế bị thiếu dấu, sai chính tả và viết tắt dính chữ**:

```text
"56/33 Nam Ky Khoi Nghai, P. BenThanh, TPHCM"
```

Chuỗi này cố tình gài 4 tình huống phổ biến ngoài đời thực:
1. `56/33`: số nhà có dấu gạch chéo (dễ bị nhầm với đường `"3/2"` nếu xử lý ẩu).
2. `Nam Ky Khoi Nghai`: không dấu + gõ nhầm thứ tự hai chữ cái (`ia` → `ai`).
3. `P. BenThanh`: viết tắt chữ `"Phường"` thành `"P."`, tên phường viết dính không có dấu cách.
4. `TPHCM`: viết dính `"TP"` với chữ viết tắt `"HCM"`.

---

## Theo dõi từng Công đoạn trong Pipeline

### Stage 0: Khởi tạo & Lập chỉ mục từ điển (`Solution.__init__`)

* **Công dụng (Hiểu đơn giản):**
  Giống như trước khi mở thư viện cho khách vào tra cứu, thủ thư **sắp xếp lại toàn bộ sách lên giá và viết sẵn các bảng mục lục** (mục lục theo tên đầy đủ, mục lục bỏ qua chữ "Phường/Xã/Thành phố", mục lục viết tắt, mục lục tìm từ gần đúng). Nhờ chuẩn bị sẵn một lần lúc khởi động, mỗi lần có địa chỉ mới gửi tới chỉ việc tra bảng chứ không phải đọc lại từ đầu cả nghìn cái tên.

* **Chạy trên ví dụ:**
  1. Từ điển được chuẩn hóa, sắp xếp và gắn mã số (`entry_id`):
     * `0`: `province` | `"Thành phố Hà Nội"` → tách tiền tố `('thành', 'phố')` + phần thân `('hà', 'nội')`
     * `1`: `province` | `"Thành phố Hồ Chí Minh"` → tách tiền tố `('thành', 'phố')` + phần thân `('hồ', 'chí', 'minh')`
     * `2`: `street` | `"3/2"` → giữ nguyên (không có tiền tố)
     * `3`: `street` | `"Nam Kỳ Khởi Nghĩa"` → giữ nguyên
     * `4`: `ward` | `"Phường An Phú"` → tách tiền tố `('phường',)` + phần thân `('an', 'phú')`
     * `5`: `ward` | `"Phường Bến Thành"` → tách tiền tố `('phường',)` + phần thân `('bến', 'thành')`
  2. Tự động sinh bảng viết tắt tỉnh (`province_initials`): `'hn'` → Hà Nội, `'hcm'` → Hồ Chí Minh.
  3. Sinh chỉ mục tìm lỗi chính tả (`ApproximateIndex` cho các tên toàn chữ dài $\ge 5$, bỏ qua `"3/2"`) và chỉ mục dính chữ (`TypingIndex.compact` chứa `'namkykhoinghia'`, `'benthanh'`, `'hochiminh'`, ...).

---

### Stage 1: Tách từ & Lưu vị trí gốc (`tokenize`)

* **Công dụng (Hiểu đơn giản):**
  Cắt câu địa chỉ lộn xộn thành **từng mẩu từ riêng lẻ**, tạo bản nháp chữ thường/không dấu để dễ so sánh, nhưng **đánh dấu lại vị trí chính xác (từ ký tự số mấy đến số mấy) trên câu gốc**. Việc giữ vị trí gốc giống như đánh dấu trang để các bước sau biết hai tên có đang "giẫm chân" lên cùng một khúc chữ hay không, đồng thời giữ nguyên cụm số nhà kiểu `56/33` thành một khối không bị tách lẻ.

* **Chạy trên ví dụ:**
  Chuỗi dài 43 ký tự được tách thành 8 token:
  ```text
  [0] "56/33"    (không dấu: "56/33")    vị trí [0, 5)   ← dấu '/' nối 2 số được giữ thành 1 khối
  [1] "Nam"      (không dấu: "nam")      vị trí [6, 9)
  [2] "Ky"       (không dấu: "ky")       vị trí [10, 12)
  [3] "Khoi"     (không dấu: "khoi")     vị trí [13, 17)
  [4] "Nghai"    (không dấu: "nghai")    vị trí [18, 23)
  [5] "P"        (không dấu: "p")        vị trí [25, 26)
  [6] "BenThanh" (không dấu: "benthanh") vị trí [28, 36)
  [7] "TPHCM"    (không dấu: "tphcm")    vị trí [38, 43)
  ```

---

### Stage 2: Tra khớp trực tiếp, Marker & Viết tắt (`retrieve_candidates`)

* **Công dụng (Hiểu đơn giản):**
  Đây là **vòng tra cứu nhanh cho những chỗ đọc là nhận ra ngay** (đúng chính tả hoặc viết tắt hợp lệ). Nó biết dựa vào các "biển chỉ đường" như `P.`, `Xã`, `Đường`, `TP` đứng ngay trước tên để đoán đúng loại (phường hay đường) và chống nhận nhầm. Những từ dễ nhầm như số nhà hay tên đường thuần số nếu thiếu biển chỉ đường sẽ bị giữ lại để tránh đoán bừa.

* **Chạy trên ví dụ:**
  * `"56/33"` (số nhà): không khớp tên đường `"3/2"` vì `"56/33"` là một token trọn vẹn (và dù không dấu `/` cũng không thể cắt lửng phần `"3/2"` ở cuối).
  * `"Nam Ky Khoi Nghai"`: chưa tra ra vì sai chính tả `"Nghai"`.
  * `"P. BenThanh"`: chưa tra ra vì `"BenThanh"` viết dính liền.
  * `"TPHCM"` ở vị trí `[38, 43)`: bộ tách marker viết dính (`_retrieve_joined`) tách được tiền tố `'tp'` (tỉnh/thành) + phần thân viết hoa `'HCM'` khớp vào bảng viết tắt tỉnh → **Thu được ứng viên đầu tiên**:
    * `province`: `"Thành phố Hồ Chí Minh"` | `path='abbreviation'` | `score = 45.0` | `context_marker = True`.

---

### Stage 3: Kiểm tra làn ưu tiên đi thẳng (`_is_full_exact_fast_path`)

* **Công dụng (Hiểu đơn giản):**
  Giống như **cổng kiểm tra nhanh ở sân bay**: nếu toàn bộ chữ cái quan trọng trong câu địa chỉ đã được nhận diện rõ ràng 100% ở bước trước (không còn chữ thừa nào khả nghi), hệ thống bỏ qua mọi bước sửa lỗi chính tả nặng nề phía sau để trả kết quả ngay lập tức trong chớp mắt. Nếu vẫn còn "chữ lạ chưa giải thích được", nó bắt buộc phải đi tiếp vào các bước sửa lỗi.

* **Chạy trên ví dụ:**
  * Ngoài số nhà `"56/33"` (được phép bỏ qua vì là số), phần chữ `"Nam Ky Khoi Nghai"` (`[6, 23)`) và `"P. BenThanh"` (`[25, 36)`) vẫn chưa được khớp chính xác.
  * Kết quả kiểm tra: **`False`** → Chưa thể đi tắt, chuyển tiếp sang Stage 4.

---

### Stage 4: Khoanh vùng đoạn chưa nhận diện (`extract_spans`)

* **Công dụng (Hiểu đơn giản):**
  Gom những khúc chữ còn bỏ ngỏ (chưa khớp ở Stage 2) thành từng **cụm hợp lý ngăn cách bởi dấu phẩy hoặc biển chỉ đường**, vứt bỏ phần số nhà ở đầu câu để không làm nhiễu việc sửa chính tả. Đồng thời ghi chú lại xem cụm nào có biển chỉ đường đi kèm (`P.`, `Đường`...) để bước sau tìm đúng nhóm cho nhanh và chính xác.

* **Chạy trên ví dụ:**
  * Khúc `[38, 43)` (`"TPHCM"`) đã được ứng viên ở Stage 2 phủ qua nên được bỏ qua.
  * Bỏ qua số nhà `"56/33"`, tách theo dấu phẩy `,` thu được **2 vùng cần phục hồi**:
    * **Span 0:** `'nam ky khoi nghai'` (vị trí `[6, 23)`, chưa rõ loại trường: `field_hint = None`, `has_marker = False`).
    * **Span 1:** `'benthanh'` (vị trí `[25, 36)` tính cả `"P."`, nhờ `"P."` nên biết chắc là phường: `field_hint = 'ward'`, `has_marker = True`, `marker_word = 'p'`).

---

### Stage 5: Sửa lỗi chính tả có giới hạn (`recover_fuzzy_candidates`)

* **Công dụng (Hiểu đơn giản):**
  Đóng vai **bộ sửa lỗi gõ phím (autocorrect)**: với các cụm chữ chưa nhận ra ở Stage 4, hệ thống thử tìm tên gần giống nhất trong từ điển (sai 1–2 ký tự do gõ thiếu, gõ thừa, gõ nhầm hoặc đảo hai chữ cạnh nhau). Để không bị chậm, nó dùng các bộ lọc nhanh để loại bỏ ngay những cái tên quá khác biệt trước khi tính điểm giống nhau chính xác, và luôn có giới hạn công việc tối đa để không bao giờ bị treo máy.

* **Chạy trên ví dụ:**
  1. **Với Span 0 (`'nam ky khoi nghai'`, dài 17 ký tự → cho phép sai tối đa 2 lỗi):**
     * Tra chỉ mục khối khớp trúng `'nam ky khoi nghia'` (chỉ tốn `1` lượt đọc dữ liệu).
     * Đạt các bộ lọc nhanh về thành phần chữ cái và cụm 3 ký tự.
     * Tính khoảng cách sửa lỗi (`thresholded_osa_distance`) ra **`dist = 1`** (chỉ đảo chỗ 2 chữ `'ai'` ↔ `'ia'`).
     * Chấm điểm: `50.0 (khớp trần) - 10.0 * 1 = 40.0` → Ứng viên `street`: `"Nam Kỳ Khởi Nghĩa"` (`path='fuzzy'`, `score=40.0`).
  2. **Với Span 1 (`'benthanh'`, dài 8 ký tự → cho phép sai tối đa 1 lỗi, chỉ tìm trong nhóm `ward`):**
     * Tra chỉ mục trúng `'ben thanh'` (chỉ tốn `1` lượt đọc dữ liệu).
     * Tính khoảng cách sửa lỗi ra **`dist = 1`** (thiếu đúng 1 khoảng trắng).
     * Vì có biển chỉ đường `"P."`, chấm điểm: `65.0 - 10.0 * 1 = 55.0` → Ứng viên `ward`: `"Phường Bến Thành"` (`path='fuzzy'`, `score=55.0`).

---

### Stage 6: Sửa lỗi dính chữ / Bộ gõ Telex–VNI & Chốt chặn thanh điệu (`recover_typing` + `contradicts_tone`)

* **Công dụng (Hiểu đơn giản):**
  Xử lý hai thói quen gõ tiếng Việt rất đặc thù mà cách sửa chính tả thông thường dễ bó tay hoặc làm sai:
  1. **Viết dính hoặc tách rời chữ** (`"BenThanh"`, `"Ho ChiMinh"`): chỉ ghép lại để khớp khi dấu thanh của chữ viết dính không bị mâu thuẫn với tên chuẩn.
  2. **Chưa bỏ dấu kiểu Telex/VNI** (`"Beens Thanhf"`, `"Ho62"`): thử giải mã theo bảng gõ tiếng Việt.
  3. **Chốt chặn thanh điệu (`contradicts_tone`):** Ngăn bộ sửa chính tả ở Stage 5 không xóa nhầm chữ cái thanh điệu (ví dụ gõ `"hoaf"` tức là `"hòa"` trong Telex, không cho phép xóa chữ `'f'` để biến thành `"hoa"`).

* **Chạy trên ví dụ:**
  1. **Với Span 0 (`'nam ky khoi nghai'`):** Không phải lỗi dính chữ thuần túy (do bị đảo `'ai'`), cũng không có ký tự kiểu Telex/VNI hợp lệ. Sau đó hàm `contradicts_tone` kiểm tra lại ứng viên `fuzzy` của Span 0 thấy không có dấu thanh Telex/VNI nào bị mâu thuẫn → **giữ nguyên** ứng viên `"Nam Kỳ Khởi Nghĩa"` (`score=40.0`).
  2. **Với Span 1 (`'benthanh'`):** Tìm thấy trực tiếp `'benthanh'` trong bảng dính chữ `TypingIndex.compact` (trỏ tới `"Phường Bến Thành"`). Kiểm tra thấy bản không dấu `'benthanh'` không mâu thuẫn dấu với `'bếnthành'` → sinh ứng viên `path='compact'`, có marker `"P."` nên đạt **`score = 60.0`**.
  3. **Gộp ứng viên trùng:** Ở cùng vị trí `[25, 36)` cho `"Phường Bến Thành"`, ứng viên `compact` (`60.0`) có điểm cao hơn `fuzzy` (`55.0`) nên **được giữ lại thay thế cho `fuzzy`**.
  * Tổng chi phí thực tế cả câu: đọc `3` mục chỉ mục (`postings=3`), kiểm chứng `3` lần (`verifications=3`), không chạm giới hạn ngân sách (`exhausted=False`).

---

### Stage 7: Lựa chọn đồng thời 3 trường & Phủ quyết khi phân vân (`select_candidates`)

* **Công dụng (Hiểu đơn giản):**
  Giống như **xếp 3 mảnh ghép (`Đường`, `Phường`, `Tỉnh`) lên cùng một dòng chữ**:
  * Hai mảnh ghép khác nhau **không được đè lên cùng một khúc chữ** (trừ khi tên đó được viết lặp lại ở 2 chỗ khác nhau).
  * Thay vì chọn bừa cái dài nhất trước, hệ thống thử ghép cả 3 mảnh cùng lúc để tìm **tổ hợp có tổng điểm tự tin cao nhất**.
  * **Nguyên tắc "biết thì thưa thớt, phân vân thì để trống":** Nếu một vị trí có 2 cái tên khả dĩ ngang điểm nhau (ví dụ chuỗi không dấu `"Long Thanh"` không phân biệt được `"Long Thành"` hay `"Long Thạnh"`), hệ thống chủ động bỏ trống riêng trường bị phân vân đó, vẫn giữ nguyên kết quả chắc chắn của 2 trường còn lại.

* **Chạy trên ví dụ:**
  Hệ thống có 3 ứng viên độc lập tương ứng 3 trường:
  * `street`: `"Nam Kỳ Khởi Nghĩa"` tại `[6, 23)` — điểm `40.0`
  * `ward`: `"Phường Bến Thành"` tại `[25, 36)` — điểm `60.0`
  * `province`: `"Thành phố Hồ Chí Minh"` tại `[38, 43)` — điểm `45.0`

  Kiểm tra điều kiện:
  1. Ba khoảng `[6, 23)`, `[25, 36)`, `[38, 43)` hoàn toàn **không chồng lấn**.
  2. Tổng điểm tổ hợp tối đa: `40.0 + 60.0 + 45.0 = 145.0`.
  3. Không có nhãn đối thủ nào khác (kể cả phương án bỏ trống `None`) đạt điểm tiệm cận `145.0`, và cả 3 đều vượt ngưỡng tối thiểu (`min_score = 10.0`).
  → Chốt toàn bộ cả 3 trường!

---

### Stage 8: Đóng gói kết quả trả về (`Solution.process`)

* **Công dụng (Hiểu đơn giản):**
  Chuyển kết quả nội bộ sang đúng mẫu giao tiếp chuẩn mà hệ thống chấm bài yêu cầu (nếu trường nào bị bỏ trống `None` thì đổi thành chuỗi rỗng `""`).

* **Kết quả cuối cùng trả về cho người dùng:**
  ```python
  {
      "street": "Nam Kỳ Khởi Nghĩa",
      "ward": "Phường Bến Thành",
      "province": "Thành phố Hồ Chí Minh",
  }
  ```

---

## Bức tranh Tóm tắt Dòng chảy Dữ liệu

| Công đoạn | Dữ liệu đi qua được biến đổi như thế nào? |
| :--- | :--- |
| **0. Indexing** | 3 danh sách chữ thô → Bảng tra nhanh, bảng viết tắt, chỉ mục sửa lỗi, bảng dính chữ |
| **1. Tokenize** | `"56/33 Nam Ky Khoi Nghai, P. BenThanh, TPHCM"` → 8 token kèm tọa độ `[start, end)` |
| **2. Exact / Joined** | Tách `"TPHCM"` → tìm ra `province = "Thành phố Hồ Chí Minh"` (`45.0`) |
| **3. Fast Path** | Thấy `"Nam Ky Khoi Nghai"` & `"BenThanh"` chưa giải thích được → Cho đi tiếp |
| **4. Extract Spans** | Bỏ `"56/33"`, tách ra 2 khúc cần cứu: `'nam ky khoi nghai'` và `'benthanh'` (`ward`) |
| **5. Fuzzy (OSA)** | `'nam ky khoi nghai'` → `"Nam Kỳ Khởi Nghĩa"` (`40.0`); `'benthanh'` → `"Phường Bến Thành"` (`55.0`) |
| **6. Typing & Guard** | `'benthanh'` khớp bảng dính chữ → `"Phường Bến Thành"` (`60.0`, thắng `55.0`); xác nhận không sai thanh Telex |
| **7. Joint Selection** | Ghép 3 mảnh rời nhau đạt tổng `145.0`, không tranh chấp nhãn |
| **8. Output** | Trả về dict `{"street": ..., "ward": ..., "province": ...}` |

---

## Tự chạy kiểm chứng trong Terminal

Bạn có thể sao chép và chạy đoạn lệnh sau từ thư mục gốc của project để xem trực tiếp kết quả và trace nội bộ từ [`Group_01/Group_01.py`](Group_01/Group_01.py):

```bash
python3 - <<'EOF'
from Group_01.Group_01 import Solution

sol = Solution(
    list_province=["Thành phố Hồ Chí Minh", "Thành phố Hà Nội"],
    list_ward=["Phường Bến Thành", "Phường An Phú"],
    list_street=["Nam Kỳ Khởi Nghĩa", "3/2"],
)
addr = "56/33 Nam Ky Khoi Nghai, P. BenThanh, TPHCM"

print("Output:", sol.process(addr))
res, retrieved, verified, retained, sel_trace, bud_trace = sol._matcher._execute_pipeline(addr)
print("Verified:", [c.to_dict() for c in verified])
print("Selection trace:", sel_trace)
print("Budget trace:", bud_trace)
EOF
```
