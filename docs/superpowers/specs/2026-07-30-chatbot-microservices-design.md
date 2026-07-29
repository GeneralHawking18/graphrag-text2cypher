# Thiết kế: Hoàn tất Chatbot GraphRAG & Triển khai Microservices

**Ngày:** 2026-07-30
**Trạng thái:** Chờ user duyệt

## 1. Bối cảnh & mục tiêu

Dự án hiện là 1 FastAPI monolith theo Clean Architecture (`src/features/knowledge_graph/...`), có:
- Luồng **ingest**: LangGraph state machine đọc Markdown → trích xuất Node/Edge bằng Gemini → ghi vào Neo4j.
- Luồng **chat**: `LangchainGraphQAService` dùng `GraphCypherQAChain` (LangChain) để hỏi-đáp Text-to-Cypher trên Neo4j — xử lý mỗi câu hỏi độc lập, không có bộ nhớ hội thoại, không streaming, không trả nguồn trích dẫn.
- 1 CLI script (`scripts/chat_cli.py`) gọi API qua `httpx` — chưa có giao diện web.
- Hạ tầng: 1 `docker-compose.yml` duy nhất chỉ chứa service `neo4j`.

Mục tiêu của thay đổi này:
1. Hoàn thiện chatbot: thêm **bộ nhớ hội thoại đa lượt (multi-turn)**, **streaming câu trả lời**, và **trích dẫn nguồn** (câu Cypher + kết quả dùng để suy luận).
2. Triển khai theo kiến trúc **microservices**, mỗi service là 1 Docker container riêng, code đặt trong thư mục `services/`.
3. Dùng **Chainlit** làm giao diện chatbot (framework Python dựng sẵn cho ứng dụng chat/RAG) thay vì tự xây frontend.

## 2. Kiến trúc tổng thể

5 container:

| Service | Vai trò | Build |
|---|---|---|
| `ingest-service` | FastAPI, expose `/api/kg/ingest`, chạy LangGraph ingestion pipeline (giữ nguyên logic hiện có) | tự build |
| `chat-service` | FastAPI, expose `/api/kg/chat` (streaming) và `/history/{thread_id}`, chạy LangGraph chat pipeline mới | tự build |
| `chat-ui` | Chainlit app, giao diện web, gọi HTTP sang `chat-service` | tự build |
| `neo4j` | Đồ thị tri thức | image chính thức `neo4j:5.20` |
| `mongodb` | Lưu checkpoint hội thoại (LangGraph checkpointer) | image chính thức |

```
services/
  ingest-service/
    src/...
    scripts/            # run_batch_ingestion.py, run_pilot_ingestion.py, ingest_doc.py (chuyển từ scripts/ gốc)
    pyproject.toml
    Dockerfile
  chat-service/
    src/...
    pyproject.toml
    Dockerfile
  chat-ui/
    app.py
    pyproject.toml
    Dockerfile
docker-compose.yml       # root, orchestrate cả 5 service
```

Mỗi service tự build (`ingest-service`, `chat-service`, `chat-ui`) có `pyproject.toml`/Dockerfile riêng, cài đặt độc lập qua `uv`, **không dùng chung 1 venv monolith**. `ingest-service` và `chat-service` đều cần vài file nhỏ dùng chung (`core/config.py`, `core/logging.py`, domain entity `GraphEntity`, `domain/exceptions.py`) — quyết định: **copy nhân bản** các file này vào từng service thay vì tạo `uv` workspace + package dùng chung, để tránh coupling giữa 2 service qua 1 package nội bộ. Chấp nhận trùng lặp vài chục dòng code; nếu sau này lượng code dùng chung phình to, có thể tách `uv` workspace lúc đó.

`docker-compose.yml`: mỗi service build từ context riêng (`services/<name>/`). Biến môi trường nối service qua tên: `NEO4J_URI=bolt://neo4j:7687`, `MONGODB_URI=mongodb://mongodb:27017`. `GOOGLE_API_KEY` cần khai báo ở cả `ingest-service` và `chat-service`.

