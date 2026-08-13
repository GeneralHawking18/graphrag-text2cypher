# Ingest 02 — Hai kho và xuất xứ tới mức đoạn văn

> **Spec 2 trong 3.** Quyết định xuyên suốt nằm ở
> [bản kiến trúc tổng](2026-08-12-ingest-00-kien-truc-tong.md).
> Trước: [spec 1 — làm sạch](2026-08-12-ingest-01-lam-sach-design.md).
> Sau: [spec 3 — gộp trùng](2026-08-12-ingest-03-gop-trung-design.md).
>
> **Điều kiện tiên quyết: spec 1 đã chạy xong và graph đã sạch danh tính.** Gắn con trỏ
> vào một graph còn 38 nhóm node vỡ chỉ nhân rộng cái vỡ — cùng một thực thể tồn tại hai
> node, mỗi node giữ một nửa số con trỏ.
>
> Nguồn phương pháp: [graph_knowledge_demo.html](../../graph_knowledge_demo.html) §04.

## 1. Vấn đề

Repo hiện **vứt bỏ văn bản gốc** sau khi trích xuất. `GRAPHRAG.md` §3 đã ghi hệ quả:

> Chi tiết không được trích ra là mất vĩnh viễn.

Ví dụ đo tại repo: `01-product-design.md` ghi ràng buộc độ trễ `<100ms`. Nếu extractor
không nhét con số đó vào một `description` nào thì **không truy vấn Cypher nào cứu được**.

Xuất xứ hiện chỉ tới **mức file** (`source_files`). Khi thấy một quan hệ bịa trong graph,
không có cách nào lần về đoạn văn đã đẻ ra nó — chỉ biết nó đến từ một file dài 20KB.

## 2. Phạm vi

**Trong phạm vi:**

- Lưu nguyên văn từng chunk vào **Qdrant**, kèm vector
- Gắn `chunk_id` vào mọi node và mọi quan hệ trong Neo4j
- Sinh **embedding cho thực thể** (không chỉ cho chunk) — đây là đầu vào bắt buộc của spec 3
- Cắt mẩu **hai lần từ cùng tài liệu**, hai kích thước cho hai vai trò
- Đường lấy nguyên văn về cho `chat-service`
- Phép đếm con trỏ hư (`dangling pointer`)

**Ngoài phạm vi:**

| Hạng mục | Lý do |
|---|---|
| Phát hiện cộng đồng, tóm tắt cụm (bước 08) | Tài liệu nguồn khuyên bỏ tới khi đo được nhu cầu câu hỏi tổng quan |
| Đổi `chat-service` sang local search kiểu Microsoft | Spec này chỉ **mở đường**: cung cấp API lấy nguyên văn. Dùng nó thế nào là việc riêng |
| Gộp trùng tầng 1–4 | [spec 3](2026-08-12-ingest-03-gop-trung-design.md) |

## 3. Kiến trúc hai kho

```
                    chunk_0412 · 08-experiment-tracking.md
                    "MLflow lưu artifact lên S3."
                             │
              ┌──────────────┴──────────────┐
              ▼                             ▼
      rút thực thể + quan hệ         lưu nguyên văn + vector
              │                             │
   ┌──────────▼──────────┐      ┌───────────▼───────────┐
   │  NEO4J              │      │  QDRANT               │
   │  (:Entity {key})    │      │  id: chunk_0412       │
   │    -[:USES {        │      │  text: "MLflow lưu…"  │
   │       chunk_ids     │      │  vector: [0.12, …]    │
   │    }]->             │      │  payload: file, index │
   └─────────────────────┘      └───────────────────────┘
              └──────── chunk_0412 ────────┘
                     sợi dây duy nhất
```

**Kho graph không lưu một chữ nào của tài liệu.** Nó lưu cấu trúc và con trỏ.

### 3.1. Lúc ghi vào

Một chunk đi vào hai nhánh **song song**:

- Nhánh trái: trích xuất → Normalize → Resolve → `MERGE` vào Neo4j, mỗi node và mỗi quan
  hệ gộp thêm `chunk_id` vào danh sách `chunk_ids` (dùng lại `_list_merge` của spec 1)
- Nhánh phải: sinh embedding, `upsert` vào Qdrant với `id` **đúng bằng** `chunk_id` đó

### 3.2. Lúc đọc ra

Đi trên graph trả về **danh sách mã đoạn**, không phải văn bản. Cầm danh sách sang Qdrant
lấy nguyên văn, rồi mới đưa cho LLM trả lời.

### 3.3. Vì sao vòng vèo thay vì lưu chữ thẳng vào Neo4j

| Lý do | Cụ thể |
|---|---|
| Không nhân đôi dữ liệu | Chữ nằm một chỗ. Đổi cách cắt mẩu thì chỉ Qdrant dựng lại, graph không đụng tới |
| Truy vết được lỗi | Thấy một quan hệ bịa, `chunk_id` chỉ đúng đoạn văn đẻ ra nó. Không có trường này thì có một quan hệ sai lơ lửng và không biết sửa từ đâu |
| Mở đường tìm kiếm vector | Qdrant có sẵn thì tra thực thể gần đúng và local search về sau đều dùng lại được |

