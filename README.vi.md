# Knowledge Graph Builder — Chatbot GraphRAG

[English](README.md) · Tiếng Việt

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

## ⚠️ Trước khi deploy ra ngoài localhost

Chatbot sinh Cypher bằng LLM rồi chạy trực tiếp trên Neo4j. Lớp kiểm tra trong `CypherQuery` **không
phải biên bảo mật** — nó đã bị vượt qua bằng nhiều cách trong thử nghiệm thật, và biên bảo mật duy
nhất đáng tin là cấu hình phía Neo4j server. Chạy trên máy cá nhân thì rủi ro thấp; **trước khi mở ra
mạng, đọc [đặc tả bài toán](docs/design/2026-08-01-cypher-trust-boundary-problem.md)**.

Bộ test `services/chat-service/tests/integration/test_cypher_trust_boundary.py` là tiêu chí nghiệm
thu cho việc đó, nên **hiện đang đỏ 11/31 một cách có chủ ý** — đây không phải hồi quy. Test đơn vị
(`pytest -m "not integration"`) vẫn xanh hoàn toàn.

## Tài liệu kiến trúc

Xem `docs/architecture_and_algorithms.md` để biết chi tiết thuật toán GraphRAG, kiến trúc Clean
Architecture, và hướng dẫn vận hành đầy đủ (bao gồm lưu ý quan trọng về `NEO4J_AUTH` và named volume).

## Benchmark và sổ thí nghiệm

- Bộ đo: [`bench/README.md`](bench/README.md), bản dễ hiểu: [`docs/bench-cam-nang.md`](docs/bench-cam-nang.md)
- Sổ thí nghiệm (số trước–sau, kết luận từng lần đo): [`docs/experiments/README.md`](docs/experiments/README.md)

## Giấy phép

Mã nguồn: MIT (`LICENSE`). Corpus đo là bản dịch tiếng Việt khoá học Made With ML, không kèm repo; ghi công và trích dẫn: xem `NOTICE.md`.
