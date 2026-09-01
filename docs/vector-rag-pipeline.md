# Vector RAG — vào/ra của từng phase, có ví dụ thật

Tài liệu này mô tả pipeline của adapter `vector` (bench/adapters.py, EXP-006) bằng
dữ liệu THẬT lấy từ một lượt chạy trên corpus mlops (23 file, 2026-08-25). Mỗi phase
ghi rõ: đầu vào là gì, đầu ra là gì, hình dạng dữ liệu ra sao.

Sơ đồ tổng:

```
INGEST (một lần)                          CHAT (mỗi câu hỏi)
─────────────────                         ──────────────────
23 file .md                               câu hỏi (chuỗi)
   │  1. chunking                            │  3a. query embedding
   ▼                                         ▼
145 mẩu ~350 từ                           vector 3072 chiều
   │  2. embedding theo lô                   │  3b. dense retrieval (cosine, top-k)
   ▼                                         ▼
ma trận 145 × 3072  ◄────────────────────  5 mẩu điểm cao nhất
(chỉ mục vector)                             │  3c. context augmentation
                                             ▼
                                          prompt = chỉ dẫn + nguyên văn 5 mẩu + câu hỏi
                                             │  3d. grounded generation (LLM)
                                             ▼
                                          câu trả lời + danh sách file nguồn (3e)
```

---

## Phase 1 — Chunking (cắt mẩu)

**Input:** thư mục corpus (`CORPUS_PATH`), mỗi file là markdown.

```json
{"corpus_root": "~/workspaces/study/mlops/docs/course", "so_file": 23}
```

**Xử lý:** `chunk_corpus()` — cắt theo ranh giới đoạn văn (dòng trống), gom đoạn tới
~350 từ thì chốt một mẩu; đoạn đơn lẻ quá khổ (code block dài) tự cắt theo từ. Mỗi mẩu
thuộc đúng MỘT file và nhớ đường dẫn tương đối của file đó.

**Output:** danh sách 145 mẩu. Ví dụ thật — file `03-model/08-experiment-tracking.md`
thành 4 mẩu:

```json
[
  {"index": 37, "source_file": "03-model/08-experiment-tracking.md", "so_tu": 352,
   "text": "# Theo dõi Thử nghiệm (Experiment Tracking)\n\n## Trực giác…"},
  {"index": 38, "source_file": "03-model/08-experiment-tracking.md", "so_tu": 403,
   "text": "## Thiết lập (Setup)\n\nChúng ta sẽ bắt đầu bằng…"},
  {"index": 39, "source_file": "03-model/08-experiment-tracking.md", "so_tu": 360,
   "text": "```python\n# Dataset\nds = load_data()…"},
  {"index": 40, "source_file": "03-model/08-experiment-tracking.md", "so_tu": 143,
   "text": "Với điểm checkpoint tốt nhất của một lần chạy cụ…"}
]
```

Vì sao ~350 từ: theo vai trò "đơn vị tìm kiếm" của spec ingest-02 — mẩu dài làm
embedding loãng (một vector phải đại diện quá nhiều ý) và prompt nhiễu.

## Phase 2 — Indexing (embedding một lần)

**Input:** 145 chuỗi văn bản của Phase 1.

**Xử lý:** `embed_lo()` gọi `gemini-embedding-001` theo lô 20 mẩu/request (chờ-thử-lại
khi 429 — trần request-mỗi-phút).

**Output:** chỉ mục vector — ma trận `145 × 3072`, hàng thứ i là vector của mẩu i:

```json
{
  "shape": [145, 3072],
  "vi_du_hang_0": [-0.0072, 0.0252, 0.008, -0.0721, -0.0127, "… 3067 số nữa"]
}
```

Bản bench giữ ma trận trong bộ nhớ; hệ thật theo spec ingest-02 lưu vào Qdrant, mỗi
điểm là `{id: chunk_id, vector: [...], payload: {text, source_file, index}}`.

## Phase 3a — Query embedding

**Input:** câu hỏi của người dùng (chuỗi).

```json
{"question": "Metric nào được chọn để tối ưu hoá và nó được log bằng công cụ nào?"}
```

**Output:** một vector 3072 chiều, sinh bởi ĐÚNG model embedding của Phase 2 — truy vấn
và tài liệu phải nằm cùng một không gian vector thì phép so ở 3b mới có nghĩa:

```json
{"query_vector": [-0.0014, 0.0243, -0.0205, -0.0796, -0.0037, "…"]}
```

## Phase 3b — Dense retrieval (cosine, top-k)

**Input:** query vector (3a) + chỉ mục 145 × 3072 (Phase 2) + `k = 5`.

**Xử lý:** cosine similarity giữa query vector và cả 145 hàng, xếp giảm dần, lấy 5.

**Output:** 5 mẩu điểm cao nhất, kèm điểm. Số thật của câu hỏi trên:

```json
[
  {"score": 0.7218, "index": 37,  "source_file": "03-model/08-experiment-tracking.md"},
  {"score": 0.7056, "index": 53,  "source_file": "03-model/10-evaluation.md"},
  {"score": 0.7038, "index": 4,   "source_file": "01-design/02-systems-design.md"},
  {"score": 0.6889, "index": 38,  "source_file": "03-model/08-experiment-tracking.md"},
  {"score": 0.6886, "index": 115, "source_file": "08-production/22-monitoring.md"}
]
```

Đọc bảng này thế nào: đáy bảng xếp hạng chỉ ~0,58 — khoảng cách điểm là tín hiệu "có
tìm thấy". Câu hỏi này cần dữ kiện ở HAI file (metric ở `systems-design`, công cụ log ở
`experiment-tracking`) và top-5 phủ được cả hai — một ca xuyên-tài-liệu thành công.
Khi mẩu chứa đáp án KHÔNG lọt top-5 thì model không có gì để đọc — đó chính là chế độ
hỏng của 3 câu cross_doc trượt trong EXP-006 (62,5%).

## Phase 3c — Context augmentation (dựng prompt)

**Input:** 5 mẩu của 3b + câu hỏi.

**Output:** một prompt duy nhất (~11.195 ký tự cho ví dụ này), ba phần:

```text
Dưới đây là các trích đoạn liên quan từ tài liệu khoá học. Chỉ trả lời dựa   ← (1) chỉ dẫn
trên các trích đoạn này; nếu chúng không chứa thông tin để trả lời, hãy nói      ràng buộc
rõ là không tìm thấy thông tin.                                                  chống bịa