**Rủi ro đi kèm, phải nói rõ:** đây là **con trỏ**, không phải khoá ngoại. Xoá dữ liệu
trong Qdrant mà quên dọn graph sẽ cho `chunk_id` trỏ vào hư không — *dangling pointer*.
Neo4j không thể chặn việc này. Chốt chặn duy nhất là [phép đếm định kỳ](#7-phép-đếm-con-trỏ-hư).

## 4. Cắt mẩu hai lần

`GRAPHRAG.md` §4 đã phát biểu vấn đề: một con số không phục vụ được hai vai trò.

| Vai trò | Muốn chunk thế nào | Vì sao |
|---|---|---|
| **Cửa sổ trích xuất** | to, chồng lấp nhiều | Quan hệ chỉ trích được nếu **cả hai đầu và câu nối** nằm trong cùng cửa sổ |
| **Đơn vị tìm kiếm** | nhỏ, không chồng lấp | Embedding của đoạn dài bị loãng; trả đoạn dài về làm prompt nhiễu |

**Quyết định: dẫn xuất hai lần từ cùng tài liệu.**

| | Cửa sổ trích xuất | Đơn vị tìm kiếm |
|---|---|---|
| Kích thước | **800 từ** (theo tài liệu nguồn) | 300–400 từ |
| Chồng lấp | 15% | 0 |
| Đo bằng | **token**, không phải ký tự | token |
| Đi đâu | LLM trích xuất | Qdrant |

**Đổi đơn vị đo từ ký tự sang token** là thay đổi có hệ quả: `CHUNK_SIZE=6000` ký tự hiện
tại ≈ 1.500 token ≈ 1.100 từ. Tài liệu nguồn đo được **mẩu 600 từ cho ra gần gấp đôi số
thực thể so với mẩu 2.400 từ** — mẩu càng dài LLM càng lười, chỉ nhặt cái nổi bật.

**Nhưng con số 800 từ là giả định chưa kiểm chứng trên corpus này.** Phải đo bằng
`bench_chunk_model.py` sẵn có: chạy 400 / 800 / 1.200 từ trên ba tài liệu, so số thực thể
và số quan hệ trên mỗi 1.000 từ văn bản. Ghi số vào spec trước khi chốt.

### 4.1. Sàn kích thước vẫn giữ

Cơ chế `_merge_small` của spec 1 không đổi, chỉ đổi đơn vị sang token. Đo tại repo: sàn
này giảm 480 chunk xuống 115 và xoá sạch chunk vụn — mỗi chunk vụn tốn trọn một lượt gọi
LLM mà gần như không có thông tin.

## 5. Hình dạng dữ liệu

### 5.1. Qdrant — hai collection

| Collection | Một điểm là gì | Dùng cho |
|---|---|---|
| `chunks` | một đơn vị tìm kiếm | lấy nguyên văn theo `chunk_id`; local search về sau |
| `entities` | một thực thể (embed từ `id` + `descriptions`) | **tầng 1 và tầng 2 của spec 3** |

```
chunks:
  id:      "chunk_0412"                    <- đúng giá trị nằm trong Neo4j
  vector:  [...]
  payload: {text, source_file, index, token_count}

entities:
  id:      "<key>"                          <- đúng `Entity.key` trong Neo4j
  vector:  [...]
  payload: {display_id, type, degree}
```

`entities` tồn tại **chỉ để phục vụ spec 3**. Nêu ở đây vì nó phải được sinh trong cùng
lượt nạp, không phải một pha riêng chạy sau.

### 5.2. Neo4j — thêm một trường

```cypher
MERGE (n:Entity {key: $key})
SET n.chunk_ids = <gộp vào danh sách, không trùng>   -- dùng lại _list_merge của spec 1
```

Quan hệ cũng vậy. Không có trần số lượng: `chunk_ids` là **bằng chứng**, cắt bớt bằng
chứng là vi phạm QĐ-5 (không gì bị loại trong im lặng). Node `Python` bậc 41 xuất hiện ở
nhiều chunk thì giữ đủ.

### 5.3. Mô hình embedding

`gemini-embedding-001` qua `langchain-google-genai` — cùng nhà cung cấp đã dùng, không
thêm khoá API mới.

Chi phí: ~115 chunk + ~640 thực thể ≈ 755 lượt embedding cho một lượt nạp đầy đủ.
Embedding rẻ và nhanh hơn sinh văn bản nhiều lần, nhưng **vẫn tính vào hạn mức
request/phút** — nút thắt thật của repo. Phải gọi **theo lô**, không từng cái một.

## 6. Thay đổi ở `chat-service`

Spec này chỉ **mở đường**, không đổi cách chat trả lời.

Thêm một interface ở tầng domain:

```python
class IChunkStore(Protocol):
    async def fetch_texts(self, chunk_ids: list[str]) -> dict[str, str]: ...
```

Hiện thực bằng Qdrant, đặt ở `infrastructure/repositories/`. Tuân đúng ranh giới hiện có
của repo: tầng AI biết LangChain nhưng **không được biết DB client** — cùng lý do
`Neo4jSchemaProvider` tồn tại.

Node `synthesize_answer` được **quyền** gọi nó để lấy nguyên văn kèm vào prompt. Bật hay
không là quyết định riêng, có cờ, và đo bằng bộ câu hỏi ở [mục 8](#8-đo-lường).

## 7. Phép đếm con trỏ hư

Chạy cuối mỗi lượt nạp, và theo lịch định kỳ:

```cypher
MATCH (n:Entity) UNWIND n.chunk_ids AS cid RETURN DISTINCT cid
```

Đối chiếu tập trả về với `id` đang có trong Qdrant. Số chênh lệch là số con trỏ hư.

**Ngưỡng: > 0 là đáng lo** (theo bảng sức khoẻ của tài liệu nguồn). Không phải cảnh báo
mềm — con trỏ hư nghĩa là hai kho đã lệch nhau, và mọi câu trả lời đi qua đoạn đó sẽ trả
về rỗng mà không báo lỗi.

Con số đi vào `IngestionResult` như mọi bộ đếm khác (QĐ-5).

## 8. Đo lường

### 8.1. Bộ câu hỏi bốn nhóm

Tài liệu nguồn §07 nêu bốn nhóm, và **nhóm thứ tư hay bị quên nhất**:

| Nhóm | Ví dụ | Kỳ vọng |
|---|---|---|
| Một bước | "Quy trình nghỉ phép thế nào?" | Graph **không được làm tệ đi** |
| Nhiều bước | "Ai duyệt cuối cùng?" | Graph phải thắng rõ |
| Tổng quan | "Rủi ro chính năm nay?" | Chỉ cần nếu bật bước 08 — spec này không bật |
| **Ngoài phạm vi** | Hỏi thứ không có trong kho | Phải trả lời **"không tìm thấy"** |

Vì sao nhóm bốn quan trọng: graph có xu hướng **luôn tìm được thứ gì đó** — cứ đi vài
bước là chạm vào cái gì liên quan mơ mồ. Tỷ lệ bịa ở câu hỏi ngoài phạm vi thường **tăng**
sau khi thêm graph. Không đo nhóm này thì sẽ không thấy nó.

Cần **30–50 câu hỏi thật**, soạn trước khi triển khai. Đây là công việc của người, không
tự động hoá được, và là điều kiện để biết spec này có ích hay không.

### 8.2. Chỉ số

| Chỉ số | Mốc | Mục tiêu |
|---|---|---|
| Con trỏ hư | — | **0** |
| Số thực thể / 1.000 từ ở 400 vs 800 vs 1.200 từ | đo | chọn kích thước cửa sổ theo số này |
| Tỷ lệ trả lời đúng nhóm "một bước" | đo trước khi có `:Chunk` | **không giảm** |
| Tỷ lệ trả lời "không tìm thấy" đúng ở nhóm ngoài phạm vi | đo trước | **không giảm** |
| Thời gian một lượt nạp | ~25 phút | ghi lại, chấp nhận tăng |

## 9. Rủi ro

| Rủi ro | Mức | Giảm thiểu |
|---|---|---|
| Hai kho lệch nhau khi nạp lại một phần | **Cao** | Phép đếm con trỏ hư chạy mọi lượt nạp; nạp lại luôn ghi cả hai kho trong cùng một lượt |
| Embedding tính vào hạn mức request/phút | Trung bình | Gọi theo lô; đo thời gian lượt nạp trước/sau |
| Cắt mẩu hai lần làm `source_file` và `chunk_id` lệch nhau | Trung bình | Cửa sổ trích xuất mang danh sách `chunk_id` của các đơn vị tìm kiếm nó phủ lên, tính lúc cắt |
| 800 từ là con số mượn, chưa đo trên corpus này | Trung bình | [Mục 4](#4-cắt-mẩu-hai-lần) bắt buộc đo 400/800/1.200 trước khi chốt |
| Thêm một service vào `docker-compose` | Thấp | Qdrant chạy một container, không state phức tạp |

## 10. Giả định chưa kiểm chứng

Đánh dấu rõ để không lẫn với phần đã đo:

1. **800 từ là kích thước cửa sổ tốt** — mượn từ tài liệu nguồn, chưa đo trên corpus này.
2. **`gemini-embedding-001` đủ tốt cho tiếng Việt** — chưa đo. Nếu tệ, phương án hai là
   embedding đa ngữ chạy local.
3. **Đưa nguyên văn vào prompt trả lời sẽ cải thiện chất lượng** — hợp lý về lý thuyết,
   nhưng phải đo bằng bộ câu hỏi bốn nhóm, đặc biệt nhóm ngoài phạm vi.
4. **Chi phí lưu trữ không đáng kể** — 395 KB văn bản, vài trăm nghìn chiều vector. Chưa
   tính cụ thể.
