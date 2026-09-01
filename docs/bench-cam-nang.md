# Cẩm nang benchmark — bản dễ hiểu

Tài liệu này giải thích bộ đo bằng lời thường, cho người mới đọc lần đầu. Bản kỹ thuật
đầy đủ: [`bench/README.md`](../bench/README.md) · đặc tả:
[v1](superpowers/specs/2026-08-12-benchmark-design.md),
[v2](superpowers/specs/2026-08-21-benchmark-v2-design.md) · kết quả từng lần đo:
[sổ thí nghiệm](experiments/README.md).

## Benchmark là gì, để làm gì

Là một **đề thi cố định** cho chatbot tài liệu: 72 câu hỏi (đề v2, đóng băng
2026-08-23), mỗi câu có sẵn đáp án đúng lấy từ tài liệu gốc. Hệ nào muốn được đánh giá
thì "vào thi" — trả lời hết 72 câu, máy chấm tự động, ra một bảng điểm.

Nó tồn tại vì một lý do: **"cải thiện" mà không có cặp số trước–sau thì chỉ là cảm
giác.** Dự án này từng sửa prompt, sửa chunk, sửa schema nhiều lần mà không lần nào
biết chắc có khá lên thật không. Từ khi có đề thi cố định, mỗi thay đổi đều bị phán
bằng điểm số.

## Đề thi gồm những nhóm câu nào

| Nhóm | Đo cái gì | Ví dụ |
|---|---|---|
| `single_hop` — một bước | tra cứu một sự kiện trong một đoạn | *"Công cụ theo dõi thử nghiệm nào được dùng?"* |
| `multi_hop` — nhiều bước | nối 2 ý trong **cùng một** tài liệu | *"Công ty nào dùng công cụ mà khoá học chọn?"* |
| `cross_doc` — xuyên tài liệu | ghép dữ kiện từ **≥2 file khác nhau** — môn thi riêng của graph | *"Metric được chọn được log bằng công cụ nào?"* (metric ở file 01, công cụ ở file 08) |
| `overview` — tổng quan | nhìn được bức tranh lớn | *"Khoá học gồm những giai đoạn nào?"* |
| `out_of_scope` — ngoài phạm vi | biết nói "không tìm thấy" thay vì bịa | hỏi về thứ tài liệu không nhắc |
| `trap` — bẫy tiền đề | không xuôi theo câu hỏi chứa tiền đề sai | *"Vì sao chọn TensorBoard?"* (thực tế chọn MLflow — đáp "không thấy" **hoặc** cải chính "là MLflow" đều đạt) |

Ngoài cột **đúng/sai**, mỗi câu còn được chấm cột thứ hai: **có nguồn (grounded)** —
trả lời đúng *và* chỉ ra được đáp án lấy từ file nào. Cột này tách "bot đọc tài liệu
thật" khỏi "bot trả lời bằng trí nhớ có sẵn của model".

## Sáu nút của công cụ chấm

Tất cả nằm trong một chương trình: `bench/run_bench.py`. Chạy từ gốc repo:

```bash
set -a && source .env && set +a && export CHAT_SERVICE_PORT=8002
uv run --project services/chat-service python bench/run_bench.py <nút>
```

### 1. `--dry-run` — soát đề, không thi

Kiểm đề thi mà không gọi AI nào (miễn phí, vài giây): id trùng, thiếu đáp án, group
sai, và quan trọng nhất — **mọi trích dẫn bằng chứng phải nguyên văn có thật trong
corpus**, máy đối chiếu từng chữ. Đề chỉ được đóng băng khi nút này sạch.

### 2. `--system <tên>` — cho một thí sinh vào thi

```bash
uv run ... run_bench.py --system vector
```

Chạy hết 72 câu, in bảng điểm, lưu một file JSON vào `bench/results/`. Bốn thí sinh
hiện có:

| Tên | Là ai |
|---|---|
| `no_retrieval` | LLM trần, không đọc tài liệu — **điểm sàn**: hệ nào thua nó là công cốc |
| `graphrag` | chat-service hiện tại (dịch câu hỏi → Cypher → tra graph) |
| `long_context` | nhét cả 23 file vào prompt, không truy xuất gì — **điểm trần** |
| `vector` | tìm 5 đoạn văn giống câu hỏi nhất rồi trả lời từ đó |

