# Thiết kế: Nâng cấp Tech Stack AI — RAG, Graph & Agent

**Ngày:** 2026-07-31
**Trạng thái:** Chờ user duyệt
**Phạm vi:** Kỹ thuật AI (chất lượng đồ thị, truy hồi, agent, đo lường). Không bàn hạ tầng triển khai.

---

## 1. Mục đích tài liệu

Hệ thống hiện tại chạy được luồng GraphRAG end-to-end nhưng dùng **pattern GraphRAG thế hệ đầu**: một lần gọi LLM trích xuất triple với schema tự do, ghi vào Neo4j bằng `MERGE` khớp chính xác chuỗi, rồi hỏi đáp bằng `GraphCypherQAChain` một chiều. Tài liệu này xác định các kỹ thuật cần bổ sung để đưa stack lên chuẩn hiện hành, xếp theo thứ tự đòn bẩy giảm dần, và chỉ rõ mỗi kỹ thuật tác động vào file nào trong repo.

Nguyên tắc xuyên suốt: **đồ thị bẩn thì mọi kỹ thuật truy hồi phía trên đều vô nghĩa.** Vì vậy thứ tự là dựng đồ thị → truy hồi → agent, với đo lường ghim song song ngay từ giai đoạn đầu.

---

## 2. Hiện trạng tech stack AI

| Thành phần | Hiện tại | Đánh giá |
|---|---|---|
| Chunking | `MarkdownHeaderTextSplitter` + `RecursiveCharacterTextSplitter` (`markdown_loader.py`) | Tốt. Header cha được giữ trong metadata — nhưng chưa được dùng ở đâu cả |
| Trích xuất | 1 lần gọi Gemini/chunk, `with_structured_output(PydanticGraph)` (`llm_extractor.py`) | Schema **tự do** (`type: str`) → taxonomy phân mảnh. One-shot → recall thấp |
| Ghi đồ thị | `MERGE` từng node/edge, một round-trip mỗi phần tử (`neo4j_repository.py`) | Không có entity resolution, không constraint, không provenance, chặn event loop |
| Truy hồi | `GraphCypherQAChain(allow_dangerous_requests=True)` (`langchain_graph_qa_service.py`) | Text-to-Cypher thuần, không validate, không retry, không fallback |
| Embedding / vector | **Không có** | Thiếu hoàn toàn nhánh vector — mất một nửa của hybrid retrieval |
| Agent | LangGraph 3 node cho ingest; chat là chain thẳng | Ingest có state machine (tốt), chat không có vòng lặp tự sửa |
| Bộ nhớ hội thoại | **Không có** | Mỗi câu hỏi độc lập |
| Đo lường | **Không có** | Không có cách biết một thay đổi làm tốt lên hay xấu đi |
| Observability | `loguru` log text (`core/logging.py`) | Không tracing, không đếm token/chi phí |
| Model | `gemini-1.5-pro` hard-code default (`core/config.py:14`) | Bản pin đã cũ |

**Thư viện đã cài, chưa dùng tới** (`langchain-neo4j` 0.10.0): `Neo4jVector`, `LLMGraphTransformer`, `Neo4jSaver` / `AsyncNeo4jSaver`. Phần lớn kỹ thuật dưới đây **không cần thêm dependency mới**.

---

## 3. Lỗi kỹ thuật chặn đường — sửa trước mọi thứ khác

Bốn lỗi này làm sai lệch mọi phép đo, nên phải xử lý trước khi thêm bất cứ kỹ thuật nào. Không sửa chúng thì eval harness ở mục 7 sẽ đo trên dữ liệu đã mất mát âm thầm.

**3.1. Mất dữ liệu âm thầm khi trích xuất** — `llm_extractor.py:55-57`: `extract()` bắt mọi exception rồi trả về `KnowledgeGraphEntity(nodes=[], edges=[])`. Một chunk lỗi rate-limit chỉ để lại một dòng log, còn pipeline vẫn báo `nodes_count` từ những chunk may mắn chạy được. Sửa: retry có backoff cho lỗi tạm thời, và ném lỗi lên trên khi hết lượt retry; state phải ghi lại danh sách chunk thất bại để chạy lại có chọn lọc.

**3.2. Ghi thất bại nhưng báo thành công** — `neo4j_repository.py:19-23` nuốt lỗi kết nối và set `self.graph = None`; `nodes.py:45-48` thấy `repo.graph is None` thì trả `{"status": "skipped_neo4j"}`; endpoint `/api/kg/ingest` vẫn trả **HTTP 200**. Caller phải so chuỗi `status` mới biết chẳng có gì được ghi. Sửa: lỗi kết nối là lỗi khởi động, không phải trạng thái hợp lệ.

