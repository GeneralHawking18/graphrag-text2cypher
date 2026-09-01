# Benchmark

Đo **độ chính xác câu trả lời**, và đo **bất kỳ hệ retrieval nào** — không riêng GraphRAG.

> Mới đọc lần đầu? Bắt đầu từ [bản dễ hiểu](../docs/bench-cam-nang.md) — giải thích đề
> thi, sáu chế độ chạy, và bảng xếp hạng hiện tại bằng lời thường.

Bộ đề (`questions.yaml`) không biết hệ nào đang trả lời. Hệ thống đến từ `adapters.py`.
Mai bạn dựng vector RAG, hybrid, rerank hay agentic RAG thì chỉ thêm một adapter là so
ngang được trên **cùng bộ đề, cùng cách chấm**. Không có ranh giới này thì mỗi hệ đo
bằng thước riêng và mọi so sánh đều vô nghĩa.

## Ba hệ thống

| `--system` | Là gì | Trạng thái |
|---|---|---|
| `no_retrieval` | hỏi thẳng LLM, **không** tài liệu | ✅ chạy được |
| `graphrag` | chat-service hiện tại (Text-to-Cypher) | ✅ chạy được |
| `vector` | RAG vector thuần, top-k chunk | ⏳ cần kho vector từ spec 02 |

**`no_retrieval` là mốc quan trọng nhất và hay bị bỏ qua nhất.** Corpus là tài liệu MLOps
phổ biến (MLflow, Ray, FastAPI) nên LLM biết sẵn khá nhiều. Nếu GraphRAG chỉ hơn nó vài
điểm thì công sức dựng graph gần như không đóng góp gì — và không đo thì không biết.

## Chạy

```bash
docker compose up -d
cd services/chat-service

uv run python ../../bench/run_bench.py --system no_retrieval   # mốc sàn, chạy trước
uv run python ../../bench/run_bench.py --system graphrag
```

Xếp các hệ cạnh nhau — **đặt mốc đối chứng lên đầu**, cột chênh lệch tính theo nó:

```bash
uv run python ../../bench/run_bench.py --compare-systems \
    bench/results/<...>-no_retrieval-<...>.json \
    bench/results/<...>-graphrag-<...>.json
```

So hai lần chạy **cùng một hệ** (trước/sau một cải tiến):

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

1. **Đáp án lấy từ tài liệu gốc, không lấy từ graph** (cũng không lấy từ kho vector). Lấy từ graph thì chỉ đo được cái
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
