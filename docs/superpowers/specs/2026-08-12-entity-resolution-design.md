# Spec 3 — Gộp trùng thực thể

> **Spec 3 trong 3.** Quyết định xuyên suốt nằm ở
> [bản kiến trúc tổng](2026-08-12-graph-ingest-architecture.md).
> Trước: [spec 1 — làm sạch](2026-08-12-ingest-graph-invariants-design.md),
> [spec 2 — hai kho](2026-08-12-chunk-store-provenance-design.md).
>
> **Điều kiện tiên quyết: spec 2 đã chạy xong và collection `entities` đã có vector.**
> Tầng 1 và tầng 2 không tồn tại nếu không có vector.
>
> Nguồn phương pháp: [graph_knowledge_demo.html](../../graph_knowledge_demo.html) §05.
>
> ⚠️ **Spec này chứa nhiều giả định hơn hai spec trước.** Trọng số, ngưỡng và số cặp cần
> phân xử đều **chưa đo được** cho tới khi spec 1 và 2 chạy xong. Mọi chỗ như vậy đều
> được đánh dấu, và [mục 9](#9-giả-định-phải-đo-lại-trước-khi-chốt) liệt kê đủ.

## 1. Vấn đề còn lại sau spec 1

Spec 1 dùng `canonical_key` — hạ chữ thường, bỏ `-`, `_`, `.`. Đo tại repo: xử đúng
**37/38 nhóm** với **0 lượt gọi LLM**.

Nó **không** bắt được ba loại:

| Loại | Ví dụ tại repo | Số lượng |
|---|---|---|
| Số nhiều | `Job` / `Jobs`, `LLM` / `LLMs` | 29 cặp, ≥10% trong đó là thực thể **khác nhau** |
| Viết tắt / dạng đầy đủ | `K8s` / `Kubernetes` | chưa đếm |
| Đồng nghĩa xa | `Model Serving` / `Serving Models` | chưa đếm |

Tài liệu nguồn nói đúng mức độ nghiêm trọng:

> Rút sai vài quan hệ thì bộ lọc cuối còn cứu được. Gộp trùng sai thì graph vỡ về mặt cấu trúc.

## 2. Điều kiện tiên quyết: gộp phải tách ngược được

**Không có mục này thì không mục nào khác được phép chạy.** Đây là QĐ-3 của bản kiến trúc
tổng, và là điều kiện duy nhất cho phép phán đoán chạm vào danh tính.

```json
{
  "key": "congtycophanabc",
  "id": "Công ty Cổ phần ABC",
  "aliases": ["Cty CP ABC", "ABC", "ABC JSC"],
  "merged_from": ["ent_x9", "ent_y3"],
  "merge_scores": [0.92, 0.84],
  "merge_method": ["auto", "llm_adjudicated"]
}
```

Ba trường cuối quan trọng hơn vẻ ngoài: khi phát hiện gộp sai, **tách ngược lại được**.
Không có chúng thì gộp là một chiều, và một lần gộp nhầm là hỏng vĩnh viễn.

`aliases` cũng là thứ đưa vào **sổ tay tên** của spec 1, để lượt nạp sau không sinh lại
đúng biến thể vừa gộp.

## 3. Bốn tầng, và cái đã bị đo bác bỏ

### 3.1. Tầng 1 — Khoanh vùng

Với mỗi thực thể, lấy ~20 ứng viên gần nhất từ collection `entities` của Qdrant, **lọc
theo `type` trước**.

```python
candidates = qdrant.search(
    collection_name="entities",
    query_vector=entity.embedding,
    limit=20,
    query_filter=Filter(must=[FieldCondition(key="type", match=MatchValue(value=entity.type))]),
)
```

Lọc theo loại là thứ rẻ nhất và hiệu quả nhất — người không bao giờ là tổ chức.

**Nhưng ở quy mô repo này, tầng 1 là tuỳ chọn, không bắt buộc.** Nó sinh ra để tránh
O(n²): 100.000 node → 5 tỷ cặp → 58 ngày. Repo có 878 node → 385.000 cặp → **vài giây**.

Quyết định: **cài tầng 1 nhưng đặt ngưỡng bật ở 5.000 node.** Dưới ngưỡng thì so hết, có
lọc theo `type`. Lý do: so hết cho **kết quả đúng hơn** (không bỏ sót ứng viên nào), và ở
quy mô này nó không tốn gì. Bật blocking sớm là tối ưu một thứ chưa chậm, đổi lấy nguy cơ
bỏ sót.

Nhãn `Entity` phụ (`Concept`, `Tool`…) hiện **cộng dồn** — một node mang trung bình 2,17
nhãn. Lọc theo `type` vì vậy phải dùng **giao khác rỗng** giữa hai tập nhãn, không phải
bằng nhau.

### 3.2. Tầng 2 — Chấm điểm

Ba tín hiệu độc lập, mỗi cái có một điểm mù riêng:

| Tín hiệu | Đo gì | Điểm mù |
|---|---|---|
| Giống mặt chữ | Jaro-Winkler trên `canonical_key` | Không thấy `SWE` = `Software Engineer` |
| Giống nghĩa | cosine giữa hai vector | Thấy `Google` ≈ `Apple` vì cùng là công ty công nghệ |
| Giống hàng xóm | Jaccard trên tập láng giềng trong graph | Yếu khi node còn mới, chưa có mấy quan hệ |

Công thức của tài liệu nguồn:

```python
0.35 * jaro_winkler + 0.45 * cosine + 0.20 * jaccard_neighbors
```

#### Phép đo đã bác bỏ công thức này nguyên trạng

Chấm thử trên repo — **bỏ số hạng nghĩa** vì chưa có vector, chuẩn hoá lại hai số hạng
còn lại — đối chiếu với bộ nhãn 72 cặp *nên gộp* / 473 cặp *không nên gộp*:

| | cặp nên gộp | cặp không nên gộp |
|---|---|---|
| Hàng xóm giao = 0 | **81%** | 91% |
| Cả hai đầu bậc ≥ 3 | 9% | 13% |
| Đạt ngưỡng tự gộp ≥ 0,95 | **0** | 0 |

Và các cặp bị chấm **cao nhất** lại toàn là cặp không nên gộp:

```
0,93  lex=0,89  ctx=1,00   'Docker'    <-> 'Docker Compose'
0,93  lex=0,88  ctx=1,00   'Setup.cfg' <-> 'Setup.py'
0,90  lex=0,85  ctx=1,00   'Semi-Structured Data' <-> 'Structured Data'
0,89  lex=0,84  ctx=1,00   'Gpt-3.5-Turbo-0613' <-> 'Gpt-4-0613'
```

**Trên graph thưa, Jaccard hàng xóm là nhiễu chứ không phải tín hiệu.** Bậc trung bình
2,5; hai node bậc 1 cùng nối tới một node thứ ba cho Jaccard = 1,00 — trùng hợp, không
phải bằng chứng. Ví dụ minh hoạ của tài liệu nguồn (`ABC` vs `Ngân hàng ABC`) dùng thực
thể có láng giềng phong phú, nên tín hiệu này ở đó có nghĩa.

#### Cách xử lý

**Chặn theo bậc:** tín hiệu hàng xóm chỉ được tính khi **cả hai đầu có bậc ≥ 3**. Dưới
ngưỡng đó, trọng số của nó được **chia lại cho hai tín hiệu kia theo tỉ lệ**, thay vì để
số hạng bằng 0 kéo tổng điểm xuống dưới mọi ngưỡng — đúng lỗi mà phép đo trên phơi ra
(trần điểm chỉ còn 0,64 khi `ctx = 0`).

```
nếu bậc(a) >= 3 và bậc(b) >= 3:  0.35*lex + 0.45*sem + 0.20*ctx
ngược lại:                        0.44*lex + 0.56*sem
```

**Trọng số phải chấm lại, không bê nguyên.** Quy trình bắt buộc trước khi chốt:

1. Chạy spec 1 và 2 xong, có vector.
2. Chấm lại toàn bộ bộ nhãn (72 cặp nên gộp / 473 cặp không nên gộp) với đủ ba tín hiệu.
3. Quét trọng số và ngưỡng, chọn bộ **tối đa hoá số cặp phân tách đúng**, ưu tiên tránh
   dương tính giả hơn tránh âm tính giả — vì gộp sai đắt hơn không gộp.
4. Ghi bộ số thắng cuộc vào spec này kèm bảng kết quả.

Bộ nhãn đã có sẵn và **không cần soạn tay**: nhóm `canonical_key` là nhãn dương, cặp
số nhiều đã kiểm tay là nhãn hỗn hợp, 468 cặp bao hàm nhau là nhãn âm.

### 3.3. Tầng 3 — Gom cụm, và cái bẫy bắc cầu

Tầng 2 cho điểm của từng **cặp**. Nhưng quyết định gộp là quyết định về **nhóm**.

```
Công ty CP ABC ──0,92── ABC ──0,93── Ngân hàng ABC
        └────────────── 0,61 ──────────────┘
                 hai đầu chuỗi rất xa nhau
```

Suy luận *"A giống B, B giống C, vậy A giống C"* đúng với quan hệ **bằng nhau**, sai với
quan hệ **giống nhau**. Thuật toán gom cụm liên thông chạy thẳng sẽ mắc lỗi này.

Hậu quả không dừng ở ba node: chuỗi nối tiếp sẽ nuốt dần cả ngành —
`ABC → Ngân hàng ABC → Ngân hàng XYZ → …` cho tới khi có một siêu node "ngân hàng" chứa
mọi tổ chức tài chính.

**Chọn cách giữa trong ba cách của tài liệu nguồn: kiểm tra chéo trong cụm.**

| Cách | Đánh giá |
|---|---|
| Cắt liên kết yếu trước (chỉ giữ cạnh ≥ 0,90) | Rẻ nhưng thô — cắt luôn cặp 0,84 vốn đúng ra phải gộp |
| **Kiểm tra chéo trong cụm** | Gom sơ bộ, rồi kiểm mọi cặp bên trong; cặp yếu nhất dưới ngưỡng thì tách cụm. **Bắt đúng ví dụ trên** |
| Louvain trên đồ thị tương đồng | Tối ưu mật độ nội cụm nên không tạo cụm hình chuỗi, nhưng thêm thư viện đồ thị |

Lý do chọn: đủ chặt, dễ hiểu, dễ tìm lỗi, không thêm thư viện. Repo hiện không có
`networkx` hay `igraph`, và thêm chỉ để chạy Louvain trên 878 node là không đáng.

**Chốt chặn hậu nghiệm:** sau khi gom cụm, cụm nào có hơn **5 thành viên** thì **không tự
gộp** mà đẩy hết sang tầng 4. Cụm lớn là dấu hiệu của chuỗi bắc cầu, và đó là chế độ hỏng
đắt nhất. Ngưỡng 5 là giả định — xem [mục 9](#9-giả-định-phải-đo-lại-trước-khi-chốt).

### 3.4. Tầng 4 — Phân xử

| Điểm | Xử lý | Ai quyết | Chi phí |
|---|---|---|---|
| ≥ 0,95 | Gộp tự động | máy | 0 |
| 0,85 – 0,95 | Đưa lên phân xử | LLM mạnh hơn, hoặc người | 1 lượt gọi |
| < 0,85 | Không gộp | máy | 0 |

**Đây là chỗ LLM được phép phán đoán danh tính**, và là câu trả lời cho đề xuất agentic
đã bàn suốt quá trình thiết kế. Nó bị chặn cả bốn phía: chỉ dải hẹp, có ngữ cảnh đầy đủ,
ghi lại `merge_method`, và tách ngược được.

**Điểm mấu chốt: đưa cả ngữ cảnh vào, đừng chỉ đưa hai cái tên.**

```
Hai thực thể sau có phải cùng một đối tượng không?

A: {a.display_id}
   Mô tả:      {a.descriptions[:3]}
   Xuất hiện:  {a.chunk_texts[:3]}        <- nguyên văn, nhờ spec 2
   Quan hệ:    {a.top_relations[:5]}

B: {b.display_id}
   Mô tả:      {b.descriptions[:3]}
   Xuất hiện:  {b.chunk_texts[:3]}
   Quan hệ:    {b.top_relations[:5]}

Trả lời: yes / no / unsure — kèm một câu lý do.
```

Dòng `Xuất hiện` là lý do spec 3 phải đứng sau spec 2: không có kho chunk thì không có
nguyên văn để đưa vào, và LLM phải phán chỉ dựa trên tên cộng mô tả.

`unsure` **không phải thất bại**. Nó đi vào hàng chờ người xem, và quyết định của người
được ghi vào `entity_aliases.yaml` — cùng file mà spec 1 đã dựng. Quyết định của người
luôn thắng quyết định của máy, và được đọc lại ở mọi lượt nạp sau.

**Ước lượng chi phí: 30–50 lượt gọi, chạy một lần** sau khi nạp xong — không phải mỗi
chunk. Đây là giả định dựa trên 29 cặp số nhiều đã biết cộng dự phòng; số thật chỉ biết
sau khi spec 1 chạy và ta thấy còn bao nhiêu cặp rơi vào dải 0,85–0,95.

## 4. Chạy lúc nào

**Gộp trùng phải chạy ngay trong lượt nạp, không chờ gom lô.**

Lý do từ tài liệu nguồn: nếu để dồn, một thực thể mới kịp tạo hàng chục quan hệ gắn vào
node sai, và lúc gộp phải đi sửa cả các quan hệ đó.

Nhưng tầng 4 gọi LLM, và gọi giữa lượt nạp thì nhân đôi thời gian. **Chia đôi:**

| Tầng | Chạy khi nào |
|---|---|
| Tra sổ tay + `canonical_key` (spec 1) | **trong lượt nạp**, mỗi chunk — rẻ, không I/O |
| Tầng 1–3 | **cuối lượt nạp**, một lần trên toàn bộ tập node |
| Tầng 4 | **cuối lượt nạp**, sau tầng 3, chỉ cho dải lưng chừng |

Tài liệu nguồn cũng gợi ý đúng cách tra rẻ: *"Giữ một bảng tra từ tên gọi khác sang bản
chuẩn trong bộ nhớ để tra trước — chỉ khi trượt mới cần tìm kiếm vector."* Đó chính là
sổ tay tên của spec 1, với `aliases` bổ sung vào sau mỗi lần gộp.

## 5. Tiếng Việt

Tài liệu nguồn §06 nêu ba thứ **hỏng mà không báo lỗi**. Cả ba đều áp vào repo này vì
corpus là tiếng Việt.

### 5.1. Dấu tiếng Việt có hai cách mã hoá

Chữ `ế` lưu được theo hai kiểu (dựng sẵn / tổ hợp). Nhìn giống hệt nhau, nhưng máy coi là
hai chuỗi khác nhau và **mọi phép so khớp thất bại im lặng**.

**Chốt: chuẩn hoá Unicode NFC ngay trong `canonical_key`**, trước mọi phép so sánh. Một
dòng `unicodedata.normalize("NFC", s)`, nhưng bỏ quên thì hỏng cả hệ.

Đây là thay đổi thuộc spec 1 về mặt vị trí code, nhưng nêu ở đây vì nó là điều kiện để
tầng 2 chấm điểm đúng. Ghi chéo vào spec 1 lúc triển khai.

### 5.2. Tên có dấu và không dấu

`Nguyễn Văn Bình` và `Nguyen Van Binh` là một người.

**Chốt: giữ bản có dấu làm `id` hiển thị** (đảm bảo chính xác), đồng thời sinh thêm
**khoá dò tìm không dấu** (đảm bảo tìm được). Lưu cả hai — khoá không dấu vào `aliases`.

**Không dịch tên riêng.** Dịch làm mất thông tin và không kiểm tra ngược được.

### 5.3. Ranh giới từ

`Đại học Quốc gia` trong mắt máy là bốn từ rời, nhưng là một tên riêng.

**Quyết định: không thêm công cụ tách từ.** Lý do: repo dùng LLM để trích xuất chứ không
dùng mô hình NER tiếng Việt, mà LLM xử lý ranh giới từ tốt. Cảnh báo trong tài liệu nguồn
nhắm vào các mô hình tiếng Việt bắt buộc đầu vào đã tách từ sẵn — repo không dùng loại đó.

Ghi lại để khi nào thêm mô hình NER thì biết đây là điều kiện bắt buộc.

## 6. Báo cáo

```json
{
  "er_candidates_scored": 3841,
  "er_auto_merged": 62,
  "er_adjudicated": 34,
  "er_llm_yes": 21,
  "er_llm_no": 9,
  "er_llm_unsure": 4,
  "er_clusters_split_by_crosscheck": 3,
  "er_clusters_oversized_deferred": 1,
  "er_pending_human": 4
}
```

`er_clusters_split_by_crosscheck` là con số cho biết chốt chặn bắc cầu ở tầng 3 **có thật
sự làm việc** hay chỉ nằm đó. Bằng 0 liên tục nghĩa là hoặc dữ liệu không có chuỗi bắc
cầu, hoặc ngưỡng đặt sai — cả hai đều đáng biết.

## 7. Bất biến bổ sung

Nối tiếp bảy bất biến của spec 1:

| | Bất biến | Chốt chặn | Kiểm bằng |
|---|---|---|---|
| **I8** | Mọi phép gộp tách ngược được | `merged_from`, `merge_scores`, `merge_method` | truy vấn: mọi node có `merged_from` đều có đủ ba trường, độ dài khớp nhau |
| **I9** | Không cụm nào vượt ngưỡng mà tự gộp | chốt chặn tầng 3 | bộ đếm `er_clusters_oversized_deferred` |
| **I10** | Quyết định của người thắng quyết định của máy | `entity_aliases.yaml` đọc **sau** tầng 4 | truy vấn: mọi cặp trong file đều cùng `key` trong graph |

## 8. Rủi ro

| Rủi ro | Mức | Giảm thiểu |
|---|---|---|
| Trọng số mượn từ tài liệu nguồn không hợp graph này | **Cao — đã đo thấy** | Bắt buộc chấm lại trên bộ nhãn trước khi chốt, [mục 3.2](#32-tầng-2--chấm-điểm) |
| Gộp bắc cầu tạo siêu node | Cao | Kiểm tra chéo trong cụm + chặn cụm quá lớn + `er_clusters_split_by_crosscheck` |
| LLM tầng 4 phán sai | Trung bình | Chỉ dải hẹp; `merge_method` ghi lại; I8 cho phép tách ngược |
| Tín hiệu hàng xóm vô dụng trên graph thưa | **Cao — đã đo thấy** | Chặn theo bậc ≥ 3, chia lại trọng số |
| Embedding tiếng Việt kém | Trung bình | Đo trên bộ nhãn; nếu cosine không phân tách được thì hạ trọng số nghĩa, nâng mặt chữ |
| Chi phí tầng 4 vượt ước lượng | Thấp | Đếm số cặp trong dải trước khi gọi; vượt ngưỡng thì dừng và báo |

## 9. Giả định phải đo lại trước khi chốt

Spec này có nhiều giả định hơn hai spec trước, vì nó phụ thuộc kết quả của chúng. Liệt kê
đủ để không chỗ nào lẫn thành sự thật đã kiểm chứng:

| # | Giả định | Đo bằng | Khi nào |
|---|---|---|---|
| 1 | Trọng số `0.35 / 0.45 / 0.20` | Quét trên bộ nhãn 72 + 473 cặp | sau spec 2 |
| 2 | Ngưỡng `0,95` và `0,85` | Cùng phép quét trên | sau spec 2 |
| 3 | Ngưỡng bậc ≥ 3 để bật tín hiệu hàng xóm | Quét bậc 2/3/5 trên bộ nhãn | sau spec 2 |
| 4 | Cụm quá 5 thành viên là bất thường | Phân bố kích thước cụm ở lượt chạy đầu | sau tầng 3 lần đầu |
| 5 | 30–50 cặp rơi vào dải phân xử | Đếm thực tế sau spec 1 | sau spec 1 |
| 6 | `gemini-embedding-001` phân tách tốt tiếng Việt | cosine trên bộ nhãn | sau spec 2 |
| 7 | Bỏ tầng 1 dưới 5.000 node là an toàn | Đo thời gian so hết trên 878 node | ngay khi triển khai |

**Không giả định nào trong bảng này được phép đi vào code mà chưa đo.** Số đo thay thế
giả định, và bảng này được cập nhật tại chỗ khi có số thật.