**3.3. Cypher injection qua label do LLM sinh** — `neo4j_repository.py:29,38` nội suy `node.type` / `edge.type` vào câu Cypher trong dấu backtick. `type` là chuỗi **LLM tự sáng tác**; một backtick trong đó thoát được lớp quote.

Sửa, và phải là **hai lớp độc lập**:
1. `apoc.merge.node` / `apoc.merge.relationship` — nhận label làm **parameter** thay vì nội suy chuỗi (APOC đã bật trong `docker-compose.yml`). Đây là lớp chính, dùng vô điều kiện.
2. Kiểm tra allowlist taxonomy **ngay tại biên repository**, trước khi ghi.

Ontology đóng ở mục 4.1 làm giảm rủi ro nhưng **không được coi là bản sửa lỗi này**: nó dựa vào việc nhà cung cấp LLM thực thi nghiêm ràng buộc enum trong structured output, mà mức độ nghiêm ngặt đó không đồng nhất giữa các provider và các phiên bản. Phòng thủ ở biên ghi dữ liệu không được phụ thuộc vào việc LLM tuân thủ schema.

**3.4. Chặn event loop** — `save_graph` là `async def` nhưng gọi `self.graph.query()` đồng bộ trong vòng lặp. Với hàng nghìn node, toàn bộ API đứng. Sửa: dùng driver async của `neo4j` 6.x, kết hợp batch `UNWIND` ở mục 4.6.

---

## 4. Tầng 1 — Dựng đồ thị chất lượng cao

Đây là tầng đòn bẩy cao nhất. Toàn bộ chất lượng câu trả lời cuối cùng bị chặn trên bởi chất lượng đồ thị.

### 4.1. Ontology-guided extraction (schema đóng)

**Vấn đề:** `PydanticNode.type` và `PydanticEdge.relation` là `str` tự do. LLM sẽ sinh `Technology`, `Tech`, `Tool`, `Framework`, `Platform` cho cùng một khái niệm; quan hệ có `USES`, `USED_BY`, `UTILIZES`, `DEPENDS_ON`. Đồ thị trở nên không truy vấn nổi — không viết được Cypher nào bao phủ hết biến thể.

**Kỹ thuật:** định nghĩa một **ontology cố định** cho miền MLOps và ép LLM chọn trong đó:
- `NodeType` là `Literal[...]` hoặc `Enum` (ví dụ: `Technology`, `Concept`, `Process`, `Metric`, `Role`, `Artifact`, `Organization`).
- `RelationType` là `Literal[...]` (ví dụ: `BUILT_ON`, `USES`, `PART_OF`, `PRODUCES`, `MEASURED_BY`, `ALTERNATIVE_TO`).
- Ontology đặt ở `domain/` (nó là quy tắc nghiệp vụ, không phải chi tiết AI), tầng `ai/` import xuống dùng.

**Không coi structured output là lớp bảo đảm duy nhất.** Pydantic + `with_structured_output` thường loại được giá trị ngoài danh sách, nhưng mức độ nghiêm ngặt khi provider thực thi ràng buộc enum trong chế độ function-calling là không đồng nhất. Vì vậy vẫn giữ kiểm tra allowlist tại biên repository (mục 3.3) — nếu LLM lọt một `type` lạ, hệ thống phải **báo lỗi rõ ràng** thay vì ghi vào đồ thị. Số lần lọt này cũng là một chỉ số đáng theo dõi ở mục 7.1.

**Đánh đổi:** ontology hẹp sẽ bỏ sót thực thể không khớp loại nào. Giảm thiểu bằng cách cho phép một `type` phễu (`Other`) và định kỳ xem những gì rơi vào đó để mở rộng ontology.

### 4.2. Entity resolution (canonicalization)

**Vấn đề:** `MERGE (n:Technology {id: $id})` khớp `id` **chính xác từng ký tự**. "Kubeflow", "kubeflow", "Kube Flow", "KubeFlow" tạo 4 node riêng biệt. Đây là nguyên nhân số 1 làm GraphRAG thất bại trong thực tế: đồ thị vỡ thành các cụm rời không nối được với nhau, và truy vấn đa bước không đi qua nổi.

**Kỹ thuật, ba lớp từ rẻ đến đắt:**