## 3. Chat pipeline mới (LangGraph state machine)

Thay `GraphCypherQAChain` bằng 1 graph tường minh trong `chat-service`, cùng triết lý với `LangGraphIngestionService` đã có:

```
condense_question → generate_cypher → execute_cypher → synthesize_answer
```

- **`condense_question`**: LLM viết lại câu hỏi hiện tại + lịch sử hội thoại (lấy từ `state["messages"]`) thành 1 câu hỏi độc lập, không phụ thuộc ngữ cảnh trước đó (VD: "còn cái đó thì sao?" + lịch sử → "Kubeflow chạy trên nền tảng nào?"). Bắt buộc phải có bước này — nếu bỏ qua, bộ nhớ hội thoại "trông như hoạt động" (state được lưu) nhưng Cypher sinh từ câu hỏi mơ hồ sẽ sai.
- **`generate_cypher`**: tự lấy schema đồ thị hiện tại qua `Neo4jGraph.get_schema`/`refresh_schema()` (phần mà `GraphCypherQAChain` trước đây tự làm ngầm, giờ phải làm tường minh), rồi sinh câu Cypher từ câu hỏi đã condense.
- **`execute_cypher`**: chạy câu lệnh trên Neo4j, **chỉ cho phép đọc**, qua 2 lớp phòng thủ:
  1. Kiểm tra từ khoá cấm trước khi thực thi (`CREATE`, `MERGE`, `DELETE`, `SET`, `REMOVE`, `DROP`, các APOC write procedure) — chặn sớm ở tầng ứng dụng.
  2. Thực thi bằng **read transaction** của driver Neo4j (`session.execute_read`) thay vì `execute_write`/transaction mặc định — bản thân Neo4j server sẽ từ chối mọi câu lệnh ghi khi chạy trong read transaction, kể cả ở Community Edition.
  - Lưu ý: `docker-compose.yml` hiện dùng `neo4j:5.20` (Community Edition). Community Edition **không hỗ trợ tạo user/role riêng** (mọi user đều có quyền admin ngầm định — tính năng RBAC/tài khoản chỉ-đọc riêng là của Enterprise Edition, cần license). Vì vậy không thể tách quyền bằng tài khoản Neo4j riêng như cách làm thông thường; 2 lớp phòng thủ ở trên (keyword blocklist + read transaction) là cơ chế chặn ghi khả thi với Community Edition.
  - Đây là yêu cầu bắt buộc vì bỏ `GraphCypherQAChain` đồng nghĩa mất luôn validation có sẵn của nó, trong khi code hiện tại đang bật `allow_dangerous_requests=True`.
- **`synthesize_answer`**: sinh câu trả lời tự nhiên từ kết quả Cypher. **Đây là node duy nhất được stream token ra ngoài** — cần lọc theo node (dùng cơ chế stream theo tag/node name của `langgraph`, xác minh chính xác API tương ứng với phiên bản `langgraph` đã pin trong `pyproject.toml` ở bước viết code, vì API streaming có thể khác giữa các phiên bản).
- Câu Cypher + kết quả thô của 2 node trước được giữ trong `state` và trả kèm câu trả lời cuối cùng dưới dạng "nguồn trích dẫn" (không stream, chỉ đính kèm ở cuối).

### Bộ nhớ hội thoại & `thread_id`

