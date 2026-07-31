# Knowledge Graph Builder — Chatbot GraphRAG

Hệ thống xây dựng Knowledge Graph (Neo4j) từ tài liệu văn bản và trả lời câu hỏi bằng GraphRAG
(Retrieval-Augmented Generation dựa trên đồ thị): một service trích xuất Node/Edge từ tài liệu và
nạp vào Neo4j, một service chatbot dịch câu hỏi tự nhiên sang Cypher chỉ-đọc, chạy trên Neo4j rồi
tổng hợp câu trả lời bằng LLM (Gemini), cùng một giao diện chat để tương tác.

## Yêu cầu

- Docker
- Docker Compose

## Cài đặt & chạy

1. Copy file cấu hình mẫu và điền giá trị thật:

   ```bash
   cp .env.example .env
   ```

   Mở `.env` và điền tối thiểu:
   - `GOOGLE_API_KEY` — API key Google AI Studio (Gemini). Bắt buộc, không có giá trị mặc định.
   - `NEO4J_PASSWORD` — mật khẩu Neo4j (nên đổi khỏi giá trị mẫu trước khi chạy thật).

2. Build và chạy toàn bộ stack:

   ```bash
   docker compose up --build
   ```

## Các service & port mặc định

| Service | Port host mặc định | Ghi chú |
|---|---|---|
| `chat-ui` | `http://localhost:8501` | Giao diện chat (Chainlit) |
| `chat-service` | `http://localhost:8002` | API chatbot (`POST /api/kg/chat`, `GET /api/kg/history/{thread_id}`) |
| `ingest-service` | `http://localhost:8001` | API nạp tài liệu vào Knowledge Graph (`POST /api/kg/ingest`) |
| `neo4j` | `http://localhost:7474` (UI), `bolt://localhost:7687` | Cơ sở dữ liệu đồ thị |
| `mongodb` | `mongodb://localhost:27018` | Lưu checkpoint/lịch sử hội thoại |

Mọi port host ở trên có thể override qua biến môi trường tương ứng (`CHAT_UI_PORT`,
`CHAT_SERVICE_PORT`, `INGEST_SERVICE_PORT`, `NEO4J_HTTP_PORT`, `NEO4J_BOLT_PORT`, `MONGODB_PORT`)
— xem `docker-compose.yml` để biết chi tiết.

## Tài liệu kiến trúc

Xem `docs/architecture_and_algorithms.md` để biết chi tiết thuật toán GraphRAG, kiến trúc Clean
Architecture, và hướng dẫn vận hành đầy đủ (bao gồm lưu ý quan trọng về `NEO4J_AUTH` và named volume).