1. **Normalize xác định** (rẻ, làm ngay): sinh `canonical_id` = lowercase + bỏ dấu + chuẩn hoá khoảng trắng/gạch nối. `MERGE` theo `canonical_id`, giữ `name` gốc làm property hiển thị. Bắt được 60–70% ca trùng.
2. **Alias map thủ công**: một file cấu hình các cặp đồng nghĩa đã biết trong miền (`k8s` → `Kubernetes`, `ML` → `Machine Learning`). Rẻ, chính xác cao, cần bảo trì.
3. **Gom cụm bằng embedding** (đắt hơn, cần mục 5.1 trước): embed tên + description của node, tìm cặp có cosine similarity vượt ngưỡng **và** cùng `type`, rồi để LLM phán quyết cặp biên có thật là một thực thể hay không. Chạy như một job hợp nhất sau ingest, không chạy trong luồng ingest.

**Quyết định:** làm lớp 1 + 2 trong giai đoạn đầu, lớp 3 sau khi có vector index. Node bị hợp nhất phải giữ lại danh sách `aliases` để truy vết.

### 4.3. Provenance — nối đồ thị về nguồn

**Vấn đề:** node/edge hiện **không trỏ về** chunk hay file đã sinh ra nó. `DocumentChunk.metadata` có `source_file` và header cha, nhưng thông tin này bị bỏ luôn ở `nodes.py:36-40` — chỉ `chunk.content` được truyền cho extractor, metadata biến mất.

Ba hệ quả: (a) trích dẫn nguồn không thể grounded thật, chỉ trích được câu Cypher chứ không trích được đoạn văn bản gốc; (b) không thể re-ingest hay xoá theo tài liệu; (c) không debug được vì sao một triple sai xuất hiện.

**Kỹ thuật:** thêm hai loại node hạ tầng và liên kết:

```
(:Document {path, content_hash, ingested_at})
  -[:HAS_CHUNK]-> (:Chunk {id, content, header_path, index})
  -[:MENTIONS]-> (:Entity)
```

- `Chunk.id` sinh xác định từ `hash(path + index)` để `MERGE` idempotent.
- Mỗi edge tri thức mang property `source_chunk_ids` (danh sách) — một quan hệ có thể được chứng thực bởi nhiều chunk, và số lượng đó chính là **tín hiệu độ tin cậy**.
- `Document.content_hash` cho phép **incremental ingestion**: hash không đổi thì bỏ qua file; đổi thì xoá các `Chunk` cũ của nó rồi ingest lại (`DETACH DELETE` theo `HAS_CHUNK`), thay vì bồi thêm dữ liệu cũ.

Đây là điều kiện tiên quyết cho citation ở mục 6 và cho nhánh vector ở mục 5.1 (vector index cần chỗ đứng — chính là `:Chunk`).

### 4.4. Gleaning — trích xuất nhiều lượt

**Vấn đề:** một lần gọi LLM/chunk cho recall thấp. LLM có xu hướng trả về 3–5 thực thể nổi bật rồi dừng, bỏ qua phần còn lại của đoạn văn.

**Kỹ thuật:** sau lượt trích xuất đầu, gửi lại chunk kèm kết quả đã có và hỏi "còn thực thể/quan hệ nào trong văn bản chưa được trích xuất?", lặp tối đa 1–2 vòng hoặc đến khi LLM trả về rỗng. Đây là cơ chế "gleanings" của Microsoft GraphRAG. Chi phí token tăng theo số vòng, nên số vòng phải là tham số cấu hình được và giá trị tối ưu do eval harness (mục 7) xác định, không đoán.

### 4.5. Community detection + community summaries

**Vấn đề:** Text-to-Cypher chỉ trả lời được câu hỏi **cục bộ** ("Kubeflow chạy trên gì?"). Câu hỏi **toàn cục** — "các chủ đề chính của khoá học là gì?", "so sánh các hướng tiếp cận model serving" — không có câu Cypher nào trả lời được, vì câu trả lời không nằm ở một vùng đồ thị mà nằm ở cấu trúc tổng thể.

**Kỹ thuật:** phân cụm đồ thị (Leiden hoặc Louvain), rồi để LLM viết một bản tóm tắt cho mỗi cụm, lưu thành `(:Community {level, summary, entity_ids})`. Câu hỏi khái quát được trả lời bằng cách đọc các community summary thay vì duyệt đồ thị. Đây là "global search" của GraphRAG.

**Ràng buộc hạ tầng:** `docker-compose.yml` hiện chỉ bật plugin `apoc`, **chưa có Neo4j GDS** (thư viện `graphdatascience` cũng chưa cài). Hai lựa chọn: thêm plugin GDS vào Neo4j, hoặc kéo đồ thị (chỉ node id + edge) ra Python và phân cụm bằng `igraph`/`networkx`. Với quy mô một khoá học, cách thứ hai đủ dùng và không phải đổi hạ tầng — **chọn cách thứ hai**, cân nhắc lại nếu đồ thị vượt ~10⁵ node.

