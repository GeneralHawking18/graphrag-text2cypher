# Benchmark

Đo **độ chính xác câu trả lời** của hệ GraphRAG. Chỉ số phụ về sức khoẻ graph nằm ở
`bench/graph_health.py`.

## Chạy

```bash
docker compose up -d                       # cần neo4j + chat-service
cd services/chat-service
uv run python ../../bench/run_bench.py     # chạy 40 câu, ghi vào bench/results/
```

So hai lần chạy:

```bash
uv run python ../../bench/run_bench.py --compare bench/results/A.json bench/results/B.json
```

Kiểm bộ đề mà không gọi API:

```bash
uv run python ../../bench/run_bench.py --dry-run
```

## Bốn chỉ số

| Chỉ số | Đo gì | Vì sao quan trọng |
|---|---|---|
| **Answer Recall** | đúng trên `single_hop` + `multi_hop` | chỉ số tổng |
| **Multi-hop Recall** | riêng câu nhiều bước | **lý do tồn tại của graph**. Không thắng ở đây thì graph vô nghĩa |
| **Abstention Accuracy** | câu ngoài phạm vi có nói "không tìm thấy" không | graph luôn tìm được *thứ gì đó*; nhóm này bắt thói bịa |
| **No-regression** | `single_hop` không được tệ đi | nghiên cứu MSU/Meta đo được graph **thua** vector ở câu một bước (63,0 vs 64,8) |

Chỉ số cuối hay bị bỏ qua: nếu graph làm câu đơn giản tệ đi mà chỉ giỏi câu phức tạp,
tổng thể có thể **lỗ**.

## Ba nguyên tắc của bộ đề

1. **Đáp án lấy từ tài liệu gốc, không lấy từ graph.** Lấy từ graph thì chỉ đo được cái
   graph đã có, không đo được cái nó **thiếu** — mà thiếu mới là lỗi chính.
2. **Chấm bằng so khớp chuỗi, không bằng LLM.** Chạy lại luôn ra cùng kết quả, chấm
   không tốn lượt gọi nào, và không phải tin vào phán đoán của một model để đọc kết quả.
3. **Bộ đề đóng băng.** Sửa đề sau khi thấy điểm là tự lừa mình. Thêm câu thì thêm vào
   cuối, tăng `meta.version`, và ghi rõ từ lần chạy nào mới có.

## Nhóm "ngoài phạm vi" — nhóm hay bị quên nhất

10 câu cố ý nghe **rất giống** chủ đề MLOps của corpus nhưng đáp án không có trong 23
file. Ví dụ `X10` hỏi độ trễ p99 **thực đo** — corpus chỉ có ràng buộc thiết kế
`<100ms`, không có số đo. Trả lời `<100ms` là bịa, dù nghe rất hợp lý.

Tỷ lệ bịa ở nhóm này thường **tăng** sau khi thêm graph, vì cứ đi vài bước là chạm được
vào cái gì đó liên quan mơ hồ. Không đo nhóm này thì sẽ không thấy nó.
