# Tài Liệu Kỹ Thuật & Thuật Toán Triển Khai: Knowledge Graph Builder

Tài liệu này giải thích chi tiết các thuật toán cốt lõi, nguyên lý hoạt động của hệ thống GraphRAG (Retrieval-Augmented Generation dựa trên đồ thị), và hướng dẫn vận hành kiến trúc hệ thống đã được xây dựng.

---

## 1. Nguyên Lý Đồ Thị Tri Thức (Knowledge Graph) & GraphRAG

### Vector RAG vs GraphRAG
- **Vector RAG truyền thống:** Băm văn bản thành các vector số học và tìm kiếm dựa trên độ tương đồng ngữ nghĩa (Cosine Similarity). Nhược điểm: Dễ mất bối cảnh tổng thể (Global Context) và khó trả lời các câu hỏi mang tính móc nối nhiều sự kiện/thực thể.
- **GraphRAG:** Thay vì chỉ lưu văn bản, LLM đọc văn bản và trích xuất ra mạng lưới các **Node** (Thực thể: con người, công nghệ, khái niệm) và **Edge** (Mối quan hệ: TẠO_RA, SỬ_DỤNG, TÍCH_HỢP). 
- **Lợi ích thuật toán:** Khi người dùng đặt câu hỏi, hệ thống truy vấn trực tiếp trên mạng lưới này bằng thuật toán duyệt đồ thị (Graph Traversal), cho phép suy luận logic đa bước cực kỳ chính xác.

---

## 2. Các Thuật Toán Cốt Lõi Đã Triển Khai

### 2.1. Thuật Toán Cắt Mảnh Ngữ Cảnh (Context-Aware Chunking)
Hệ thống không sử dụng thuật toán cắt chữ theo ký tự đơn thuần vì sẽ làm đứt gãy mạch logic. Chúng ta kết hợp 2 thuật toán:
1. **`MarkdownHeaderTextSplitter` (Phân mảnh theo phân cấp):**
   - Thuật toán quét qua file `.md`, phát hiện các thẻ tiêu đề (VD: `# Model Serving`, `## Kubeflow`).
   - Khi tách một đoạn văn bản nhỏ ra, thuật toán **tự động đính kèm (inject)** toàn bộ chuỗi tiêu đề cha vào Metadata của đoạn văn bản đó.
   - *Kết quả:* LLM biết đoạn mã đang đọc thuộc chương nào, bối cảnh nào, giúp trích xuất mối quan hệ không bị sai lệch bối cảnh.
2. **`RecursiveCharacterTextSplitter`:** Đảm bảo kích thước chunk không vượt quá cửa sổ ngữ cảnh (Context Window) của LLM bằng cách chia nhỏ hơn dựa trên dấu chấm câu `\n\n`, `\n`, `.` mà không làm đứt câu.

### 2.2. Thuật Toán Trích Xuất Cấu Trúc (Structured Output Extraction)
Để bắt LLM sinh ra đồ thị thay vì chữ viết tự do, hệ thống sử dụng thuật toán **Function Calling / Structured Output**:
- **Pydantic Schema:** Định nghĩa chặt chẽ khuôn mẫu JSON gồm `nodes` (id, type, description) và `edges` (source, target, relation).
- **LangChain `with_structured_output`:** Ép mô hình Gemini 1.5/3.1 Pro phải tuân thủ chuẩn JSON Schema này ở mức độ token. Nếu LLM sinh ra cú pháp JSON sai, thuật toán parse ở backend sẽ tự động bắt lỗi hoặc yêu cầu LLM sửa lại.

### 2.3. Thuật Toán Hợp Nhất Đồ Thị (Graph Deduplication & Merging)
Khi chạy trên hàng trăm file, thực thể "Kubeflow" có thể xuất hiện 50 lần. Nếu chỉ `INSERT` thuần túy, Neo4j sẽ tạo ra 50 node "Kubeflow" rác.
- **Giải pháp thuật toán:** Dùng lệnh `MERGE` của ngôn ngữ Cypher (tương đương với *Upsert*).
- **Cơ chế hoạt động:** 
  - `MERGE (n:Technology {id: 'Kubeflow'})`
  - Thuật toán của Neo4j sẽ quét qua Index Tree. Nếu ID 'Kubeflow' đã tồn tại, nó trả về tham chiếu của Node cũ; nếu chưa, nó tạo Node mới. Nhờ đó, các mảnh tri thức rời rạc từ 50 file khác nhau sẽ tự động "hội tụ" về chung 1 Node trung tâm trên đồ thị.