**Chi phí:** mỗi lần re-cluster phải sinh lại summary cho các cụm thay đổi — đây là bước tốn LLM nhất của toàn hệ thống. Chạy theo lịch/thủ công, không chạy mỗi lần ingest.

### 4.6. Hiệu năng & tính đúng đắn của ingestion

Không phải "kỹ thuật AI" nhưng là điều kiện để các mục trên chạy được ở quy mô thật:

- **Batch `UNWIND`** thay cho một round-trip mỗi node/edge: gom theo `type` rồi `UNWIND $rows AS row MERGE (...)`. Giảm từ N query xuống ~số lượng type.
- **Unique constraint** trên `canonical_id` cho từng label trước khi ingest. Không có nó, `MERGE` phải full-scan và Neo4j vẫn có thể sinh trùng khi ghi đồng thời.
- **Concurrency có giới hạn** cho lượt gọi LLM: `asyncio.Semaphore(n)` quanh `extractor.extract`, thay vòng lặp tuần tự ở `nodes.py:36`. Đây là thay đổi tác động lớn nhất tới thời gian ingest.
- **Checkpointer cho luồng ingest**: `graph.py:24` gọi `workflow.compile()` **không có checkpointer**, nên khẳng định "LangGraph cho phép chạy lại từ điểm lỗi" trong `docs/architecture_and_algorithms.md` mục 3 hiện **không đúng với code**. Thêm checkpointer (có thể dùng `AsyncNeo4jSaver` đã có sẵn) hoặc sửa lại tài liệu.

---

## 5. Tầng 2 — Truy hồi (Retrieval)

### 5.1. Vector index trên `:Chunk` — bổ sung nhánh còn thiếu

Neo4j 5.20 hỗ trợ vector index native, và `Neo4jVector` đã có trong `langchain-neo4j` đã cài. Embedding dùng `GoogleGenerativeAIEmbeddings` (cùng nhà cung cấp với LLM hiện tại, không thêm khoá API mới — xác minh tên model embedding hiện hành ở bước viết code).

Embed **`:Chunk`** (cần mục 4.3 trước), và tuỳ chọn embed cả tên+description của `:Entity` để phục vụ entity resolution lớp 3 (mục 4.2).

**Contextual retrieval:** trước khi embed, prepend `header_path` (chuỗi tiêu đề cha) và tên tài liệu vào nội dung chunk. Repo đã tính sẵn thông tin này ở `markdown_loader.py:54` nhưng chưa dùng — đây là cải thiện gần như miễn phí cho chất lượng embedding, vì một chunk lẻ như "Nó chạy trên cluster" là vô nghĩa khi embed mà không có bối cảnh chương mục.

### 5.2. Vector-anchored graph expansion — thay thế Text-to-Cypher làm đường chính

**Vấn đề:** `GraphCypherQAChain` phụ thuộc hoàn toàn vào việc LLM viết đúng câu Cypher ngay lần đầu, trên một schema mà nó chỉ thấy dạng text. Sai một tên label là trả về rỗng, và rỗng thì LLM sẽ bịa.

**Kỹ thuật — pattern chủ đạo của GraphRAG hiện nay:**

1. Vector search trên `:Chunk` (hoặc `:Entity`) để tìm **điểm vào** đồ thị — bước này không cần LLM sinh cú pháp nên không bao giờ "sai cú pháp".
2. Từ các node điểm vào, **duyệt k-hop** bằng một câu Cypher **viết tay, có tham số** (k = 1–2) để lấy vùng đồ thị lân cận.
3. Đưa cả chunk gốc lẫn các triple lân cận vào ngữ cảnh sinh câu trả lời.

Bền hơn Text-to-Cypher rất nhiều và vẫn giữ được lợi thế suy luận đa bước của đồ thị. Câu Cypher duyệt là code cố định nên cũng an toàn theo thiết kế — không cần lớp chặn từ khoá.

### 5.3. Hybrid search + RRF fusion

Chạy song song ba nhánh và hợp nhất kết quả bằng **Reciprocal Rank Fusion**:
- **Vector** — khớp ngữ nghĩa, bắt được cách diễn đạt khác.
- **Full-text (BM25)** — Neo4j có full-text index native; bắt chính xác tên riêng, viết tắt, mã lệnh, những thứ vector hay trượt.
- **Graph traversal** — quan hệ nhiều bước.

RRF không cần chuẩn hoá điểm giữa các nhánh khác thang đo nên là lựa chọn mặc định hợp lý.

### 5.4. Text-to-Cypher có tự sửa lỗi (giữ, không bỏ)