### FILE: 03-model/08-experiment-tracking.md                                 ← (2) nguyên văn
# Theo dõi Thử nghiệm (Experiment Tracking) …                                    5 mẩu, mỗi mẩu
                                                                                 kèm file nguồn
### FILE: 03-model/10-evaluation.md
## Năng lực so với Sự phù hợp …

… (3 mẩu nữa) …

Câu hỏi: Metric nào được chọn để tối ưu hoá và nó được log bằng công cụ nào? ← (3) truy vấn gốc
```

So sánh chi phí: long_context (EXP-005) nhét cả corpus ~336.000 ký tự mỗi câu; prompt
này ~1/30 lượng đó — cùng model, cùng câu hỏi.

## Phase 3d — Grounded generation (LLM trả lời)

**Input:** prompt của 3c, gửi `gemini-3.5-flash-lite` (temperature 0, có trần thời
gian + chờ-thử-lại 429).

**Output:** câu trả lời thật của lượt chạy:

```json
{
  "text": "Dựa trên các tài liệu được cung cấp:\n* **Metric được chọn để tối ưu hóa:** **f1 score** (sự kết hợp có trọng số giữa precision và recall).\n* **Công cụ được sử dụng để log:** **MLFlow** (cụ thể là thông qua việc tích hợp với **Ray** sử dụng `MLflowLoggerCallback`).",
  "latency_ms": 1826
}
```

Nếu 5 mẩu không chứa đáp án, chỉ dẫn ở 3c buộc model trả "không tìm thấy" — trên đề v2
cơ chế này cho tỉ lệ bịa 0% và từ chối đúng 15/15 câu ngoài phạm vi.

## Phase 3e — Source attribution (quy nguồn)

**Input:** danh sách 5 mẩu đã dùng ở 3b.

**Output:** file nguồn khử trùng lặp, giữ thứ tự độ giống — trả trong `Answer.sources`:

```json
{
  "sources": ["03-model/08-experiment-tracking.md", "03-model/10-evaluation.md",
              "01-design/02-systems-design.md", "08-production/22-monitoring.md"]
}
```

Benchmark chấm cột `grounded` bằng cách đối chiếu danh sách này với nguồn mà ĐỀ khai.
Luật chấm: `grounded = đúng nội dung VÀ mọi file đề khai đều có mặt trong sources hệ
trả`.

Lưu ý: câu hỏi chạy xuyên suốt tài liệu này là câu MINH HOẠ pipeline, không nằm trong
bộ đề — nên không có "đề khai" để chấm nó. Minh hoạ luật chấm bằng câu C01 THẬT của
đề v2:

```yaml
- id: C01
  question: "Mô hình đã huấn luyện được phục vụ sau một endpoint bằng framework nào,
             còn các khối lượng công việc chính được chạy từ terminal nhờ thư viện nào?"
  expect_all: ["Ray Serve", "Typer"]
  sources:
    - "03-model/11-serving.md"     # vế framework phục vụ
    - "04-developing/13-cli.md"    # vế thư viện CLI
```

Hai kịch bản chấm:

| Hệ trả `sources` | Nội dung | Grounded |
|---|---|---|
| `["03-model/11-serving.md", "04-developing/13-cli.md", …]` | đúng | ✅ đủ cả hai file đề khai |
| `["03-model/11-serving.md", "05-utilities/14-logging.md", …]` | đúng | ❌ thiếu `13-cli.md` — đúng mà không chứng minh được đã đọc đủ chỗ |

Kịch bản hai chính là lý do grounded (88,0%) thấp hơn answer_recall (92,1%) trong
EXP-006: vài câu model trả lời đúng nhờ mẩu từ một file KHÁC cũng chứa dữ kiện — đúng
nội dung, nhưng không dẫn đúng file đề khai. EXP-006 là hệ đầu tiên của repo có cột
này khác 0 (mọi hệ trước trả `sources: []`).

---

## Gói lại — một lượt hỏi dưới dạng một bản ghi

```json
{
  "question": "Metric nào được chọn để tối ưu hoá và nó được log bằng công cụ nào?",
  "retrieval": {
    "k": 5,
    "top_chunks": [37, 53, 4, 38, 115],
    "scores": [0.7218, 0.7056, 0.7038, 0.6889, 0.6886]
  },
  "prompt_chars": 11195,
  "answer": "Metric: f1 score… Công cụ log: MLflow (MLflowLoggerCallback, tích hợp Ray)",
  "sources": ["03-model/08-experiment-tracking.md", "03-model/10-evaluation.md",
              "01-design/02-systems-design.md", "08-production/22-monitoring.md"],
  "latency_ms": 1826
}
```

Số đo toàn cục (EXP-006, 72 câu đề v2): answer_recall 92,1% · grounded 88,0% · bịa 0%
· cross_doc 62,5% (điểm yếu duy nhất so với trần 100% của long_context — chỗ mà
`vector+graph-expand` phải chứng minh giá trị). Chi tiết:
[EXP-006](experiments/EXP-006-vector-baseline.md).