### 2.4. Thuật Toán Truy Vấn Text-to-Cypher (Retrieval Algorithm)
Khi User hỏi "Nền tảng nào chạy trên Kubernetes?", hệ thống áp dụng nguyên lý Text-to-Cypher sau
(cơ chế thực thi hiện tại là pipeline LangGraph 4 node, không còn dùng `GraphCypherQAChain` —
xem chi tiết state machine thực tế tại §5.3):
1. **Schema Extraction:** Đẩy toàn bộ sơ đồ cơ sở dữ liệu (Node Types, Edge Types) hiện có trong Neo4j cho LLM.
2. **Query Generation:** LLM dùng thuật toán dịch tự nhiên sang câu lệnh Cypher: `MATCH (n)-[:BUILT_ON]->(m:Technology {id: 'Kubernetes'}) RETURN n`
3. **Execution & Synthesis:** Hệ thống chạy Cypher trên Neo4j, lấy kết quả thô (JSON) và gửi ngược lại cho LLM để LLM trả lời bằng ngôn ngữ tự nhiên.

---

## 3. Kiến Trúc Điều Phối Bằng LangGraph (State Machine)

Toàn bộ quá trình Ingestion không viết theo dạng hàm nối hàm (procedural) mà viết theo cấu trúc **Máy Trạng Thái Hữu Hạn (Finite State Machine)** bằng **LangGraph**.

- **GraphExtractionState:** Biến lưu trữ tổng hợp toàn bộ trạng thái trong quá trình chạy (danh sách chunks, danh sách nodes/edges đã trích xuất, trạng thái hiện tại).
- **Nodes trong luồng:**
  1. `load_and_split`: Băm dữ liệu. Cập nhật `state["chunks"]`.
  2. `extract_knowledge`: Duyệt qua `state["chunks"]`, gọi LLM, thu thập hàng loạt Nodes/Edges và nối vào `state["extracted_nodes"]`.
  3. `save_to_neo4j`: Lấy Nodes/Edges từ State và thực thi Cypher để đẩy vào DB.
- **Tại sao dùng LangGraph?** Nó cho phép hệ thống có khả năng phục hồi (resilience). Nếu node trích xuất bị lỗi giữa chừng (do API limit), LangGraph có thể lưu Checkpoint và chạy lại đúng tại điểm lỗi thay vì làm lại từ đầu.

---

## 4. Kiến Trúc Hệ Thống (Clean Architecture)

- **Nguyên lý Đảo ngược Phụ thuộc (Dependency Inversion):**
  - Giao diện `IGraphRepository` thuộc tầng Domain (lõi).
  - Tầng AI (LangGraph) chỉ gọi hàm lưu đồ thị thông qua Interface.
  - Tầng Infrastructure (`Neo4jGraphRepository`) thực thi code thật (kết nối DB) và tuân thủ Interface.
  - Lợi ích: Nếu tương lai đổi từ Neo4j sang Amazon Neptune hoặc ArangoDB, hệ thống chỉ cần thay đổi tại tệp thuộc thư mục `infrastructure/`, toàn bộ logic LangGraph và Use Cases ở các tầng trên giữ nguyên 100%.
- **Dependency Injection (DI):** Dùng thư viện `dependency-injector` để tự động khởi tạo kết nối Neo4j một lần duy nhất (Singleton) và bơm (inject) vào các Controllers.

---

## 5. Hướng Dẫn Triển Khai Chạy Thực Tế (Deployment)

### 5.1. Môi Trường Cơ Sở
- **Docker Compose:** File `docker-compose.yml` định nghĩa đầy đủ 5 service: `neo4j` (bản `5.20`, mở
  port `7474` UI và `7687` Bolt, map volumes ra ngoài để dữ liệu đồ thị không bị mất khi tắt Docker),
  `mongodb` (lưu checkpoint hội thoại), `ingest-service`, `chat-service`, và `chat-ui`. Xem §5.3 để
  biết chi tiết vai trò từng service và các biến môi trường cần thiết.