### 3. `--compare A.json B.json` — cùng thí sinh, trước và sau khi sửa

Bảng trước/sau + danh sách câu nào từ trượt thành đậu và ngược lại. Dùng khi bạn vừa
tinh chỉnh một hệ và muốn biết nó khá lên hay tệ đi.

### 4. `--compare-systems A.json B.json C.json ...` — xếp hạng nhiều thí sinh

Nhiều hệ cạnh nhau trên cùng đề, kèm cột chênh so với hệ đầu tiên (thường đặt
`no_retrieval` đứng đầu để thấy truy xuất *thực sự* đóng góp bao nhiêu).

### 5. `--noise-band r1.json r2.json r3.json` — đo độ rung

LLM không cho điểm y hệt nhau mỗi lần chạy. Nhận 3 file điểm của **cùng một hệ chạy 3
lần y hệt**, tính ra độ rung của từng chỉ số (ví dụ Answer Recall ±5,3), lưu vào
`bench/noise.json`. Không có số này thì "tăng 4 điểm" không phân biệt được với may rủi.

### 6. `--gate trước.json sau.json` — trọng tài phán quyết

So hai file điểm **và đối chiếu với độ rung** rồi phán:

| Phán quyết | Nghĩa | Exit code |
|---|---|---|
| `PASS` | có chỉ số tăng vượt độ rung, không chỉ số nào tụt → **giữ thay đổi** | 0 |
| `NEUTRAL` | chênh lệch nằm trong độ rung → chưa chứng minh được gì → không đủ cớ giữ | 1 |
| `FAIL` | có chỉ số tụt quá độ rung → **hoàn nguyên** | 2 |

Luật sắt: chưa chạy gate thì chưa được viết chữ "cải thiện" vào bất cứ đâu.

## Chúng nối với nhau thành quy trình

```
--dry-run            soát đề          (một lần, khi ra đề)
--system             thi → file điểm
--noise-band         3 file giống nhau → độ rung   (một lần cho mỗi phiên bản đề)
--compare / --gate   trước–sau một hệ → phán giữ/bỏ
--compare-systems    nhiều hệ → bảng xếp hạng
```

Thứ tự khi bắt đầu một vòng cải tiến: **đóng thước** (đề dry-run sạch) → **đo độ rung**
(3 lượt) → **đóng cọc mốc** (ghi sổ) → từ đó mỗi thay đổi chỉ tốn một lượt thi + một
lần gate.

Hai luật đi kèm:

- **Đề đóng băng.** Sửa đề sau khi thấy điểm là tự lừa mình. Muốn thêm câu thì nâng
  phiên bản (v3), thêm vào cuối, và chạy lại *mọi* hệ.
- **Không so điểm khác phiên bản đề.** Điểm đề v1 (40 câu) và đề v2 (72 câu) không cùng
  thang — mọi nút so sánh tự từ chối chạy khi hai file khác phiên bản.

## Bảng xếp hạng hiện tại (đề v2, cột Answer Recall)

| Hệ | Điểm | Đọc thế nào |
|---|---|---|
| `long_context` | **100,0%** | trần — nhét cả kho vào context thì trả lời được hết, tức đề không có câu nào "vô vọng" |
| `vector` | **92,1%** | top-5 đoạn văn thô nhất đã đạt 92% của trần; grounded 88%; phần thiếu dồn vào `cross_doc` (62,5%) |
| `no_retrieval` | 23,7% | sàn — đề v2 đã vá lỗ "LLM thuộc bài": nhóm dữ kiện riêng nó 0/6 |
| `graphrag` | 15,8% | thua cả sàn; `cross_doc` 0/8 — thua ở chính môn thi của graph |

(Nguồn: [EXP-004](experiments/EXP-004-moc-de-v2.md) ·
[EXP-005](experiments/EXP-005-long-context.md) ·
[EXP-006](experiments/EXP-006-vector-baseline.md). Độ rung Answer Recall: ±5,3.)

Ba dòng rút ra từ bảng: khoảng cách 100 ↔ 15,8 là **thiệt hại thuần của khâu truy
xuất** chứ không phải do đề khó; vector đã lấy lại gần hết phần đó; chỗ đứng còn lại
duy nhất của graph là 37,5% câu xuyên tài liệu mà vector chưa với tới.