Text-to-Cypher vẫn là cách duy nhất trả lời câu hỏi mang tính **tổng hợp/tính toán** ("công nghệ nào được nhiều công cụ nhất dùng chung?"). Giữ nó nhưng bổ sung:
- **Few-shot examples chọn động** theo độ tương đồng ngữ nghĩa giữa câu hỏi mới và tập ví dụ câu hỏi→Cypher đã có.
- **Vòng lặp sửa lỗi:** chạy `EXPLAIN` (chỉ parse, không thực thi) → nếu lỗi cú pháp thì feed thông báo lỗi ngược cho LLM sửa, tối đa 2 lượt.
- **Chỉ đọc, hai lớp:** blocklist từ khoá ghi **và** thực thi trong read transaction của driver. Bỏ `allow_dangerous_requests=True`. Lưu ý Neo4j Community Edition không có RBAC nên không tách quyền được bằng tài khoản riêng — hai lớp này là cơ chế khả thi. *(Điểm này spec 2026-07-30 đã phân tích đúng, giữ nguyên kết luận đó.)*
- **Trả về rỗng là một tín hiệu**, không phải kết quả: chuyển sang nhánh 5.2 thay vì để LLM trả lời trên ngữ cảnh trống.

### 5.5. Router local / global

Một node phân loại câu hỏi để chọn đường truy hồi:

| Loại câu hỏi | Đường đi |
|---|---|
| Về một thực thể cụ thể | Vector-anchored expansion (5.2) |
| Tổng hợp/đếm/so sánh có cấu trúc | Text-to-Cypher (5.4) |
| Khái quát toàn bộ tài liệu | Community summaries (4.5) |

Bắt đầu bằng phân loại bằng LLM (đơn giản, đủ tốt). Nếu router trở thành điểm yếu, thay bằng cách để agent tự chọn tool (mục 6.1) — khi đó router biến mất, việc chọn đường thành một phần của vòng lặp agent.

### 5.6. Rerank & context pruning

Sau khi gom ứng viên từ nhiều nhánh, ngữ cảnh sẽ vừa dài vừa trùng lặp:
- **Rerank** bằng cross-encoder hoặc LLM-as-reranker, giữ top-k.
- **Dedupe triple** — cùng một quan hệ thường xuất hiện từ nhiều chunk; gộp lại, dùng số lần xuất hiện làm tín hiệu tin cậy.
- **Giới hạn token ngân sách** cho ngữ cảnh, cắt theo điểm rerank. Ngữ cảnh dài không đồng nghĩa câu trả lời tốt hơn — quá nhiều triple nhiễu làm LLM lạc hướng.

---

## 6. Tầng 3 — Agent

Luồng ingest đã là LangGraph state machine, nhưng luồng chat là chain thẳng một chiều: hỏi → Cypher → trả lời, không có khả năng nhận ra mình đang trả lời sai.

### 6.1. Retriever-as-tool agent

Thay pipeline cứng bằng agent có tool và tự quyết định:
- `search_chunks(query)` — vector/hybrid search
- `query_graph(cypher)` — Text-to-Cypher có validate
- `expand_entity(entity_id, hops)` — duyệt đồ thị quanh một thực thể
- `get_community_summary(topic)` — câu hỏi khái quát

Agent được gọi tool **nhiều lần** và kết hợp kết quả. Ưu điểm so với router 5.5: câu hỏi lai ("Kubeflow là gì, và nó so với Airflow thì sao?") cần nhiều nhánh cùng lúc — router chọn một, agent gọi cả hai.

**Đánh đổi:** khó dự đoán hơn, tốn token hơn, dễ lặp vô hạn. Cần giới hạn số bước và có eval để chứng minh nó thật sự tốt hơn router. Không phải mặc định đúng cho mọi hệ thống — quyết định dựa trên số liệu.

### 6.2. Corrective RAG — chấm điểm và thử lại

Chèn một node **chấm độ liên quan** của ngữ cảnh trước khi sinh câu trả lời:
- Ngữ cảnh liên quan → sinh câu trả lời.
- Không liên quan / rỗng → **rewrite câu hỏi** (hoặc đổi nhánh truy hồi) và thử lại, tối đa N lượt.
- Hết lượt vẫn không có gì → **nói thẳng là không tìm thấy trong đồ thị**.

Nhánh cuối là quan trọng nhất và rẻ nhất. Hiện tại `langchain_graph_qa_service.py:38` trả về câu mặc định khi `result` rỗng, nhưng khi Cypher trả về **dữ liệu không liên quan** thì LLM vẫn sẽ tự tin trả lời sai — đó mới là ca nguy hiểm.

### 6.3. Groundedness verification