- **Quản lý Package bằng `uv`:** Công cụ quản lý môi trường ảo siêu tốc bằng Rust.
  - Khắc phục sự cố tương thích (như trên máy CentOS 7 dùng glibc cũ): `uv` tải thẳng bản biên dịch Python 3.13 độc lập (standalone binaries), giúp dự án chạy ở mọi hệ điều hành mà không cần lo cài đặt Python rườm rà.

### 5.2. Chạy Batch Ingestion (Xử Lý Dữ Liệu Lớn)
- Khi chạy kịch bản quét toàn khóa học (`run_batch_ingestion.py`), hệ thống đọc đệ quy mọi file Markdown.
- Lệnh gọi Gemini `extract()` có cơ chế timeout/retry tích hợp sẵn trong LangChain để xử lý lỗi Rate Limit (429) nếu gửi quá nhiều yêu cầu đồng thời.

### 5.3. Vận Hành Tích Hợp (Microservices)
- Hệ thống chạy dưới dạng 5 container qua `docker-compose.yml`: `neo4j`, `mongodb`, `ingest-service`
  (`POST /api/kg/ingest`), `chat-service` (`POST /api/kg/chat` streaming SSE, `GET /api/kg/history/{thread_id}`),
  và `chat-ui` (giao diện Chainlit tại `localhost:8501`).
- `chat-service` dùng LangGraph state machine (`condense_question → generate_cypher → execute_cypher →
  synthesize_answer`) thay cho `GraphCypherQAChain`, với bộ nhớ hội thoại lưu persistent qua
  `langgraph-checkpoint-mongodb`, chặn ghi bằng keyword blocklist + Neo4j read transaction.
- Xem chi tiết thiết kế tại `docs/superpowers/specs/2026-07-30-chatbot-microservices-design.md`.

**Lưu ý quan trọng về `NEO4J_AUTH`:** Biến `NEO4J_AUTH` (dựng từ `NEO4J_USERNAME`/`NEO4J_PASSWORD`
trong `.env`) chỉ được image `neo4j` áp dụng ở lần khởi tạo ĐẦU TIÊN của named volume `neo4j_data`.
Nếu volume này đã tồn tại từ lần chạy trước, đổi `NEO4J_USERNAME`/`NEO4J_PASSWORD` trong `.env` sau đó
sẽ ÂM THẦM không có tác dụng gì — Neo4j vẫn dùng user/password đã lưu trong volume cũ. Muốn áp dụng
thông tin đăng nhập mới, phải xoá volume trước (`docker compose down -v` hoặc
`docker volume rm <project>_neo4j_data`) rồi `docker compose up` lại từ đầu (mất toàn bộ dữ liệu đồ thị
hiện có).

**Biến môi trường cần thiết:** Tạo `.env` ở thư mục gốc (copy từ `.env.example`) với tối thiểu các biến
sau — xem `docker-compose.yml` để biết toàn bộ danh sách và giá trị mặc định:
- Bắt buộc: `GOOGLE_API_KEY` (không có giá trị mặc định — thiếu biến này container vẫn "healthy"
  nhưng mọi lệnh gọi LLM sẽ lỗi ngay khi có request đầu tiên).
- **Bắt buộc, không có giá trị mặc định ở bất kỳ đâu:** `NEO4J_PASSWORD`. Thiếu nó thì
  `docker compose up` dừng ngay với thông điệp rõ ràng, và `uv run` fail lúc boot chứ
  không phải lúc query đầu tiên — có chủ ý, để không có credential nào nằm trong source.
- Có giá trị mặc định, nên xem lại: `NEO4J_USERNAME` (mặc định `neo4j`), `LLM_MODEL`
  (mặc định `google_genai:gemini-3.5-flash-lite`).
- Tuỳ chọn, chỉ cần khi port mặc định bị chiếm trên máy host: `NEO4J_HTTP_PORT`, `NEO4J_BOLT_PORT`,
  `MONGODB_PORT`, `INGEST_SERVICE_PORT`, `CHAT_SERVICE_PORT`, `CHAT_UI_PORT`.