- **Mongo là nguồn lưu trữ duy nhất** cho nội dung hội thoại, qua LangGraph checkpointer chính thức `langgraph-checkpoint-mongodb` (`MongoDBSaver`/`AsyncMongoDBSaver`). State lưu đủ: tin nhắn, câu Cypher, kết quả — phục vụ cả memory lẫn citation.
- **Không dùng data layer riêng của Chainlit** — Chainlit chỉ đóng vai trò client gọi API và hiển thị lại những gì `chat-service` trả về, tránh lưu trùng lặp hội thoại ở 2 nơi khác định dạng.
- `chat-ui` sinh `thread_id` (UUID) khi mở phiên chat mới, lưu ở `cl.user_session` (map với phiên trình duyệt qua session token mặc định của Chainlit). Mọi request gửi lên `chat-service` kèm `thread_id`; LangGraph dùng nó làm khoá checkpoint trong Mongo.
- Khi tải lại trang hoặc quay lại sau khi service restart, `chat-ui` gọi `GET /history/{thread_id}` sang `chat-service` để lấy lại toàn bộ lịch sử từ checkpoint Mongo, vẽ lại khung chat trước khi cho nhập tiếp.
- Nếu người dùng xoá cookie hoặc đổi máy: coi như phiên mới, không khôi phục được lịch sử cũ — chấp nhận được vì hệ thống không có đăng nhập/tài khoản.

## 4. Giao diện Chainlit (`chat-ui`)

- Chainlit app thuần, không chứa logic AI — chỉ gọi HTTP sang `chat-service`.
- Câu trả lời hiển thị dạng streaming qua SSE (`chat-service` trả `StreamingResponse`, Chainlit dùng `cl.Message.stream_token` để hiện từng token).
- Trích dẫn nguồn (Cypher + kết quả) gửi kèm ở cuối stream dưới dạng 1 sự kiện riêng, hiển thị qua `cl.Step`/`cl.Text` ở dạng thu gọn (người dùng bấm mới xem), không làm rối câu trả lời chính.

## 5. Dọn dẹp code cũ

- `scripts/chat_cli.py`: **xoá** sau khi `chat-ui` chạy ổn — Chainlit thay thế hoàn toàn vai trò CLI demo này.
- `scripts/ingest_doc.py`, `scripts/run_batch_ingestion.py`, `scripts/run_pilot_ingestion.py`: **chuyển** vào `services/ingest-service/scripts/`, sửa lại import path cho khớp cấu trúc service mới.
- `main.py` ở root (stub "Hello from knowledge-graph-builder!", không được `src/main.py` dùng tới): **xoá**.
- `docker-compose.yml`, `pyproject.toml`, `uv.lock` ở root: **thay thế** bởi các file tương ứng trong từng `services/*/` (mỗi service có `pyproject.toml`/`uv.lock` riêng); root chỉ giữ `docker-compose.yml` để orchestrate.
- `docs/architecture_and_algorithms.md` mục 5.3 (mô tả layout 1 app duy nhất): cập nhật lại sau khi triển khai xong, phản ánh kiến trúc microservices mới. Không chặn việc duyệt spec này.

## 6. Thứ tự triển khai

Để tránh vừa đổi kiến trúc vừa đổi logic cùng lúc (khó xác định nguyên nhân khi có lỗi), triển khai theo 3 giai đoạn:

1. **Giai đoạn 1**: Viết lại chat pipeline (LangGraph 4 node + Mongo checkpointer + streaming + citation) **ngay trong layout hiện tại** (monolith `src/features/knowledge_graph/...`), kiểm chứng chạy đúng qua `scripts/chat_cli.py` hiện có trước khi xoá nó.
2. **Giai đoạn 2**: Tách code vào `services/` (`ingest-service`, `chat-service`), viết Dockerfile riêng cho từng service, viết `docker-compose.yml` mới nối cả 5 service.
3. **Giai đoạn 3**: Dựng `chat-ui` (Chainlit), nối vào `chat-service` qua HTTP/SSE, xoá `scripts/chat_cli.py`, cập nhật tài liệu.

## 7. Ngoài phạm vi (out of scope)

- Đăng nhập/quản lý người dùng, phân quyền nhiều user.
- Scale ngang nhiều instance cho `chat-service`/`ingest-service` (kiến trúc hỗ trợ được nhờ Mongo checkpointer, nhưng không triển khai trong lần này).
- Triển khai lên cloud/production (Kubernetes, CI/CD) — chỉ dừng ở chạy bằng `docker-compose` local.