Sau khi sinh câu trả lời, một node kiểm tra mỗi khẳng định có được chứng thực bởi ngữ cảnh đã lấy hay không. Nếu không, đánh dấu hoặc sinh lại. Cùng với mục 4.3 (provenance), đây là lớp chống hallucination thực dụng nhất, vì nó cho phép **chỉ ra chunk nào chứng thực câu nào** thay vì chỉ đưa ra câu Cypher.

### 6.4. Query decomposition

Câu hỏi đa bước ("công nghệ nào mà cả Kubeflow và MLflow đều phụ thuộc?") được tách thành sub-question, truy hồi độc lập, rồi tổng hợp. Chỉ kích hoạt khi router/agent nhận diện câu hỏi phức hợp — áp dụng cho mọi câu hỏi sẽ tăng độ trễ vô ích.

### 6.5. Bộ nhớ hội thoại

- **Ngắn hạn:** LangGraph checkpointer theo `thread_id`. **Bắt buộc kèm bước condense question** — viết lại câu hỏi hiện tại dựa trên lịch sử thành câu độc lập. Không có bước này, bộ nhớ "trông như hoạt động" (state được lưu) nhưng truy hồi từ câu hỏi mơ hồ như "còn cái đó thì sao?" sẽ sai.
- **Lựa chọn store:** spec 2026-07-30 chọn MongoDB + `langgraph-checkpoint-mongodb`. Nhưng `langchain-neo4j` 0.10.0 đã cài **có sẵn `AsyncNeo4jSaver`** — dùng nó thì không phải thêm một database vào hệ thống.

  Đã xác minh trực tiếp trên môi trường hiện tại (không dựa vào ký ức): `AsyncNeo4jSaver` kế thừa `langgraph.checkpoint.base.BaseCheckpointSaver` — đúng lớp cơ sở của `langgraph` 1.2.9 đang pin — và cài đặt đủ hợp đồng checkpointer async (`aget_tuple`, `alist`, `aput`, `aput_writes`), cộng thêm `adelete_thread`, `aprune`, `acopy_thread`. Constructor nhận một `AsyncDriver` của `neo4j` 6.x, khớp với hướng chuyển sang async driver ở mục 4.6. Vì nó lưu **state đầy đủ** của LangGraph, nó chứa được cả messages, câu Cypher và kết quả — tức là phục vụ được cả bộ nhớ lẫn citation, đúng như spec cũ yêu cầu ở Mongo.

  **Khuyến nghị: dùng `AsyncNeo4jSaver`**, bỏ MongoDB khỏi kiến trúc. Đánh đổi phải chấp nhận: dữ liệu hội thoại nằm cùng database với đồ thị tri thức (Mongo tách bạch hơn và phù hợp hơn nếu lượng hội thoại về sau lớn hơn nhiều so với đồ thị). Chuyển sang Mongo lúc đó chỉ là đổi một provider trong DI container, nên đây là quyết định có thể đảo ngược rẻ.
- **Dài hạn (tuỳ chọn, sau):** semantic memory lưu sở thích/bối cảnh người dùng qua các phiên.

---

## 7. Tầng 4 — Đo lường & Observability

**Đây là mục khiến toàn bộ mục 4–6 có nghĩa.** Không có nó thì "thêm gleaning 2 vòng", "bật rerank", "sửa prompt" đều là **đoán**, và không ai biết khi nào nên dừng.

### 7.1. Eval harness

- **Golden set:** 30–50 câu hỏi trên tập tài liệu MLOps hiện có, kèm câu trả lời tham chiếu. Phải bao phủ đủ **cả bốn loại**: một thực thể, đa bước, tổng hợp/đếm, khái quát toàn cục — vì mỗi loại đi một nhánh truy hồi khác nhau và một thay đổi có thể cải thiện loại này trong khi phá loại khác.
- **Chỉ số:** faithfulness (có bịa không), answer relevancy, context precision/recall. RAGAS hoặc DeepEval; cả hai đều là dependency mới.
- **Chỉ số riêng cho tầng đồ thị**, đo trực tiếp trên Neo4j, không cần LLM: số node trùng lặp còn lại sau entity resolution, tỉ lệ node cô lập (không có edge — dấu hiệu trích xuất kém), độ phủ ontology, số edge có `source_chunk_ids` rỗng.
- **Cách dùng:** chạy trước/sau **mỗi** thay đổi ở mục 4–6. Một thay đổi không cải thiện số liệu thì loại bỏ, không giữ lại vì "về lý thuyết nó tốt hơn".

### 7.2. Tracing & chi phí

