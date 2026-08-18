# EXP-003 — mốc hệ thống

**Ngày:** 2026-08-18 · **Mức:** B · **Nhánh:** `exp/002-entity-id-exact-match`

**Giả thuyết:** giả định nền của cả dự án — graph giúp trả lời tốt hơn LLM trần, rõ nhất
ở câu nhiều bước, vì đó là thứ duy nhất biện minh cho công sức dựng graph.

**Phán quyết: SAI.** GraphRAG thua `no_retrieval` 16,6 điểm Answer Recall, và thua nặng
nhất (−25,0) đúng ở câu nhiều bước.

## Điều kiện đo

Cả hai lượt trên code HEAD, cùng bộ đề v1 40 câu, cùng cách chấm bằng so khớp chuỗi.

- DB xoá sạch (`DETACH DELETE`) rồi nạp lại toàn bộ 23 file — §8.1
- 115 chunk, 0 chunk lỗi → 784 node / 492 cạnh trích được → 520 node / 482 quan hệ
- **17 loại quan hệ** (trước đây 177) · 85/520 node cô lập (16,3%) · 0 node có
  `descriptions` dạng mảng, đúng HEAD
- Ingest bằng `flash-lite`, **không** bằng `gemini-3.6-flash` như compose mặc định:
  model đó chỉ 20 lượt/ngày trên free tier, không nạp nổi 115 chunk. Hệ được đo là
  *GraphRAG nạp bằng flash-lite*.

## Kết quả

| Chỉ số | `no_retrieval` | `graphrag` | Chênh | Đọc |
|---|---|---|---|---|
| Một bước | 25,0% | 16,7% | −8,3 | ❌ hồi quy |
| **Nhiều bước ★** | **66,7%** | **41,7%** | **−25,0** | ❌ hỏng chỗ quan trọng nhất |
| Tổng quan | 33,3% | 50,0% | +16,7 | ✅ |
| Ngoài phạm vi | 60,0% | 100,0% | +40,0 | ✅ |
| **ANSWER RECALL** | **45,8%** | **29,2%** | **−16,6** | ❌ |
| Tỉ lệ bịa | 40,0% | 0,0% | −40,0 | ✅ |
| Độ trễ p50 | 1662ms | 3300ms | +1638 | — |

Chỗ GraphRAG thắng là thật: nó **không bịa câu nào** và từ chối đúng 10/10 câu ngoài
phạm vi. Nó trung thực, chỉ là không tìm được.

Ghi chú: 1/40 câu (`S11`) lỗi tầng vận chuyển, tính là trượt. Dưới ngưỡng dừng.

## Nút thắt nằm ở truy vấn, không ở ingest

Cypher sinh ra cho các câu nhiều bước trượt:

```
M06  MATCH (n)-[r]-(m) WHERE toLower(n.id) CONTAINS toLower("Công cụ theo dõi thử nghiệm")
M01  MATCH (n)-[r]-(m) WHERE toLower(n.id) CONTAINS toLower("experiment tracking")
```

Nó khớp **cụm từ trong câu hỏi tiếng Việt** vào `n.id`, trong khi `n.id` là tên thực thể
(`MLflow`). Đối chiếu với độ phủ đo ở [EXP-002](EXP-002-entity-id-exact-match.md): graph
**chứa** đủ thực thể đáp án cho 6/12 câu nhiều bước. Dữ kiện có, tầng Text-to-Cypher
không với tới.

Kéo theo hai điều cho việc chọn hướng tiếp theo:

1. Tinh chỉnh thêm prompt trích xuất, chuẩn hoá id (I1), hay gộp mô tả sẽ **không** mua
   được bao nhiêu điểm. EXP-002 đã bác bỏ một hướng ingest; đây là bằng chứng hệ thống
   cho cùng kết luận, ở quy mô rộng hơn.
2. `no_retrieval` đạt 66,7% câu nhiều bước mà không đọc tài liệu nào, vì corpus là tài
   liệu MLOps phổ biến. Mọi hệ retrieval dựng sau này phải so với ngưỡng đó, không so
   với 0.

## Hai lỗi hạ tầng phải chặn trước khi có số này

Cả hai đều cho ra con số trông hợp lệ, không cái nào báo lỗi.

**Image Docker không phải code HEAD.** `docker compose up -d` dùng lại image có sẵn;
`ingest-service` build 05/08, `chat-service` build 03/08 — trước cả `c6ffdb4`. Lượt nạp
đầu ra **480 chunk** thay vì 115 mới lộ ra. §8.1 đòi "code HEAD" nhưng không có bước
build lại, nên mốc suýt đo code cũ 13–15 ngày.

**Bench chấm điểm cho hệ nó không kết nối nổi.** Adapter hardcode cổng 8012, compose
xuất bản 8002. Cả 40 câu `ConnectError`, bảng vẫn in "ANSWER RECALL 0.0% · Tỉ lệ bịa
100%" và ghi vào `bench/results/`. Dấu hiệu duy nhất là p50 = 0ms. Đã vá: cổng lấy từ
`CHAT_SERVICE_PORT`, và lỗi vận chuyển ≥ 1/5 số câu thì dừng với exit 2.

**Học được:** → [[image-cu-khong-bao-loi]] · [[cache-thung-xac-nhan-gia-thuyet]]
