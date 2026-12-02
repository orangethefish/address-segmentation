# Giải thích Kiến trúc Pipeline của `Group_01.ipynb`

Tài liệu này mô tả toàn bộ codebase trong [`Group_01/Group_01.ipynb`](Group_01/Group_01.ipynb) (và bản Python tương ứng [`Group_01/Group_01.py`](Group_01/Group_01.py) được sinh tự động từ các module trong `address_segmentation/` thông qua [`tools/build_submission.py`](tools/build_submission.py)) dưới góc nhìn của một **pipeline xử lý địa chỉ có ràng buộc từ điển**.

---

## Tổng quan Cấu trúc Notebook & Hai Pha Vận hành

[`Group_01/Group_01.ipynb`](Group_01/Group_01.ipynb) gồm **7 code cells**:

- **Cell 0–3** ([`Group_01.py#L1-L21`](Group_01/Group_01.py#L1-L21)): Khai báo `TEAM_NAME = 'Group_01'` và import thuần thư viện chuẩn Python (`unicodedata`, `re`, `dataclasses`, `bisect`, `collections`, `math`, `typing`).
- **Cell 4** ([`Group_01.py#L24-L1726`](Group_01/Group_01.py#L24-L1726)): Lớp `Solution` bao bọc `AddressMatcher`, gộp 9 thành phần logic: `normalize`, `model`, `catalog`, `retrieve`, `verify`, `select`, `approximate`, `typing`, `matcher`.
- **Cell 5–6** ([`Group_01.py#L1728-L1907`](Group_01/Group_01.py#L1728-L1907)): Khung tải dữ liệu kiểm thử công khai và chấm điểm từng trường.

Về mặt thuật toán, hệ thống tách làm **2 pha rõ rệt**:

1. **Pha Offline / Khởi tạo (`Solution.__init__`)**: Biên dịch 3 danh sách phẳng (`list_province`, `list_ward`, `list_street`) thành các chỉ mục bất biến để tối ưu hóa truy vấn.
2. **Pha Online / Suy luận từng địa chỉ (`Solution.process`)**: Đi qua các tầng lọc từ thô đến tinh và kết thúc bằng bài toán tối ưu tổ hợp trên 3 trường (`street`, `ward`, `province`).

```mermaid
flowchart TD
    D["3 danh sách từ điển: Province, Ward, Street"] --> S0["Stage 0: Catalog, Tách Prefix/Body & Đa chỉ mục"]
    A["Chuỗi địa chỉ s"] --> S1["Stage 1: Tokenize & Chuẩn hóa song song"]
    S1 --> S2["Stage 2: Truy xuất Exact, Folded, Marker, Joined & Viết tắt"]
    S0 --> S2
    S2 --> S3{"Stage 3: Fast Path? Toàn bộ từ chữ đã được phủ?"}
    S3 -- "Có" --> S7["Stage 7: Lựa chọn đồng thời & Phủ quyết nhập nhằng"]
    S3 -- "Không" --> S4["Stage 4: Trích xuất Span nghi vấn & Tiền tố bẫy"]
    S4 --> S5["Stage 5: Phục hồi Typo: Pigeonhole, Lower Bounds & Banded OSA"]
    S0 --> S5
    S5 --> S6["Stage 6: Phục hồi Telex/VNI/Dính chữ & Chốt chặn thanh điệu"]
    S0 --> S6
    S6 --> S7
    S7 --> S8["Stage 8: Ánh xạ Output & Chấm điểm"]
```

---

## PHA I — KHỞI TẠO & LẬP CHỈ MỤC (`Solution.__init__`)

### Công đoạn 0: Chuẩn hóa Từ điển, Tách Tiền tố–Thân & Dựng Chỉ mục Đa tầng
> Mã nguồn: `Catalog` ([`Group_01.py#L245-L422`](Group_01/Group_01.py#L245-L422)), `ApproximateIndex` ([`Group_01.py#L1139-L1201`](Group_01/Group_01.py#L1139-L1201)), `TypingIndex` ([`Group_01.py#L1499-L1517`](Group_01/Group_01.py#L1499-L1517)).

#### 1. Để làm gì & Có tác dụng gì
* Kiểm tra dữ liệu đầu vào (`_validated_field_forms`), loại bỏ mục trùng lặp trong từng trường, sắp xếp và gán `entry_id` tất định theo thứ tự từ điển `(field, canonical_label)` với `LEXICOGRAPHICAL_FIELDS = ('province', 'street', 'ward')`.
* Tách mỗi mục từ thành **tiền tố hành chính (`prefix_tokens`)** (như `phường`, `xã`, `thị trấn`, `thành phố`, `tỉnh`, `đường`, cùng các dạng viết tắt `p`, `x`, `tt`, `tp`, `t`, `đ`, `d`) và **phần thân (`body_nfc_tokens`, `body_folded_tokens`)**, chỉ tách khi phần thân còn ít nhất 1 token (`len(nfc_tokens) > plen`).
* Xây dựng trước 3 hệ thống chỉ mục bất biến:
  1. **Chỉ mục tra cứu $O(1)$ (`Catalog`):** `_exact_index`, `_folded_index`, `_body_exact_index`, `_body_folded_index`, bảng viết tắt (`_abbreviation_starts`, `_body_initials`, `_province_initials`), và `_window_lengths` (ánh xạ từ token đầu tiên sang tập độ dài cửa sổ hợp lệ).
  2. **Chỉ mục xấp xỉ (`ApproximateIndex`):** Chỉ lập chỉ mục cho các form toàn chữ (`not any(c.isdigit())`) có độ dài `>= 5` (cả bản `full` và bản `body` nếu khác `full`), tạo nên các bảng: `partitions` (khối Pigeonhole), `_length_buckets` (nhóm theo độ dài), `_postings` (chỉ mục ngược 3-gram), và `_short_name_forms` (độ dài $5 \dots 7$).
  3. **Chỉ mục bộ gõ (`TypingIndex`):** Lập bảng `compact` (ghép liền không dấu, dài $\ge 4$, chỉ gồm chữ cái) cho lỗi dính/tách khoảng trắng và bảng `words` (tuple token không dấu) cho tra cứu Telex/VNI.

#### 2. Abstract Idea
* **Quotient Equivalence Mapping & Collision-Safe Inversion (Ánh xạ lớp tương đương bảo toàn xung đột):** Mọi biến thể chữ hoa/thường, Unicode NFC/NFD, có dấu/không dấu đều quy về khóa đại diện để tra cứu tức thì, nhưng mỗi khóa lưu thành một *tuple toàn bộ các mục từ trùng khóa* chứ không ghi đè lẫn nhau (ví dụ `long thanh` giữ cả `Long Thành` lẫn `Long Thạnh`).
* **Prefix-First Pruning:** Nhờ `_window_lengths[w_0]`, tại bất kỳ vị trí nào trong địa chỉ đầu vào mà từ `w_0` không thể mở đầu bất kỳ tên đầy đủ hay phần thân nào trong từ điển, bước truy xuất bỏ qua vị trí đó trong thời gian $O(1)$.
* **Pigeonhole Partitioning (Nguyên lý chuồng bồ câu):** Chia tên chuẩn thành $2k+1$ đoạn sao cho với tối đa $k$ lỗi OSA, chắc chắn có ít nhất 1 đoạn còn nguyên vẹn để dùng làm khóa tra bảng băm, tránh phải so sánh chuỗi truy vấn với toàn bộ từ điển.

#### 3. Toán học đằng sau

**a) Hai đồng cấu chuẩn hóa chuỗi** ([`fold_accents`](Group_01/Group_01.py#L57-L69)):

$$
\phi_{\text{nfc}}(x) = \text{casefold}(\text{NFC}(x))
$$

$$
\phi_{\text{fold}}(x) = \text{NFC}\!\left(\text{strip}_{\text{Mn}}\!\left(\text{NFD}\!\left(\phi_{\text{nfc}}(x)[\text{đ}\mapsto\text{d}]\right)\right)\right)
$$

Ở đây $\text{strip}_{\text{Mn}}$ loại bỏ toàn bộ ký tự Unicode thuộc phân loại `Mn` (*Nonspacing_Mark*, gồm cả dấu thanh và dấu mũ/móc sau khi phân rã NFD). Chữ `đ`/`Đ` được thế riêng sang `d` trước bước NFD vì trong Unicode, `đ` là ký tự đơn khối không phân rã thành `d` + dấu tổ hợp. Ánh xạ $\phi_{\text{fold}}$ định nghĩa quan hệ tương đương $x_1 \sim x_2 \iff \phi_{\text{fold}}(x_1) = \phi_{\text{fold}}(x_2)$.

**b) Phân rã Tiền tố–Thân và Chỉ mục đa trị:**

Mỗi mục từ $e \in \mathcal{E}$ được tách thành $T(e) = P(e) \cdot B(e)$ với $|B(e)| \ge 1$. Các chỉ mục ngược là hàm tập hợp (collision-safe):

$$
I_{\text{exact}}(k) = \{e \in \mathcal{E} \mid T_{\text{nfc}}(e) = k\}, \qquad I_{\text{fold}}(k) = \{e \in \mathcal{E} \mid T_{\text{fold}}(e) = k\}
$$

(tương tự cho $B_{\text{nfc}}, B_{\text{fold}}$ và initials $\text{init}(B) = b_1[0]b_2[0]\dots b_m[0]$ khi $m \ge 2$).

**c) Định lý Phân hoạch Pigeonhole cho Khoảng cách OSA** ([`partition_bounds`](Group_01/Group_01.py#L1082-L1091)):

Với chuỗi đích độ dài $L$ và bán kính chỉnh sửa $k \in \{1, 2\}$ ($k = 1$ nếu $5 \le L < 9$, hoặc $k \in \{1, 2\}$ nếu $L \ge 9$), chia đoạn chỉ số $[0, L)$ thành $p = 2k + 1$ khối rời nhau:

$$
B_i = \left[\left\lfloor \frac{i \cdot L}{2k+1} \right\rfloor,\ \left\lfloor \frac{(i+1) \cdot L}{2k+1} \right\rfloor\right), \quad i = 0, 1, \dots, 2k
$$

*Chứng minh bảo toàn Recall:* Dưới chuẩn **OSA** (gồm xóa, chèn, thay thế, và hoán vị hai ký tự kề nhau):
* Mỗi phép thay thế, xóa, hoặc chèn làm thay đổi hoặc cắt ngang **tối đa $1$ khối**.
* Một phép **hoán vị kề nhau** bắc qua ranh giới giữa $B_i$ và $B_{i+1}$ làm hỏng **tối đa $2$ khối**.

Do đó, bất kỳ chuỗi biến đổi nào gồm tối đa $k$ phép sửa OSA đều chỉ có thể chạm vào **tối đa $2k$ khối**. Với $2k+1$ khối phân hoạch, luôn tồn tại ít nhất:

$$
(2k + 1) - 2k = 1 \text{ khối nguyên vẹn hoàn toàn.}
$$

Hơn nữa, vì tổng cộng chỉ có $\le k$ phép thêm/bớt ký tự trước khối nguyên vẹn đó, vị trí bắt đầu $s_i$ của khối nguyên vẹn trong chuỗi truy vấn $Q$ chỉ có thể dịch chuyển trong phạm vi $[s_i - k,\ s_i + k]$ ([`partition_keys`](Group_01/Group_01.py#L1094-L1103)).

Phạm vi này được thu hẹp bằng chênh lệch độ dài $\Delta = |Q|-L$: nếu khối dịch $d$ vị trí, phần trước cần ít nhất $|d|$ phép chèn/xóa và phần sau cần ít nhất $|\Delta-d|$. Chỉ tra các vị trí thỏa $|d| + |\Delta-d| \le k$. Ví dụ, hai chuỗi cùng độ dài với $k=1$ chỉ cần tra $d=0$; với $k=2$ cần $d\in\{-1,0,1\}$. Các phép hoán vị không đổi độ dài nên không mở rộng phạm vi này.

---

## PHA II — SUY LUẬN TRÊN TỪNG ĐỊA CHỈ (`Solution.process` $\to$ `_execute_pipeline`)

### Công đoạn 1: Tokenize & Biểu diễn Song song Neo Tọa độ
> Mã nguồn: [`tokenize`](Group_01/Group_01.py#L102-L116), [`_token_spans`](Group_01/Group_01.py#L79-L99).

#### 1. Để làm gì & Có tác dụng gì
* Quét chuỗi đầu vào $s$ để tạo danh sách `Token(text, nfc, folded, start, end)`.
* Ánh xạ chính xác tọa độ `[start, end)` về chuỗi gốc ngay cả khi đầu vào ở dạng **NFD** (ký tự dấu tổ hợp đứng tách rời) hoặc khi `casefold()` làm thay đổi độ dài ký tự.
* **Bảo toàn cụm số có dấu gạch chéo** qua quy tắc `[^\W_]+(?:/[^\W_]+)*`: các chuỗi như `56/33` hoặc `3/2` là một token duy nhất, ngăn chặn việc tên đường `"3/2"` khớp nhầm vào bên trong số nhà `"56/33"` hay `"53/2"`.
* Nếu địa chỉ rỗng hoặc chỉ toàn dấu câu (`not tokens`), trả về ngay bộ ba rỗng (`None` $\to$ `""`).

#### 2. Abstract Idea
* **Source-Anchored Dual View:** Không chuẩn hóa toàn bộ chuỗi rồi mất dấu vị trí ký tự gốc. Mỗi token giữ đồng thời: bản gốc `text` kèm khoảng nửa mở `[start, end)` (để kiểm tra chồng lấn vùng chữ và nhận biết chữ in hoa như `HCM`), bản giữ dấu `nfc`, và bản mất dấu `folded`.

#### 3. Toán học đằng sau
Phân hoạch tập chỉ số chuỗi $s \in \Sigma^*$ thành dãy các khoảng nửa mở rời nhau:

$$
I_t = [a_t, b_t) \subset [0, |s|), \qquad 0 \le a_1 < b_1 \le a_2 < b_2 \le \dots \le b_m \le |s|
$$

Khoảng trống giữa hai token kề nhau là chuỗi con $\text{gap}_t = s[b_t : a_{t+1}]$, dùng để nhận biết ranh giới dấu câu `,;\n` và dấu nối marker (`.`, `:`, `-`, khoảng trắng). Token thứ $t$ được ánh xạ thành bộ ba:

$$
t \longmapsto \Big(\phi_{\text{nfc}}(s[a_t:b_t]),\ \phi_{\text{fold}}(s[a_t:b_t]),\ [a_t, b_t)\Big)
$$

---

### Công đoạn 2: Truy xuất Chính xác, Không dấu, Ngữ cảnh Marker & Viết tắt
> Mã nguồn: [`retrieve_candidates`](Group_01/Group_01.py#L640-L844), [`_retrieve_joined`](Group_01/Group_01.py#L509-L560), [`find_preceding_marker`](Group_01/Group_01.py#L579-L627), [`conflicts_with_marker`](Group_01/Group_01.py#L630-L637).

#### 1. Để làm gì & Có tác dụng gì
Thu hồi toàn bộ ứng viên không có lỗi chính tả qua 5 cơ chế:

1. **Cửa sổ trượt theo từ điển:** Tại vị trí token $i$, chỉ duyệt các độ dài $L \in \text{window\_lengths}(t_i^{\text{folded}})$ không cắt ngang dấu `,`, `;`, `\n`. Tra đồng thời `lookup_exact`, `lookup_folded`, `lookup_body_exact`, `lookup_body_folded`.
2. **Bảo vệ ngữ cảnh Marker (`accepts_marker`, `conflicts_with_marker`):**
   * Nhận diện các marker phía trước (`Phường`/`P.`, `Xã`/`X.`, `Thị trấn`/`TT`, `TP`, `Tỉnh`, `Đường`/`Đ.`/`Phố`/`QL`/`ĐL`/`KDC`...).
   * Chặn mâu thuẫn loại hành chính (marker `Xã` không ghép được với mục từ `"Phường Bến Thành"`).
   * Chặn cướp tên: nếu đứng ngay trước token là marker của trường khác — hoặc marker cấp quận/huyện không nằm trong đầu ra 2 cấp (`Quận`, `Q.`, `Huyện`, `H.`, `Thị xã`, `TX`) — thì cấm gán token đó cho trường khác.
   * Chặn tên đường thuần số (`"1"`, `"12"`, `"Số 1"`) khớp trần khi thiếu marker đường (ngoại trừ cấu trúc `Số X` đi sau số nhà hợp lệ), và chặn cắt lửng cụm hai số liền nhau.
3. **Tách Marker viết dính (`joined_markers`, `_retrieve_joined`):** Bóc tách các token bắt đầu bằng chữ cái thuộc `JOINED_MARKER_PATTERNS = {'p', 'x', 't', 'd'}` như `P.Bến Thành`, `PBến Thành`, `TP.HCM`, `ĐLê Lợi`.
4. **Viết tắt (`province_initials`, `name_abbreviation`, `body_initials`):** Bắt chữ viết tắt tỉnh in hoa (`HCM`, `HN`), viết tắt đầu từng từ (`N K K Nghĩa` $\to$ `Nam Kỳ Khởi Nghĩa`), và chuỗi ký tự đầu in hoa (`body_initials`).
5. **Lan truyền liên từ (`conjunction_marker`):** Nếu đường đi sau liên từ `"và"` ngay sau một cụm đường đã có marker (`"Đường A và B"`), ứng viên `B` được nâng cấp `context_marker=True`.

#### 2. Abstract Idea
* **Context-Gated Window Matching & Non-Greedy Retention:** Dùng chỉ mục độ dài cửa sổ kết hợp với các luật ranh giới hành chính để lọc ngay ứng viên vô lý, nhưng vẫn giữ lại toàn bộ các ứng viên hợp lệ xung đột (như tên đường trùng tên phường) để chuyển cho bước lựa chọn toàn cục phân xử.

#### 3. Toán học đằng sau

Mỗi cửa sổ $W = [t_i, \dots, t_{i+L-1}]$ thỏa điều kiện không chứa `,;\n` ở mọi $\text{gap}$ nội bộ được đánh giá bằng **Hệ thống thang điểm cộng tính phân tầng (Tiered Additive Scoring Lattice)**:

| Nhóm khớp | Điểm cơ bản | Ghi chú cộng thêm / Phân nhánh |
| :--- | :---: | :--- |
| `FULL_EXACT_SCORE` | $120.0$ | $+5.0$ nếu mục từ có sẵn tiền tố hành chính (`entry.has_prefix`) |
| `BODY_EXACT_WITH_MARKER_SCORE` | $115.0$ | Phần thân khớp có dấu + có marker hợp lệ phía trước |
| `BARE_EXACT_SCORE` | $100.0$ | Khớp có dấu nhưng đứng trần không có marker |
| `FULL_FOLDED_SCORE` | $70.0$ | $+5.0$ nếu `entry.has_prefix` |
| `BODY_FOLDED_WITH_MARKER_SCORE` | $65.0$ | Phần thân khớp không dấu + có marker phía trước |
| `BARE_FOLDED_SCORE` | $50.0$ | Khớp không dấu đứng trần |
| `province_initials` | $60.0$ / $30.0$ | Có marker ($60.0$) / Không marker ($30.0$) |
| `name_abbreviation` | $55.0$ / $40.0$ | Có marker ($55.0$) / Không marker ($40.0$) |
| `body_initials` | $45.0$ / $30.0$ | Có marker ($45.0$) / Không marker ($30.0$) |

Khoảng cách giữa bậc khớp đúng dấu ($\ge 100.0$) và bậc mất dấu ($\le 75.0$) là $\ge 25.0$, lớn hơn mức chênh lệch do thưởng marker ($\le 20.0$). Nhờ vậy hệ điểm luôn đảm bảo bất biến:
* **Khớp đúng dấu luôn thắng khớp mất dấu.**
* **Trong cùng một bậc dấu, có ngữ cảnh marker luôn thắng khớp trần.**

Cuối công đoạn, các ứng viên được khử trùng lặp theo khóa `(entry_id, start, end)` (ưu tiên `exact` hơn `folded` và điểm cao hơn).

---

### Công đoạn 3: Ngắt mạch sớm (`_is_full_exact_fast_path`)
> Mã nguồn: [`_is_full_exact_fast_path`](Group_01/Group_01.py#L1631-L1659).

#### 1. Để làm gì & Có tác dụng gì
* Kiểm tra nhanh xem mọi token không phải số nhà (loại trừ `'so'` và các token toàn chữ số hoặc dạng `số/số`) đã được **phủ kín hoàn toàn** bởi các ứng viên `exact`/`folded` (không tính `province_initials`) hay chưa.
* Nếu đã phủ kín, pipeline **bỏ qua toàn bộ các công đoạn nặng phía sau** (Span Extraction, Fuzzy Trigram + OSA, Telex/VNI) và đi thẳng tới **Công đoạn 7**.
* Ngược lại, nếu còn từ chữ dư chưa được giải thích (ví dụ bẫy tiền tố `"An Phú"` trong `"phuong an phu dnog"` để hở token `"dnog"`), pipeline buộc phải kích hoạt cơ chế phục hồi xấp xỉ.

#### 2. Abstract Idea
* **Speculative Interval-Cover Short-Circuit:** Đạt hiệu năng cực nhanh cho đa số địa chỉ sạch mà vẫn an toàn tuyệt đối trước các lỗi typo nằm nối tiếp ngay sau một tiền tố hợp lệ.

#### 3. Toán học đằng sau
Sắp xếp các khoảng ứng viên `exact`/`folded` (trừ `province_initials`) thành dãy $\mathcal{I} = \{[s_j, e_j)\}$ tăng dần theo $s_j$, định nghĩa đường bao tích lũy:

$$
\text{cov}(x) = \max\big\{e_j \mid [s_j, e_j) \in \mathcal{I},\ s_j \le x\big\}
$$

Với $T_{\text{numeric}} = \{t \in T_{\text{addr}} \mid t.\text{folded} = \text{"so"} \lor \text{digits}(t.\text{folded})\}$, điều kiện kích hoạt fast path là:

$$
\forall t \in T_{\text{addr}} \setminus T_{\text{numeric}}:\quad \text{cov}(t.\text{start}) \ge t.\text{end}
$$

Độ phức tạp kiểm tra bằng thuật toán quét tuyến tính (*sweep-line*) chỉ là $O(|T| + |\mathcal{I}|)$.

---

### Công đoạn 4: Trích xuất Span nghi vấn & Theo dõi Tiền tố bẫy
> Mã nguồn: [`extract_spans`](Group_01/Group_01.py#L1204-L1317).

#### 1. Để làm gì & Có tác dụng gì
* Tách câu theo dấu phân cách `,;\n`, tiếp tục chia nhỏ tại vị trí các marker hành chính, và bỏ qua phần số nhà ở đầu các đoạn chưa có marker (khớp regex `[0-9]+[a-z]?(?:/[0-9]+[a-z]?)*` hoặc `so <digit>`).
* Loại bỏ các đoạn đã được exact match phủ kín hoàn toàn (`covered_end >= end`), sinh ra các `CandidateSpan` cần phục hồi (kèm các phương án tách joined marker và `literal_alternatives`).
* Theo dõi danh sách **`suspicious` (tiền tố khớp một phần)**: nếu có ứng viên exact ngắn nằm bên trong một span dài hơn chưa khớp hết (như `"An Phú"` trong `"An Phú Dnog"`), lưu lại để phòng hờ — nếu ngân sách tìm kiếm sau đó bị cạn kiệt (`exhausted`), hệ thống sẽ **tự động thu hồi (abstain)** các ứng viên tiền tố đáng ngờ đó thay vì trả lời sai.
* Giới hạn tối đa `max_fuzzy_spans = 128` span, ưu tiên các span mở rộng từ một tiền tố ngắn (`is_extension_of is not None`).

#### 2. Abstract Idea
* **Syntax-Bounded Hypothesis Generation:** Thay vì vét cạn $O(m^2)$ mọi đoạn con liên tiếp của chuỗi, hệ thống chỉ sinh giả thuyết bên trong ranh giới cú pháp (dấu phẩy/marker) và bảo vệ chống bẫy tiền tố khi ngân sách bị tràn.

---

### Công đoạn 5: Phục hồi Typo có Giới hạn (`ApproximateIndex` + `thresholded_osa_distance`)
> Mã nguồn: [`candidate_groups`](Group_01/Group_01.py#L1106-L1123), [`passes_edit_bounds`](Group_01/Group_01.py#L1126-L1137), [`recover_fuzzy_candidates`](Group_01/Group_01.py#L1319-L1438), [`thresholded_osa_distance`](Group_01/Group_01.py#L848-L917).

#### 1. Để làm gì & Có tác dụng gì
Vận hành theo kiến trúc **Lọc thô $\to$ Kiểm chứng chính xác (Filter-and-Verify)** dưới ngân sách đếm thao tác tất định (`max_postings = 12000`, `max_verifications = 2048`, `max_candidates_per_span = 64` hoặc giảm còn `32` khi kết hợp bộ gõ):

1. **Chọn nhóm duyệt tối ưu (`candidate_groups`):** Với mỗi span độ dài $L_q \ge 5$ (không chứa chữ số), duyệt các độ dài mục tiêu $L_t \in [L_q - r, L_q + r]$. Nếu tổng số mục trong các khối `partitions` vượt quá kích thước của `length_buckets[L_t]`, tự động chuyển sang quét thẳng `length_buckets[L_t]` (tránh duyệt lặp các form xuất hiện ở nhiều khối phổ biến).
   Với $\Delta = |L_q-L_t|$, ít nhất $\Delta$ phép sửa là chèn/xóa, mỗi phép chỉ làm hỏng tối đa một khối. Vì vậy tối đa $2r-\Delta$ khối bị hỏng; chỉ cần chọn $2r-\Delta+1$ khối có tổng posting nhỏ nhất cho từng trường, giữ mọi độ dịch chuyển hợp lệ của các khối đã chọn. Khối không có posting vẫn được tính khi chọn; so sánh với `length_buckets` diễn ra sau bước này. Mọi posting thực sự được duyệt vẫn tính vào ngân sách.
2. **Lọc cận dưới (`passes_edit_bounds`):** Loại ngay các cặp vi phạm điều kiện cần rẻ tiền, đếm số 3-gram trùng nhau để xếp hạng shortlist.
3. **Kiểm chứng chính xác (`thresholded_osa_distance`):** Tính khoảng cách OSA có ngưỡng $k \in \{1, 2\}$ (sử dụng `verify_cache` để không lặp lại phép tính trùng). Nếu tìm thấy `0 < dist <= allowed_edits` và `max(L_t, L_q) - dist >= 4`, kiểm tra thêm `literal_alternatives` (loại bản dính nếu tách marker cho khoảng cách nhỏ hơn `< dist`), sau đó chấm điểm.

#### 2. Abstract Idea
* **Two-Stage Lower-Bound Pruning + Banded DP:** Dùng các bất đẳng thức toán học $O(|q|)$ để loại phần lớn ứng viên sai trước khi chạy quy hoạch động trong một dải chéo hẹp quanh đường chéo chính, kèm cắt ngang ngay khi giá trị nhỏ nhất của hàng vượt ngưỡng $k$.

#### 3. Toán học đằng sau

**a) Hai điều kiện cần (Lower Bounds) trong `passes_edit_bounds`:**

1. *Cận dưới đa tập ký tự ($L_1$ Character-Multiset Lower Bound):*
   Gọi $C_q(c), C_t(c)$ là số lần xuất hiện của ký tự $c$ trong truy vấn $q$ và mục tiêu $t$. Phép hoán vị kề không làm đổi đa tập ký tự, còn mỗi phép chèn, xóa hoặc thay thế làm thay đổi $\max(|q|, |t|) - \sum_c \min(C_q(c), C_t(c))$ tối đa $1$ đơn vị. Do đó:
   $$
   \text{OSA}(q, t) \ge \max(|q|, |t|) - \sum_{c} \min\big(C_q(c), C_t(c)\big)
   $$
   Nếu vế phải $> r$, cặp $(q, t)$ bị loại ngay lập tức.

2. *Cận dưới vị trí 3-gram (Positional Trigram Lower Bound):*
   Với mỗi 3-gram thứ $j$ của chuỗi đích ($g_j = t[j : j+3]$), nếu $\text{OSA}(q, t) \le r$ và $g_j$ không bị sửa thì vị trí bắt đầu của nó trong $q$ dịch tối đa $\pm r$, nghĩa là $g_j$ bắt buộc phải xuất hiện trong cửa sổ $q[\max(0, j-r) : j+r+3]$. Mặt khác, một phép chèn/xóa/thay thế chạm tối đa 3 trigram, còn một phép **hoán vị 2 ký tự kề nhau** chạm tối đa **4 trigram** (2 vị trí bị đổi + 1 vị trí liền trước + 1 vị trí liền sau). Vậy tổng số trigram bị thiếu không thể vượt quá $4r$:
   $$
   \text{missing\_trigrams}(q, t, r) > 4r \implies \text{OSA}(q, t) > r
   $$
   Bộ lọc hiện tại còn yêu cầu các vị trí thiếu phải nằm trong vùng bị tác động bởi tối đa $r$ phép sửa. Với gram dài $s$, hoán vị có thể tác động $s+1$ vị trí bắt đầu liên tiếp, xóa $s$, chèn $s-1$; chênh lệch độ dài bắt buộc số phép chèn/xóa tương ứng. Kiểm tra này áp dụng cho cả trigram ($s=3$) và ký tự ($s=1$), trong package và bản xuất standalone. Khi xác định gram còn nguyên vẹn, vị trí xuất hiện cũng phải thỏa cận dịch chuyển hai đầu $|d| + |\Delta-d| \le r$ với $\Delta=|Q|-|T|$, thay vì tìm toàn bộ phạm vi $\pm r$. Nhờ đó, gram chỉ xuất hiện ở vị trí không đủ ngân sách sửa không còn che giấu vùng lỗi.

   Ngoài ra, đặt $c=\max(|Q|,|T|)-\sum_x\min(\mathrm{count}_Q(x),\mathrm{count}_T(x))$. Cần ít nhất $c$ phép sửa làm thay đổi số lượng ký tự, nên chỉ tối đa $r-c$ phép sửa có thể là hoán vị. Sau khi dành $|\Delta|$ vùng cho chèn/xóa bắt buộc, bộ lọc dùng vùng rộng $s$ cho $c-|\Delta|$ phép sửa còn lại và vùng rộng $s+1$ cho tối đa $r-c$ hoán vị. Cặp chèn/xóa cân bằng vẫn được bao phủ vì mỗi vùng của chúng không lớn hơn vùng thay thế ký tự. Đây vẫn chỉ là điều kiện cần; mọi ứng viên còn lại phải qua kiểm chứng OSA đầy đủ.

**b) Quy hoạch động OSA Dải chéo & Thoát sớm theo hàng (`thresholded_osa_distance`):**

Khoảng cách OSA $d(i, j)$ giữa tiền tố $s_1[1..i]$ ($n=|s_1|$) và $s_2[1..j]$ ($m=|s_2|$) thỏa truy hồi:

$$
d(i, j) = \min\begin{cases}
d(i-1, j) + 1 & \text{(xóa } s_1[i]\text{)} \\
d(i, j-1) + 1 & \text{(chèn } s_2[j]\text{)} \\
d(i-1, j-1) + \mathbb{I}[s_1[i] \neq s_2[j]] & \text{(khớp hoặc thay thế)} \\
d(i-2, j-2) + 1 & \text{nếu } i,j > 1 \land s_1[i]=s_2[j-1] \land s_1[i-1]=s_2[j] \text{ (hoán vị kề)}
\end{cases}
$$

* **Banded DP:** Vì mọi phép dịch chuyển ngang/dọc khỏi đường chéo $i = j$ khoảng cách $\Delta = |i - j|$ đòi hỏi ít nhất $\Delta$ phép chèn/xóa, mọi đường đi có chi phí $\le k$ không bao giờ rời khỏi dải $|i - j| \le k$. Do đó ở hàng $i$, ta chỉ tính $j \in [\max(1, i-k),\ \min(m, i+k)]$, giảm độ phức tạp từ $O(nm)$ xuống **$O(n(2k+1)) = O(n)$** với bộ nhớ $O(m)$ (chỉ lưu 3 hàng `row_prev2`, `row_prev`, `row_curr`).
* **Row-Minimum Termination:** Nếu ở hàng $i$ có $\min_j d(i, j) > k$, thuật toán dừng và trả về $k + 1$ ngay lập tức. *(Tính đúng đắn: giả sử tồn tại đường đi $\le k$ nhảy từ hàng $i-1$ xuống hàng $i+1$ bằng phép hoán vị, khi đó $\min_{j'} d(i-1, j') \le k-1$; nhưng từ ô đạt cực tiểu ở hàng $i-1$, đi thẳng xuống hàng $i$ bằng phép xóa hoặc thay thế tốn $\le 1$, suy ra $\min_j d(i, j) \le k$, mâu thuẫn!)*

**c) Công thức chấm điểm Fuzzy:**

$$
\text{score}_{\text{fuzzy}} = \text{base\_score} - 10.0 \cdot \text{dist}
$$

với $\text{base\_score} = 70.0\ (+5.0 \text{ nếu có tiền tố sẵn})$ cho `full` có marker, $65.0$ cho `body` có marker, và $50.0$ khi không có marker.

---

### Công đoạn 6: Phục hồi Bộ gõ Tiếng Việt & Chốt chặn Mâu thuẫn Thanh điệu
> Mã nguồn: [`TypingIndex`](Group_01/Group_01.py#L1499-L1517), [`decode_token`](Group_01/Group_01.py#L1454-L1467), [`compatible`](Group_01/Group_01.py#L1470-L1482), [`preserves_compact_accents`](Group_01/Group_01.py#L1485-L1497), [`recover_typing`](Group_01/Group_01.py#L1519-L1579), [`contradicts_tone`](Group_01/Group_01.py#L1582-L1607).

#### 1. Để làm gì & Có tác dụng gì
Sử dụng phần ngân sách còn lại sau Công đoạn 5 để giải quyết 3 hiện tượng đặc thù tiếng Việt:

1. **Khôi phục dính/tách khoảng trắng (`compact`):** Ghép liền các token trong span để tra `TypingIndex.compact` (ví dụ `"BenThanh"`, `"Ho ChiMinh"`), nhưng **cấm mâu thuẫn dấu** qua `preserves_compact_accents`. Nếu khớp đúng dấu hoàn toàn khi bỏ khoảng trắng, điểm đạt tới $95.0$ (có marker) / $85.0$ (không marker); nếu thiếu dấu đạt $60.0$ / $45.0$.
2. **Giải mã Telex & VNI (`telex`, `vni`):** Xử lý lỗi gõ thô chưa bỏ dấu trên từng từ (`s,f,r,x,j` hoặc `1,2,3,4,5` cho 5 thanh điệu; `dd,aa,aw,ee,oo,ow,uw` hoặc `d9,a6,a8,e6,o6,o7,u7` cho mũ/móc/đ), ví dụ `"Beens Thanhf"` $\to$ `"Bến Thành"`, chấm $60.0$ / $45.0$.
3. **Chốt chặn mâu thuẫn thanh (`contradicts_tone`):** Chạy hậu kiểm trên các ứng viên `fuzzy` ở Công đoạn 5. Ngăn không cho OSA xóa bừa ký tự thanh Telex/VNI như một lỗi gõ dư 1 chữ cái — ví dụ `"hoaf"` (chữ `"hòa"` gõ theo Telex) có $\text{OSA}(\text{"hoaf"}, \text{"hoa"}) = 1$, nhưng `contradicts_tone` phát hiện `'f'` ở cuối là dấu huyền hợp lệ trong Telex mâu thuẫn với thanh ngang của `"hoa"`, từ đó loại bỏ kết quả fuzzy sai.

#### 2. Abstract Idea
* **Candidate-Specific Linguistic Hypothesis & Non-Destructive Competition:** Không viết lại câu đầu vào một cách mù quáng trước khi tìm kiếm (vì dễ làm biến dạng từ ngoại lai hoặc tên viết tắt như `"UNIS Road"`), mà chỉ giải mã Telex/VNI dưới dạng giả thuyết cục bộ cho từng ứng viên, giữ cho chữ nguyên văn và chữ giải mã bộ gõ cạnh tranh công bằng.

#### 3. Toán học đằng sau

Phân rã mỗi chữ cái tiếng Việt dưới dạng NFD thành cụm grapheme $\big(\text{base},\ \text{shape},\ \text{tone}\big)$ với $\text{shape}$ là tập dấu mũ/móc/gạch (`â, ă, ê, ô, ơ, ư, đ`) và $\text{tone} \in \{\text{sắc, huyền, hỏi, ngã, nặng}\}$.

**a) Ràng buộc tương thích Telex/VNI (`compatible(H, target)`):**

Khi giải mã từ quan sát thành giả thuyết $H = (h_{\text{text}}, h_{\text{tone}})$, $H$ chỉ tương thích với từ chuẩn $w_{\text{target}}$ khi thỏa đồng thời 3 điều kiện:
1. *Khớp thanh điệu chính xác khi có thanh:* Nếu tập thanh quan sát $T_{\text{obs}}(H) = \text{tones}(h_{\text{text}}) \cup \{h_{\text{tone}}\} \neq \emptyset$, bắt buộc:
   $$
   T_{\text{obs}}(H) = \text{tones}(w_{\text{target}})
   $$
2. *Tính đơn điệu dấu mũ/móc (không được gõ thừa/sai mũ):* Với mọi loại dấu $s \in \{\text{mũ }\hat{\phantom{a}},\ \text{trăng }\breve{\phantom{a}},\ \text{móc},\ \text{đ}\}$:
   $$
   \text{count}_s(h_{\text{text}}) \le \text{count}_s(w_{\text{target}})
   $$
3. *Khung chữ cái trùng khớp:* $\phi_{\text{fold}}(h_{\text{text}}) = \phi_{\text{fold}}(w_{\text{target}})$.

**b) Quan hệ thứ tự bộ phận trên lưới dấu (`preserves_compact_accents`):**

Khi nối liền ký tự bỏ khoảng trắng, chuỗi quan sát và chuỗi đích phải phân hoạch thành cùng số lượng cụm grapheme $(a_1, \dots, a_m)$ và $(b_1, \dots, b_m)$ sao cho thông tin dấu của $a_i$ là bản *thiếu thông tin (under-specified)* của $b_i$ chứ không được mâu thuẫn:

$$
\forall i \in \{1, \dots, m\}:\quad \phi_{\text{fold}}(a_i) = \phi_{\text{fold}}(b_i) \;\land\; \text{marks}(a_i) \subseteq \text{marks}(b_i) \;\land\; \big(a_{i,0} = \text{'đ'} \implies b_{i,0} = \text{'đ'}\big)
$$

---

### Công đoạn 7: Lựa chọn Đồng thời & Phủ quyết Nhập nhằng
> Mã nguồn: [`supersede_contained_prefixes`](Group_01/Group_01.py#L923-L953), [`select_candidates`](Group_01/Group_01.py#L961-L1038), và tổng hợp sau ngân sách tại [`_execute_pipeline`](Group_01/Group_01.py#L1700-L1714).

#### 1. Để làm gì & Có tác dụng gì
1. **Lọc hậu ngân sách & ngưỡng:** Loại bỏ ứng viên `fuzzy` thuộc các trường bị cạn ngân sách (`exhausted_fields`), loại bỏ `suspicious_to_abstain`, loại các ứng viên có `score < min_score` ($10.0$), và khử trùng lặp cuối cùng trên `(entry_id, start, end)`.
2. **Ức chế mảnh bị bao hàm (`supersede_contained_prefixes`):** Nếu một ứng viên dài hơn (ví dụ `"An Phú Đông"`) chứa trọn tọa độ và dãy token của ứng viên ngắn hơn (như `"An Phú"`), loại bỏ mảnh ngắn đó đi (nhưng giữ lại nếu mảnh ngắn có marker ngữ cảnh khác trường hoặc nằm ở một lần xuất hiện khác trong câu).
3. **Cắt tỉa bảo vệ Top-$K$ ($K=8$):** Nếu một trường có $> K$ ứng viên, chỉ giữ top-1 khi nó thắng rõ rệt top-2 hơn `ambiguity_margin` **và** không giao cắt với bất kỳ ứng viên trường nào khác; ngược lại đánh dấu `pruned` và trả `None` cho trường đó thay vì cắt xén tùy tiện.
4. **Tối ưu tổ hợp 3 trường & Phủ quyết khi nhập nhằng:** Chọn bộ ba `(street, ward, province)` không dùng chung phần chữ, và chỉ xuất nhãn cho một trường khi nhãn đó chứng minh được tính duy nhất ở đỉnh. Ví dụ, nếu chuỗi không dấu `"Long Thanh"` cho ra `"Long Thành"` và `"Long Thạnh"` có điểm tổ hợp ngang nhau, trường `ward` trả về `None` trong khi `street` và `province` vẫn giữ nguyên kết quả đúng.

#### 2. Abstract Idea
* **Maximum-Weight Disjoint Interval Triples + Margin-Certified Abstention:** Mô hình hóa bài toán tách trường thành việc tìm **tập độc lập cực đại có trọng số** trên đồ thị giao cắt khoảng giữa 3 trường, kết hợp cơ chế chứng minh tính duy nhất theo biên cho từng trường riêng lẻ (thà từ chối khi chưa chắc chắn còn hơn trả lời sai).

#### 3. Toán học đằng sau

Mở rộng tập ứng viên sau bước supersede của mỗi trường $f \in \{\text{street}, \text{ward}, \text{province}\}$ thêm phần tử rỗng $\bot$ (với $\text{score}(\bot) = 0,\ \text{label}(\bot) = \text{None}$):

$$
\widehat{\mathcal{C}}_f = \mathcal{C}_f \cup \{\bot\}
$$

**a) Không gian tổ hợp hợp lệ (Feasible Disjoint Triples):**

Hai ứng viên $u, v \neq \bot$ không giao cắt ký tự khi và chỉ khi hai khoảng nửa mở $[u.\text{start}, u.\text{end})$ và $[v.\text{start}, v.\text{end})$ rời nhau, tức $\max(u.\text{start}, v.\text{start}) \ge \min(u.\text{end}, v.\text{end})$:

$$
\mathcal{F} = \Big\{(c_s, c_w, c_p) \in \widehat{\mathcal{C}}_s \times \widehat{\mathcal{C}}_w \times \widehat{\mathcal{C}}_p \;\Big|\; \forall u \neq v \in \{c_s, c_w, c_p\} \setminus \{\bot\}:\ \max(u.\text{start}, v.\text{start}) \ge \min(u.\text{end}, v.\text{end})\Big\}
$$

Kích thước không gian tìm kiếm bị chặn cứng bởi $|\mathcal{F}| \le (K+1)^3 = 9^3 = 729$ bộ ba.

**b) Điểm cực đại toàn cục & Điểm hồ sơ biên (Profile Max-Marginal Score):**

$$
S^* = \max_{(c_s, c_w, c_p) \in \mathcal{F}} \Big(\text{score}(c_s) + \text{score}(c_w) + \text{score}(c_p)\Big)
$$

$$
M_f(l) = \max_{\substack{(c_s, c_w, c_p) \in \mathcal{F} \\ \text{label}(c_f) = l}} \Big(\text{score}(c_s) + \text{score}(c_w) + \text{score}(c_p)\Big)
$$

**c) Quy tắc quyết định bất định với biên $\delta = \text{ambiguity\_margin}$ (mặc định $0.0$) và ngưỡng $\tau_{\min} = \text{min\_score}$ ($10.0$):**

$$
\mathcal{L}_f^{\delta} = \Big\{ l \;\Big|\; M_f(l) \ge S^* - \delta - 10^{-9} \Big\}
$$

$$
\hat{y}_f = \begin{cases}
l^* & \text{nếu } \mathcal{L}_f^{\delta} = \{l^*\} \;\land\; l^* \neq \text{None} \;\land\; \max\limits_{c \in \mathcal{C}_f:\, \text{label}(c)=l^*} \text{score}(c) \ge \tau_{\min} \\
\text{None} & \text{ngược lại (abstain)}
\end{cases}
$$

*Điểm tinh tế của công thức:* Do $M_f(l)$ lấy `max` theo **nhãn $l$** chứ không theo từng ứng viên riêng lẻ, nếu một địa danh $l^*$ xuất hiện lặp lại ở **hai vị trí tách biệt** trong cùng một câu thì cả hai đều quy về cùng một khóa $l^*$, không gây nhập nhằng giả. Ngược lại, chỉ cần có thêm một nhãn khác $l' \neq l^*$ (kể cả $\text{None}$) đạt ngưỡng $[S^* - \delta, S^*]$, trường $f$ sẽ bị phủ quyết về `None`.

---

### Công đoạn 8: Ánh xạ Đầu ra & Bộ khung Chấm điểm (`Solution.process` & Cells 5–6)
> Mã nguồn: [`Solution.process`](Group_01/Group_01.py#L36-L38), phần grader [`Group_01.py#L1728-L1907`](Group_01/Group_01.py#L1728-L1907).

#### Để làm gì & Có tác dụng gì
* `Solution.process(s)` chuyển các giá trị `None` thành `""` để khớp đúng định dạng giao tiếp chấm bài của giảng viên (`{"street": ..., "ward": ..., "province": ...}`).
* **Cells 5–6** trong notebook thực hiện quy trình kiểm thử chuẩn: tải `test.json`, `list_province.txt`, `list_ward.txt`, `list_street.txt`, khởi tạo `Solution(...)` duy nhất 1 lần, đo thời gian từng lần gọi `solution.process(address)` bằng `time.perf_counter_ns()`, chấm đối sánh chuỗi chính xác cho từng trường (`0..3` điểm/mẫu $\to$ quy đổi thang 10), thống kê `max_time_sec`, `avg_time_sec` và xuất báo cáo Excel `Group_01.xlsx`.

---

## Tóm tắt Bức tranh Toàn cục

| Công đoạn | Mục tiêu chính | Cơ chế / Cấu trúc dữ liệu | Nền tảng Toán học cốt lõi |
| :--- | :--- | :--- | :--- |
| **0. Indexing** | Chuẩn bị từ điển tra nhanh & chống bỏ sót | `Catalog`, `ApproximateIndex`, `TypingIndex` | Đồng cấu chuẩn hóa $\phi_{\text{nfc}}, \phi_{\text{fold}}$; Phân hoạch Pigeonhole $2k+1$ khối cho OSA |
| **1. Tokenize** | Tách từ giữ nguyên tọa độ gốc & số gạch chéo | `Token(text, nfc, folded, start, end)` | Phân hoạch khoảng nửa mở $[a_t, b_t)$ trên chỉ số ký tự gốc |
| **2. Exact Retrieval** | Khớp chính xác, không dấu, marker, viết dính, viết tắt | Cửa sổ trượt + bảng băm + guard ngữ cảnh | Hệ điểm cộng tính phân tầng tách biệt bậc dấu ($\ge 25$) & marker |
| **3. Fast Path** | Tăng tốc tối đa cho địa chỉ sạch | Kiểm tra phủ khoảng toàn bộ từ chữ | Điều kiện phủ $\text{cov}(t.\text{start}) \ge t.\text{end}$ bằng sweep-line $O(|T| + |\mathcal{I}|)$ |
| **4. Span Extraction** | Khoanh vùng đoạn lỗi & theo dõi tiền tố ngắn | Tách theo `,;\n` và marker; `suspicious` | Sinh giả thuyết theo ranh giới cú pháp, chặn bẫy tiền tố |
| **5. Fuzzy Recovery** | Sửa lỗi chính tả, đảo chữ trong ngân sách giới hạn | `partitions` / `length_buckets` + 3-gram + OSA | Cận dưới đa tập $L_1$, vùng tác động vị trí, Banded OSA DP $O(n(2k+1))$ |
| **6. Typing Recovery** | Sửa dính chữ & gõ thô Telex/VNI; chặn xóa nhầm thanh | `compact`, `telex`/`vni`, `contradicts_tone` | Khớp tập thanh điệu, đơn điệu mũ/móc, thứ tự bộ phận $\sqsubseteq$ |
| **7. Joint Selection** | Giải quyết tranh chấp giữa 3 trường & từ chối khi mơ hồ | Không gian bộ ba rời nhau + `ambiguity_margin` | Tập độc lập cực đại có trọng số & Max-Marginal Uniqueness $M_f(l)$ |
| **8. Output & Eval** | Xuất chuẩn API v2 & thống kê điểm / độ trễ | `Solution.process`, `perf_counter_ns`, `Group_01.xlsx` | Đối sánh chính xác từng trường, tách riêng chi phí khởi tạo và truy vấn |