- **LangSmith** (khớp sẵn với LangChain/LangGraph) hoặc OpenTelemetry: xem từng lượt gọi LLM, prompt thật, độ trễ theo node.
- **Đếm token & chi phí** theo lần ingest và theo câu hỏi. Gleaning, community summary và agent multi-step đều nhân chi phí lên — không đo thì không biết mình đang trả bao nhiêu cho mỗi điểm chất lượng tăng thêm.
- **Correlation ID** xuyên suốt log, nối được một request với các lượt gọi LLM của nó.

### 7.3. Tests

Repo hiện có **0 file test**. Ưu tiên, theo thứ tự giá trị:
1. Unit test cho logic thuần, không cần LLM/DB: normalize `canonical_id`, ontology validation, RRF fusion, Cypher blocklist, chunk id hashing.
2. Integration test với Neo4j thật (testcontainers hoặc một database test riêng): `MERGE` có idempotent không, incremental re-ingest có xoá đúng chunk cũ không.
3. LLM giả lập cho các node LangGraph: kiểm luồng state machine (kể cả nhánh lỗi và nhánh retry) mà không đốt token.

---

## 8. Tech stack: hiện tại → đề xuất

| Hạng mục | Hiện tại | Đề xuất | Dependency mới? |
|---|---|---|---|
| Schema trích xuất | `type: str` tự do | `Literal`/`Enum` ontology đóng | Không |
| Entity resolution | Không có | normalize + alias, sau đó embedding clustering | Không |
| Provenance | Không có | `:Document` → `:Chunk` → `:Entity` | Không |
| Recall trích xuất | One-shot | Gleaning 1–2 vòng | Không |
| Câu hỏi khái quát | Không trả lời được | Community detection + summaries | `igraph`/`networkx` |
| Ghi đồ thị | Query/phần tử, sync | Batch `UNWIND`, async driver, constraint | Không |
| Vector | Không có | `Neo4jVector` + `GoogleGenerativeAIEmbeddings` | Không (đã cài) |
| Truy hồi chính | Text-to-Cypher thuần | Vector-anchored expansion + hybrid RRF | Không |
| Text-to-Cypher | `allow_dangerous_requests=True` | Few-shot động + EXPLAIN retry + read-only 2 lớp | Không |
| Rerank | Không có | Cross-encoder hoặc LLM reranker | Tuỳ lựa chọn |
| Chat flow | Chain thẳng | LangGraph: condense → route → retrieve → grade → answer → verify | Không |
| Tự sửa lỗi | Không có | Corrective RAG + groundedness check | Không |
| Bộ nhớ | Không có | `AsyncNeo4jSaver` + condense question | Không (đã cài) |
| Eval | Không có | Golden set + RAGAS/DeepEval + graph metrics | Có |
| Tracing | log text | LangSmith / OTel + đếm token | Có |
| Tests | Không có | unit + integration + LLM giả lập | `pytest` |
| Model | `gemini-1.5-pro` | Bản Gemini hiện hành; tách model theo tác vụ (extract cần mạnh, condense/route dùng bản nhanh & rẻ) | Không |

---

## 9. Lộ trình

> **Tài liệu này là một lộ trình, không phải một hạng mục công việc duy nhất.** Bốn giai đoạn dưới đây gồm khoảng 25 kỹ thuật; gộp chúng vào một implementation plan sẽ tạo ra một plan không ai thực thi nổi. Mỗi giai đoạn phải có **plan riêng**, và plan của giai đoạn sau chỉ được viết sau khi đã có số liệu eval của giai đoạn trước — vì chính số liệu đó quyết định kỹ thuật nào đáng làm tiếp và kỹ thuật nào bỏ. Plan đầu tiên cần viết là **Giai đoạn 1**.

Mỗi giai đoạn là một đơn vị **chạy được và đo được**, không phải một đợt refactor lớn. Eval harness nằm ở giai đoạn 1 vì các giai đoạn sau cần nó để chứng minh giá trị.

**Giai đoạn 1 — Nền móng & đo lường.** Sửa 4 lỗi ở mục 3. Ontology đóng (4.1). Normalize + alias (4.2 lớp 1–2). Provenance (4.3). Constraint + batch `UNWIND` + concurrency (4.6). Golden set + eval harness + graph metrics (7.1). Unit test cho logic thuần (7.3).
→ *Kết quả:* đồ thị sạch, có truy vết, ingest nhanh hơn nhiều, và **có đường cơ sở đo được**. Chưa thay đổi gì ở truy hồi.

**Giai đoạn 2 — Truy hồi.** Vector index trên `:Chunk` + contextual embedding (5.1). Vector-anchored expansion (5.2). Hybrid + RRF (5.3). Làm chặt Text-to-Cypher (5.4). Router (5.5).
→ *Kết quả:* đo được nhánh nào thắng ở loại câu hỏi nào. Đây là giai đoạn cải thiện chất lượng câu trả lời rõ rệt nhất.

