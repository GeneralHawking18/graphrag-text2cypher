# GraphRAG — tài liệu tham chiếu

> Mọi con số và mô tả trong tài liệu này đều lấy từ nguồn chính thức được dẫn ở
> [mục 6](#6-nguồn), hoặc từ phép đo trên chính repo này (được ghi rõ là "đo tại repo").
> Chỗ nào tôi chưa kiểm chứng thì có ghi "chưa kiểm chứng".
>
> Thuật ngữ tiếng Anh không dịch: xem [từ điển thuật ngữ](superpowers/THUAT-NGU.md).

## 1. GraphRAG là gì, và tại sao có hai họ

RAG thông thường tìm kiếm bằng **độ giống vector**: cắt tài liệu thành đoạn, embed,
câu hỏi cũng embed, lấy các đoạn gần nhất. Nó trả lời tốt câu hỏi *cục bộ* — thứ mà
đáp án nằm gọn trong một hai đoạn văn.

Nó thất bại ở câu hỏi *toàn cục*: "chủ đề chính của toàn bộ tài liệu là gì?". Không
đoạn nào chứa đáp án, vì đáp án là tính chất của **cả tập hợp**. Đó là bài toán mà
paper GraphRAG đặt ra và gọi là *query-focused summarization*.

GraphRAG giải bằng cách dựng một **đồ thị tri thức** từ tài liệu rồi truy vấn trên đồ
thị đó. Nhưng chữ "GraphRAG" bị dùng cho hai kiến trúc khác nhau, và lẫn hai cái là
nguồn nhầm lẫn phổ biến nhất:

| | **Họ 1 — Text-to-Cypher** | **Họ 2 — GraphRAG kiểu Microsoft** |
|---|---|---|
| Tìm kiếm bằng | LLM viết truy vấn (Cypher) rồi chạy trên graph | Vector similarity + lan toả trên graph + map-reduce |
| Có embedding không | **Không** | **Có** — ba loại (xem mục 2) |
| Văn bản gốc | Bị bỏ sau khi trích xuất | **Được giữ và embed** |
| Trả lời câu toàn cục | Kém — Cypher không tổng hợp được toàn tập | Tốt — đó là mục tiêu thiết kế |
| Điểm mạnh | Câu hỏi có cấu trúc, đếm, lọc, nhiều bước quan hệ | Câu hỏi mở, tổng hợp, chủ đề |
| **Repo này** | ✅ đang ở đây | ❌ |

Cả hai đều là GraphRAG. Chọn họ nào là **quyết định thiết kế**, không phải chuyện đúng
sai. Nhưng phải biết mình đang ở đâu, vì giới hạn của hai họ khác nhau.

## 2. Pipeline chuẩn (Microsoft GraphRAG), theo thứ tự

### Giai đoạn dựng chỉ mục (index)

**① Cắt tài liệu thành text unit.** Đo bằng **token**, không phải ký tự. Mặc định
**1.200 token**, cấu hình được. Tài liệu chính thức nói rõ đánh đổi: chunk lớn hơn thì
**giảm chất lượng** nhưng **tăng tốc độ**.

**② Trích xuất thực thể và quan hệ.** LLM đọc từng text unit, trả về thực thể
(`title`, `type`, `description`) và quan hệ (`source`, `target`, `description`).

**③ Gộp các đồ thị con.** Thực thể **cùng `title` VÀ cùng `type`** được gộp, và
`description` của chúng được **thu vào một mảng** — không phải ghi đè. Quan hệ gộp theo
cùng nguyên tắc.

**④ Tóm tắt mô tả.** LLM nén mảng `description` đó thành **một** mô tả cho mỗi thực
thể và mỗi quan hệ.

**⑤ Phát hiện cộng đồng.** Thuật toán **Hierarchical Leiden**, phân cụm đệ quy cho tới
khi cụm đủ nhỏ. Rồi LLM viết **báo cáo cộng đồng** cho từng cụm, và tóm tắt lại lần
nữa thành bản ngắn.

**⑥ Sinh embedding.** **Ba loại**: nội dung text unit, mô tả thực thể, và nội dung báo
cáo cộng đồng. Tất cả ghi vào vector store.

Điểm cần nhớ ở giai đoạn này: **text unit được lưu lại**, vừa để trích xuất vừa làm
**nguồn dẫn chứng** (provenance). Graph là *mục lục* cho văn bản, không phải bản thay
thế văn bản.

### Giai đoạn truy vấn (query)

| Chế độ | Lấy dữ liệu gì | Dùng cho câu hỏi nào |
|---|---|---|
| **Local search** | Vector similarity tìm thực thể khớp, kết hợp tri thức từ graph **và đoạn văn bản gốc** | Về một thực thể cụ thể |
| **Global search** | **Map-reduce** trên toàn bộ báo cáo cộng đồng | Cần hiểu cả tập dữ liệu. Rất tốn tài nguyên |
| **DRIFT search** | Mở rộng local search: dùng thông tin cộng đồng để **tách câu hỏi thành các câu hỏi con** rồi mới truy | Cần rộng hơn local nhưng rẻ hơn global |
| **Basic search** | RAG vector thuần: top-k text unit, **không** dùng graph | Làm mốc so sánh |

## 3. Repo này có gì và thiếu gì

Repo dùng **họ 1**: `condense_question` → `generate_cypher` → `execute_cypher` →
`synthesize_answer` (xem `services/chat-service/.../langgraph/chat_graph.py`).

| Thành phần chuẩn | Repo này | Hệ quả |
|---|---|---|
| ① Cắt text unit | ✅ theo header + sàn + trần **ký tự** | Đo bằng ký tự chứ không token; 6.000 ký tự ≈ 1.500 token, cùng cỡ với mặc định 1.200 |
| ② Trích thực thể + quan hệ | ✅ | |
| ③ Gộp, thu `description` vào mảng | ⚠️ **gộp node đúng nhưng `description` bị GHI ĐÈ** | Thực thể xuất hiện ở 10 file chỉ giữ mô tả của file cuối. `source_files` đã được gộp đúng, `description` thì chưa |
| ④ Tóm tắt mô tả | ❌ | Không có bước nén mô tả |
| ⑤ Cộng đồng + báo cáo | ❌ | **Không trả lời được câu hỏi toàn cục** |
| ⑥ Embedding (3 loại) | ❌ | Không có tra thực thể gần đúng; đang chữa tạm bằng `CONTAINS` trong prompt Cypher |
| Lưu text unit | ❌ | **Chi tiết không được trích ra là mất vĩnh viễn** |
| Dẫn nguồn | ⚠️ chỉ tới mức **file** (`source_files`) | Không chỉ được đúng đoạn văn |

Hai dòng in đậm là giới hạn đáng kể nhất, và chúng cùng một gốc: **không giữ văn bản
gốc**. Ví dụ đo tại repo: tài liệu `01-product-design.md` ghi ràng buộc độ trễ
`<100ms`; nếu extractor không nhét con số đó vào một `description` nào thì không truy
vấn Cypher nào cứu được.

Cách chuẩn để bù, đúng như mục ② + ⑥ của pipeline chuẩn:

```
(:Chunk {text: "...toàn văn đoạn...", index: 3})
   ▲ MENTIONED_IN
(:Entity {id: "Latency"})
```

Truy vấn graph tìm thực thể → lần sang `:Chunk` → đưa **văn bản gốc** vào prompt trả
lời. Đây là điều làm local search của Microsoft mạnh hơn Cypher thuần.

## 4. Chia chunk: một con số không phục vụ được hai vai trò

Khi text unit **được lưu và được lấy ra** (họ 2), nó đóng hai vai trò đòi hỏi trái
ngược nhau:

| Vai trò | Muốn chunk thế nào | Vì sao |
|---|---|---|
| **Cửa sổ trích xuất** | To, chồng lấp nhiều | Một quan hệ chỉ trích được nếu **cả hai đầu và câu nối** nằm trong cùng một cửa sổ |
| **Đơn vị tìm kiếm** | Nhỏ, không chồng lấp | Embedding của đoạn dài bị loãng; trả về đoạn dài làm prompt trả lời nhiễu |

Tài liệu chính thức nói đúng điều này ở dạng ngắn: chunk lớn hơn giảm chất lượng, tăng
tốc độ. Cách xử lý trưởng thành là **dẫn xuất hai lần từ cùng tài liệu**, không dùng
một `chunk_size` cho cả hai.

Ba lực chi phối cửa sổ trích xuất:

1. **Mất ở biên** — quan hệ bị cắt qua hai cửa sổ thì vô hình.
2. **Loãng chú ý** — cửa sổ càng to, LLM trả về càng ít quan hệ trên mỗi đơn vị văn bản.
3. **Chi phí** — một cửa sổ là một lượt gọi LLM.

Cửa sổ to hơn chữa lực 1 nhưng làm nặng lực 2. **Chồng lấp** chữa lực 1 mà không chạm
lực 2, chỉ tốn lực 3.

Phát biểu chặt: cửa sổ rộng `W`, bước nhảy `S`. Mọi sự thật có độ dài văn bản `≤ W − S`
thì **chắc chắn** nằm trọn trong một cửa sổ nào đó.

Với repo này, chồng lấp còn rẻ hơn bình thường: `id` là khoá danh tính và Cypher dùng
`MERGE`, nên **một sự thật bị trích hai lần vẫn chỉ vào graph một lần** (đo tại repo:
hai node `TensorFlow` trùng đã gộp về một). Ở RAG thường thì chồng lấp làm giảm
precision khi tìm kiếm — ở đây không.

## 5. Những con số đo tại repo này

Đo trên tài liệu mẫu 7 dòng có 13 quan hệ tham chiếu soạn tay, chấm theo **cặp thực
thể** (bỏ qua tên quan hệ, vì tên do LLM tự đặt nên so khớp đúng tên sẽ phạt oan):

| Model | Thời gian/chunk | Recall thực thể | Precision cặp | Recall cặp | Cạnh mồ côi |
|---|---|---|---|---|---|
| `gemini-3.6-flash` | 13–15s | 1.00 | 1.00 | 0,92 → **1.00** | 0 |
| `gemini-3.5-flash` | 10–14s | 1.00 | 1.00 | 0,92 → 1.00 | 0 |
| `gemini-3.5-flash-lite` | **3–4s** | 1.00 | 1.00 | 0,77–0,92 | 0 |
| `gemma-4-31b-it` | 28s | 1.00 | 0,92 | 0,92 | 0 |
| `gemini-2.5-flash` | 19–21s | 1.00 | **0,50** | 0,77 | 0 |
| `qwen3:4b` local, tắt suy nghĩ | 14s | 0,77 | 0,88 | 0,54 | 1 |
| `qwen2.5:7b` local | 20–25s | 0,54 | 1.00 | 0,38 | 2 |
| `gemma-4-26b-a4b-it` | 15s | 0,38 | **0,17** | **0,08** | **4/6 cạnh** |

Ba điều rút ra:

- **Model mới hơn không tự nhiên tốt hơn.** `gemini-2.5-flash` trích 21 node cho một
  tài liệu 7 dòng — precision cặp 0,50, tức một nửa quan hệ nó bịa.
- **Self-host không thắng ở đây.** Trên M1 Max 64GB, model local tốt nhất vẫn chậm hơn
  cloud và recall kém hơn hẳn. Nút thắt của cloud là hạn mức request/phút, không phải
  năng lực model.
- **Gemma qua API không làm được structured output.** `gemma-4-26b-a4b-it` sinh 4 trong
  6 cạnh là **mồ côi** — trỏ tới thực thể nó không khai báo, nên bị bỏ **im lặng** lúc
  lưu vì `MATCH` không tìm thấy đầu mút.

Đo về chia chunk, trên ba hình dạng tài liệu khác nhau:

| Bộ tài liệu | Không có sàn kích thước | Có sàn 1.500 |
|---|---|---|
| course (23 md, nhiều code) | 480 chunk, nhỏ nhất 35 ký tự, **9% dưới 300** | **115 chunk, nhỏ nhất 607, 0%** |
| docs repo (văn xuôi) | 574 chunk, nhỏ nhất 78, **12% dưới 300** | **115 chunk, nhỏ nhất 296, 1%** |
| text thuần 1KB | **2 chunk** | **1 chunk** |

Sàn kích thước làm **giảm** số lượt gọi LLM đồng thời **loại sạch** chunk vụn. Chunk
vụn vừa tốn trọn một lượt gọi vừa làm mọi quan hệ nó tham gia trở nên vô hình.

Đo về schema đưa vào prompt sinh Cypher, trên đồ thị 878 node / 912 quan hệ:

| | Trước | Sau |
|---|---|---|
| Số loại quan hệ | **177** (do LLM tự đặt tên) | đóng còn 15 tên |
| Kích thước schema | 2.282 dòng, **~21.300 token** | ~40 dòng, ~1.000 token |
| Thời gian mỗi lượt chat | **36 giây** | vài giây |

`Neo4jGraph.schema` liệt kê mọi **tổ hợp** `(:Label)-[:REL]->(:Label)`, nên nó bùng nổ
theo số loại quan hệ nhân số label. Với hạn mức 16.000 token đầu vào mỗi phút của
`gemma-4-31b`, schema 21.300 token khiến nó **không trả lời nổi một câu nào**.

## 6. Nguồn

- Paper gốc: Edge, Trinh, Cheng, Bradley, Chao, Mody, Truitt, Metropolitansky, Ness,
  Larson (Microsoft) — [*From Local to Global: A Graph RAG Approach to Query-Focused
  Summarization*, arXiv:2404.16130](https://arxiv.org/abs/2404.16130)
- Pipeline dựng chỉ mục:
  [microsoft.github.io/graphrag — Default Dataflow](https://microsoft.github.io/graphrag/index/default_dataflow/)
- Các chế độ truy vấn:
  [microsoft.github.io/graphrag — Query Overview](https://microsoft.github.io/graphrag/query/overview/)
- Cài đặt mã nguồn mở: [aka.ms/graphrag](https://aka.ms/graphrag)
- Bài blog Microsoft Research:
  [GraphRAG: Unlocking LLM discovery on narrative private data](https://www.microsoft.com/en-us/research/blog/graphrag-unlocking-llm-discovery-on-narrative-private-data/)