**Giai đoạn 3 — Agent & hội thoại.** Chat pipeline LangGraph với condense question + bộ nhớ (6.5). Corrective RAG (6.2). Groundedness verification (6.3). Citation dựa trên provenance đã có. Streaming.
→ *Kết quả:* chatbot đa lượt, tự sửa, trích dẫn được nguồn thật. **Giai đoạn này chồng lấn với spec 2026-07-30** — xem mục 10.

**Giai đoạn 4 — Nâng cao.** Gleaning (4.4). Community detection + summaries (4.5). Entity resolution bằng embedding (4.2 lớp 3). Rerank (5.6). Retriever-as-tool agent (6.1). Query decomposition (6.4).
→ Mỗi mục ở đây tốn token đáng kể; **chỉ giữ lại những mục eval chứng minh có cải thiện**.

---

## 10. Quan hệ với spec 2026-07-30

Spec `2026-07-30-chatbot-microservices-design.md` đã được commit nhưng **chưa thực thi** — code hiện tại vẫn là monolith với `GraphCypherQAChain`.

Spec đó nhắm vào **tầng phục vụ** (memory, streaming, citation, tách microservices, Chainlit UI) và phần lớn nội dung vẫn hợp lệ. Tài liệu này nhắm vào **tầng chất lượng AI nằm bên dưới** nó. Quan hệ:

- **Không xung đột về kiến trúc.** Tách microservices là quyết định độc lập với việc nâng chất lượng AI.
- **Có xung đột về thứ tự.** Spec cũ hứa "trích dẫn nguồn" nhưng vào thời điểm đó chỉ trích được câu Cypher + kết quả thô, vì đồ thị chưa có provenance (mục 4.3). Làm giai đoạn 1 của tài liệu này trước thì citation trở thành trích dẫn **đoạn văn bản gốc** — đúng nghĩa citation.
- **Một điểm nên xem lại:** spec cũ thêm MongoDB chỉ để làm checkpointer. `AsyncNeo4jSaver` có sẵn trong `langchain-neo4j` đã cài (mục 6.5) — bỏ được một service.
- **Điểm spec cũ đã đúng, giữ nguyên:** phân tích về `allow_dangerous_requests=True`, thiết kế lớp chặn read-only, và ràng buộc RBAC của Neo4j Community Edition.

**Khuyến nghị:** làm giai đoạn 1 + 2 của tài liệu này trước, rồi thực thi spec 2026-07-30 như giai đoạn 3 (có cập nhật hai điểm trên). Việc tách microservices để sau cùng, vì tách service trong khi còn đang đổi logic AI sẽ làm mọi lỗi khó truy nguyên.

---

## 11. Ngoài phạm vi

- Tách microservices, Docker, CI/CD, triển khai cloud — thuộc spec 2026-07-30.
- Giao diện người dùng (Chainlit) — thuộc spec 2026-07-30.
- Đăng nhập, phân quyền nhiều người dùng.
- Fine-tune model riêng — không có lý do gì cần tới trước khi làm hết mục 4–7.
- Multi-modal (ảnh, bảng, PDF) — hiện chỉ ingest Markdown.

---

## 12. Giả định & rủi ro

**Giả định:**
- Vẫn dùng Gemini làm nhà cung cấp LLM và embedding duy nhất. Nếu đổi, mục 4.1 (structured output) và 5.1 (embedding) là hai chỗ chịu ảnh hưởng.
- Vẫn dùng Neo4j Community Edition — nên không dùng RBAC, và cân nhắc plugin GDS thay vì mặc định có.
- Quy mô dữ liệu ở mức một khoá học (hàng nghìn chunk, ~10⁴ node), nên phân cụm phía Python là đủ.

**Rủi ro:**
- **Chi phí token.** Gleaning, community summary, verification và agent multi-step đều nhân số lượt gọi LLM lên. Mục 7.2 phải có **trước** giai đoạn 4, không thì chi phí trượt khỏi tầm kiểm soát mà không ai nhận ra.
- **Ontology cứng quá sớm.** Chốt taxonomy trước khi hiểu rõ dữ liệu sẽ làm mất thực thể. Giảm thiểu bằng loại `Other` và soát định kỳ.
- **Golden set thiên lệch.** Nếu bộ câu hỏi vàng do cùng một người viết ra chỉ theo một kiểu, eval sẽ tối ưu cho kiểu đó. Bắt buộc phủ đủ bốn loại câu hỏi ở mục 7.1.
- **API streaming của LangGraph khác nhau giữa các phiên bản** — phải xác minh đúng phiên bản đã pin (`langgraph` 1.2.9) ở bước viết code, không dựa vào ký ức.
