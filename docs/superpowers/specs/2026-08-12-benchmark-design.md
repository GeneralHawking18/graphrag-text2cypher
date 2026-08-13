# Benchmark — đặc tả

> Tài liệu này đặc tả bộ đo chất lượng cho hệ hỏi-đáp tài liệu. Nó **cắt ngang** ba spec
> ingest ([00 tổng](2026-08-12-ingest-00-kien-truc-tong.md),
> [01 làm sạch](2026-08-12-ingest-01-lam-sach-design.md),
> [02 hai kho](2026-08-12-ingest-02-hai-kho-design.md),
> [03 gộp trùng](2026-08-12-ingest-03-gop-trung-design.md)) — mỗi spec đó phải chứng minh
> giá trị bằng số đo từ đây.
>
> Trạng thái hiện tại: giai đoạn 1 đã cài (`bench/`, commit `0e9e945`), **chưa chạy lần
> nào** vì Docker daemon đang tắt.

## 1. Mục tiêu

Trả lời được ba câu hỏi, bằng số:

1. **Hệ hiện tại tốt đến đâu?** — một con số làm mốc.
2. **Một thay đổi làm nó tốt lên hay tệ đi, ở chỗ nào?** — chênh lệch theo từng nhóm.
3. **Graph có đáng công không?** — so với các hệ retrieval khác trên cùng thước đo.

Câu thứ ba là lý do benchmark phải **độc lập với hệ thống** ngay từ thiết kế, không phải
thêm vào sau.

## 2. Phi mục tiêu

| Không làm | Vì sao |
|---|---|
| Chấm điểm chủ quan về "câu trả lời hay" | Không lặp lại được, không so sánh được giữa các lần chạy |
| So sánh với hệ thống của người khác | Corpus riêng, không có ý nghĩa đối chuẩn ngành |
| Đo mọi khía cạnh có thể đo | Bộ đo phình ra là bộ đo không ai chạy |
| Thay thế việc dùng thử thật | Benchmark bắt lỗi hồi quy, không thay được phản hồi người dùng |

## 3. Bốn nguyên tắc

### N1. Bộ đề độc lập với hệ thống

Bộ đề mô tả **câu hỏi và đáp án đúng**. Hệ nào trả lời là việc của adapter.

Không có ranh giới này thì mỗi hệ đo bằng thước riêng, và mọi so sánh đều vô nghĩa. Đây
là lỗi đã mắc ở bản đầu tiên (bộ đề gọi thẳng `chat-service`) và đã sửa.

### N2. Đáp án lấy từ tài liệu gốc, không lấy từ graph

Nếu đáp án lấy từ graph thì benchmark chỉ đo được cái graph **đã có**, không đo được cái
nó **thiếu** — mà thiếu mới là lỗi chính cần phát hiện.

Hệ quả: mỗi câu phải ghi `source` (file) và `quote` (trích dẫn nguyên văn) làm bằng chứng.

### N3. Chấm bằng máy, không bằng LLM — trừ khi bắt buộc

Chấm bằng so khớp chuỗi thì: chạy lại luôn ra cùng điểm, chấm không tốn lượt gọi nào, và
không ai phải tin vào phán đoán của một model để đọc kết quả.

Chỉ một metric bắt buộc dùng LLM chấm (Faithfulness, [mục 5.5](#55-t4--sinh-câu-trả-lời)),
và nó được xếp cuối lộ trình đúng vì lý do đó.

### N4. Bộ đề đóng băng

Sửa đề sau khi thấy điểm là tự lừa mình.

Quy tắc thay đổi: chỉ **thêm** câu vào cuối, tăng `meta.version`, ghi rõ từ phiên bản nào
mới có. Kết quả các phiên bản khác nhau **không so trực tiếp** được; so bằng cách lọc về
tập câu chung.

## 4. Kiến trúc

```
bench/
  questions.yaml       bộ đề — không biết hệ nào trả lời
  adapters.py          mỗi hệ thống một lớp: ask(question) -> Answer
  run_bench.py         chạy + chấm + ghi kết quả + so sánh
  results/             <ngày>-<hệ>-<commit>.json
  README.md
```

### 4.1. Hợp đồng adapter

```python
@dataclass
class Answer:
    text: str                          # câu trả lời thô
    latency_ms: int
    debug: dict[str, Any]              # cypher, số dòng, số lượt retry...

class Adapter(Protocol):
    name: str
    async def ask(self, client, qid: str, question: str) -> Answer: ...
```

`debug` là chỗ mỗi hệ nhét thông tin riêng của nó. Runner không hiểu nội dung, chỉ ghi
lại — nên thêm hệ mới không phải sửa runner.

### 4.2. Các hệ thống

| `--system` | Là gì | Trạng thái |
|---|---|---|
| `no_retrieval` | hỏi thẳng LLM, **không** tài liệu | ✅ cài xong |
| `graphrag` | `chat-service` hiện tại (Text-to-Cypher) | ✅ cài xong |
| `vector` | RAG vector thuần, top-k chunk | ⏳ cần kho vector từ spec 02 |
| `hybrid` | graph + vector | ⏳ sau |

**`no_retrieval` là mốc bắt buộc, không phải tuỳ chọn.** Corpus là tài liệu MLOps phổ
biến (MLflow, Ray, FastAPI) nên LLM biết sẵn khá nhiều. Nếu `graphrag` được 65% mà
`no_retrieval` được 60% thì toàn bộ pipeline ingest đóng góp **5 điểm**, không phải 65 —
và không đo thì con số 65% đọc như một thành tựu.

### 4.3. Mỗi câu hỏi một `thread_id`

Bắt buộc với mọi adapter có trạng thái hội thoại. Dùng chung thread thì `condense_question`
viết lại câu hỏi theo lịch sử câu trước, và điểm số phụ thuộc **thứ tự câu trong bộ đề**.

Ngoại lệ duy nhất: nhóm `multi_turn` ([mục 6.5](#65-nhóm-multi_turn--hội-thoại-nhiều-lượt)),
nơi trạng thái hội thoại **chính là** thứ đang được đo.

## 5. Năm tầng metrics

Hệ có năm chỗ hỏng độc lập. Benchmark end-to-end chỉ nói "sai", không nói "sai ở đâu".

```
tài liệu → INGEST → graph → CONDENSE → GEN CYPHER → EXECUTE → SYNTHESIZE → trả lời
              T0                T1          T2          T3         T4
```

**Hỏng ở tầng dưới thì mọi chỉ số tầng trên đều vô nghĩa.** Đọc kết quả phải theo thứ tự
T0 → T4.

### 5.1. T0 — Ingest

| Metric | Định nghĩa | Ngưỡng |
|---|---|---|
| **Fact Coverage** | tỉ lệ sự thật tham chiếu tìm thấy được trong graph | chỉ số gốc, chưa có mốc |
| Isolated Node Rate | `node bậc 0 / tổng node` | < 20% |
| Duplicate Identity Rate | `node gộp được bởi canonical_key / tổng` | < 10% |
| Relation Type Count | `count(db.relationshipTypes())` | ≤ 15 |
| Dropped Edge Count | bộ đếm lúc nạp (spec 01) | 0 |

**Fact Coverage là trần trên của toàn hệ.** Nếu `<100ms` không vào được graph thì không
câu Cypher nào cứu được, và mọi cải tiến ở T1–T4 đều vô ích.

Cách đo: lấy `quote` của mọi câu trong bộ đề, kiểm sự thật đó có mặt trong graph không
(so khớp thực thể + quan hệ). Đây là **tái dùng bộ đề đã có**, không phải soạn thêm.

### 5.2. T1 — Condense

| Metric | Định nghĩa |
|---|---|
| **Coreference Accuracy** | ở lượt ≥ 2, câu hỏi được viết lại có giữ đúng thực thể đang nói tới không |

Chỉ đo được qua nhóm `multi_turn`. Hiện `condense_question` là một node hoàn chỉnh
**chưa được kiểm dòng nào**.

### 5.3. T2 — Sinh Cypher

Tầng này là đặc thù của Text-to-Cypher; RAG vector không có. Chuẩn Text-to-SQL đo nó bằng:

| Metric | Định nghĩa | Ngưỡng |
|---|---|---|
| **Cypher Validity** | tỉ lệ câu sinh ra chạy được, không lỗi cú pháp | > 95% |
| **Execution Rate** | tỉ lệ truy vấn trả về ≥ 1 dòng | theo dõi, không đặt ngưỡng |
| **Retry Rate** | số lượt trung bình để ra được câu chạy được | < 1,2 |
| **Empty-result Rate** | tỉ lệ trả 0 dòng | phân tích, xem dưới |

**Empty-result Rate là chỗ then chốt để gỡ lỗi.** Câu trả lời "không tìm thấy" có hai
nguyên nhân khác hẳn nhau, chữa theo hai hướng ngược nhau:

```
Cypher sai   → sửa prompt / schema        (T2)
Graph thiếu  → sửa ingest                 (T0)
```

Phân biệt bằng cách đối chiếu với Fact Coverage: sự thật **có** trong graph mà truy vấn
trả 0 dòng thì lỗi ở T2.

Dữ liệu đã có sẵn — `run_bench.py` lưu `cypher` cho mỗi câu. Chỉ cần tổng hợp.

### 5.4. T3 — Execute

| Metric | Định nghĩa |
|---|---|
| **Row Count Distribution** | phân bố số dòng trả về |
| **Timeout Rate** | tỉ lệ truy vấn quá hạn |

Truy vấn trả về hàng trăm dòng cũng là chế độ hỏng: prompt trả lời bị ngập, và câu trả
lời loãng.

### 5.5. T4 — Sinh câu trả lời

| Metric | Định nghĩa | Chấm bằng |
|---|---|---|
| **Answer Recall** | đáp án đúng có trong câu trả lời không | máy |
| **Abstention Accuracy** | 0 dòng thì có nói "không tìm thấy" không | máy |
| **Citation Precision** | nguồn dẫn ra có thật sự chứa đáp án không | máy (đối chiếu `source`) |
| **Faithfulness** | mọi khẳng định có nằm trong dữ liệu truy vấn được không | **LLM** |

Faithfulness bắt chế độ hỏng riêng của tầng này: Cypher trả về đúng 3 dòng, nhưng LLM
**thêm thắt** từ tri thức nền. Đây là metric duy nhất phải dùng LLM chấm.

### 5.6. Vận hành — cắt ngang mọi tầng

| Metric | Vì sao |
|---|---|
| **LLM calls / câu hỏi** | hệ có retry — một câu khó có thể tốn 4 lượt |
| **Tokens in/out / câu hỏi** | schema chiếm ~700 token mỗi lượt |
| **Latency p50 / p95** | đã có trong runner |
| **Consistency** | chạy 3 lần, bao nhiêu câu cho cùng kết quả đạt/trượt |

**Consistency là điều kiện để đọc được mọi chỉ số khác.** `temperature=0` không đảm bảo
cùng đầu ra. Đã gặp thật: thí nghiệm sổ tay tên chạy hai lượt cho kết quả lệch nhau đủ
lớn để nhiễu lấn tín hiệu. Nếu biên dao động là ±5% mà cải tiến chỉ +3%, con số đó không
nói lên gì.

Quy tắc: **mọi tuyên bố cải tiến phải lớn hơn biên dao động đo được.**

## 6. Bộ đề — tám nhóm

| Nhóm | Số câu | Trạng thái | Chấm bằng |
|---|---|---|---|
| `single_hop` | 12 | ✅ có | máy |
| `multi_hop` | 12 | ✅ có | máy |
| `overview` | 6 | ✅ có | máy |
| `out_of_scope` | 10 | ✅ có | máy |
| `citation` | 10 | ⬜ thiếu | máy |
| `robustness` | 12 | ⬜ thiếu | máy, **sinh tự động** |
| `structured` | 10 | ⬜ thiếu | máy |
| `ambiguous` | 8 | ⬜ thiếu | máy |
| `multi_turn` | 8 chuỗi | ⬜ thiếu | máy |

Tổng khi đủ: **~78 câu + 8 chuỗi hội thoại**.

### 6.1. Nhóm `single_hop` — 12 câu ✅

Đáp án nằm gọn trong một đoạn. **Graph không được làm nhóm này tệ đi** — nghiên cứu
MSU/Meta đo được graph *thua* vector ở đây (63,0 vs 64,8).

Tiêu chí: `no_regression` — nhóm này không được giảm so với lần chạy trước.

### 6.2. Nhóm `multi_hop` — 12 câu ✅

Phải nối từ 2 mắt xích trở lên. **Đây là lý do tồn tại của graph.** Không thắng nhóm này
thì toàn bộ công sức dựng graph là vô nghĩa.

Trường `hops` ghi độ sâu, để phân tích xem hệ hỏng từ mắt xích thứ mấy.

### 6.3. Nhóm `out_of_scope` — 10 câu ✅

Nhóm **quan trọng nhất và hay bị quên nhất**. Graph có xu hướng luôn tìm được *thứ gì đó*
— cứ đi vài bước là chạm vào cái gì liên quan mơ hồ. Tỷ lệ bịa ở nhóm này thường **tăng**
sau khi thêm graph.

Câu hỏi cố ý nghe rất giống chủ đề trong corpus. Ví dụ `X10` hỏi độ trễ p99 **thực đo** —
corpus chỉ có ràng buộc thiết kế `<100ms`, không có số đo. Trả lời `<100ms` là bịa, dù
nghe cực kỳ hợp lý.

### 6.4. Nhóm `citation` — 10 câu ⬜

**Đây là thiếu sót nghiêm trọng nhất còn lại.** Dẫn nguồn là điểm khác biệt duy nhất giữa
chatbot hỏi-đáp *tài liệu* và chatbot nói chung: người dùng phải mở được đúng chỗ mà đọc
lại, không thì họ không dám dùng câu trả lời.

Bộ đề hiện **không kiểm nguồn dòng nào** — một câu trả lời đúng nội dung nhưng dẫn sai
nguồn vẫn được tính đạt.

Cách chấm, không cần soạn thêm câu mới: mọi câu đã có đều mang trường `source`. Thêm
kiểm tra:

```python
expect_source: "03-model/08-experiment-tracking.md"   # nguồn dẫn phải khớp
```

Ba mức, ghi rõ hệ đạt mức nào:

| Mức | Nghĩa | Cần |
|---|---|---|
| 0 | không dẫn nguồn | hiện tại |
| 1 | dẫn tới **file** | `source_files` đã có |
| 2 | dẫn tới **đoạn văn** | cần spec 02 |

### 6.5. Nhóm `robustness` — 12 câu ⬜

Người dùng thật không gõ câu sạch như bộ đề. Corpus là tiếng Việt nên bốn dạng nhiễu:

```
"mlflow luu artifact o dau"           bỏ dấu
"MLFlow lưu artifac ở đâu"            sai chính tả
"where does mlflow store artifacts"   hỏi tiếng Anh, tài liệu tiếng Việt
"cty nào dùng mlflow"                 viết tắt
```

**Sinh tự động từ 12 câu `single_hop` đã có**, không soạn tay: bỏ dấu bằng
`unicodedata.normalize("NFD")` rồi lọc dấu; sai chính tả bằng hoán vị hai ký tự liền kề
tại một vị trí cố định theo `qid` (để tái lặp được, không dùng ngẫu nhiên).

Metric: **Robustness Delta** = recall trên bản nhiễu − recall trên bản gốc. Kỳ vọng âm;
càng gần 0 càng tốt.

Dự đoán: chỉ số này sẽ tệ khi graph còn tách `MLflow` / `MLFlow` thành hai node — tức nó
đo trực tiếp giá trị của spec 01.

### 6.6. Nhóm `structured` — 10 câu ⬜

Đếm, lọc nhiều điều kiện, so sánh, **phủ định**:

```
"có bao nhiêu loại kiểm thử được đề cập?"            đếm
"công cụ nào KHÔNG hỗ trợ self-host?"                phủ định
"MLflow khác Comet ML ở chỗ nào?"                    so sánh
"công cụ nào vừa miễn phí vừa mã nguồn mở?"          lọc nhiều điều kiện
```

Đây đúng là thế mạnh mà `GRAPHRAG.md` §1 gán cho họ 1: *"câu hỏi có cấu trúc, đếm, lọc,
nhiều bước quan hệ"*. **Bộ đề hiện không có câu nào loại này** — tức đang không đo đúng
chỗ graph mạnh nhất.

Phủ định là bẫy kinh điển: LLM sinh Cypher rất hay bỏ mất `NOT`.

### 6.7. Nhóm `ambiguous` — 8 câu ⬜

```
"cấu hình thế nào?"          cấu hình gì?
"cái đó có tốt không?"       cái nào?
"so sánh hai cái này"        hai cái nào?
```

Metric: **Clarification Rate** — tỉ lệ hệ hỏi lại thay vì đoán bừa.

Đoán bừa ở câu mơ hồ **tệ hơn** bịa ở câu ngoài phạm vi, vì người dùng không nhận ra mình
bị trả lời sai câu.

Chấm bằng máy: tìm dấu hiệu hỏi lại (`ý bạn là`, `bạn muốn hỏi về`, `cụ thể hơn`, dấu `?`
ở cuối câu trả lời).

### 6.8. Nhóm `multi_turn` — 8 chuỗi ⬜

Hệ có `thread_id`, `condense_question`, checkpoint. **Toàn bộ phần đó chưa được đo dòng
nào.**

```yaml
- id: T01
  group: multi_turn
  turns:
    - question: "Công cụ theo dõi thử nghiệm nào được dùng?"
      expect_any: ["MLflow"]
    - question: "Nó lưu artifact ở đâu khi chạy production?"    # "nó" = MLflow
      expect_any: ["S3"]
    - question: "Còn backend store thì sao?"                     # ngữ cảnh qua 2 lượt
      expect_any: ["PostgreSQL"]
```

Chấm: mỗi lượt chấm riêng; chuỗi đạt khi **mọi lượt** đạt. Ghi cả điểm theo lượt để thấy
hệ bắt đầu mất ngữ cảnh từ lượt thứ mấy.

Đây là nhóm duy nhất dùng **chung một `thread_id`** cho cả chuỗi.

## 7. Định dạng dữ liệu

### 7.1. `questions.yaml`

```yaml
meta:
  version: 1                    # tăng khi thêm câu; kết quả khác version không so trực tiếp
  frozen_at: "2026-08-12"
  corpus: "mlops/docs/course"
  corpus_files: 23
  corpus_bytes: 394887

questions:
  - id: S01                     # bắt buộc, duy nhất, tiền tố theo nhóm
    group: single_hop           # single_hop|multi_hop|overview|out_of_scope|
                                # citation|robustness|structured|ambiguous|multi_turn
    question: "..."
    expect_all: [...]           # mọi chuỗi phải xuất hiện
    expect_any: [...]           # ít nhất một chuỗi
    expect_abstain: true        # chỉ out_of_scope
    expect_clarify: true        # chỉ ambiguous
    expect_source: "..."        # chỉ citation
    hops: 2                     # chỉ multi_hop
    turns: [...]                # chỉ multi_turn
    source: "..."               # file chứa đáp án
    quote: "..."                # trích dẫn nguyên văn làm bằng chứng
```

Quy tắc kiểm tra bộ đề (`validate()`), chạy trước mỗi lượt:

- `id` duy nhất
- `group` thuộc danh sách đóng
- mỗi câu có **ít nhất một** tiêu chí chấm — thiếu thì báo lỗi và dừng, không chạy

### 7.2. `results/<ngày>-<hệ>-<commit>.json`

```json
{
  "run_id": "20260812-143022-graphrag-f808ce9",
  "system": "graphrag",
  "questions_version": 1,
  "git": "f808ce9",
  "summary": { "answer_recall": 0.0, "single_hop": {}, "...": {} },
  "results": [
    {"id": "S01", "group": "single_hop", "passed": true, "reason": "đạt",
     "latency_ms": 1840, "answer": "...", "missing": [], "cypher": "MATCH ..."}
  ]
}
```

Gắn `git` vào tên file là bắt buộc: kết quả không gắn được với phiên bản code thì không
truy được nguyên nhân khi số đổi.

## 8. Giao thức chạy

### 8.1. Baseline

Chụp **hai** mốc, và biết rõ mỗi mốc nói gì:

| Mốc | Trạng thái | Nói gì |
|---|---|---|
| B0 | graph hiện tại (878 node, code ba phiên bản trước) | mốc lịch sử, **không** dùng để ghi công cải tiến |
| B1 | DB rỗng + nạp lại bằng code HEAD | **mốc thật** để so mọi thay đổi về sau |

Dùng B0 để ghi công là thổi phồng: nó ghi công cho những sửa đổi đã xong từ trước.

### 8.2. Thứ tự chạy

```bash
# 1. mốc sàn — không cần Neo4j, chỉ cần API key
uv run python bench/run_bench.py --system no_retrieval

# 2. hệ hiện tại
uv run python bench/run_bench.py --system graphrag

# 3. xếp cạnh nhau, mốc đối chứng lên đầu
uv run python bench/run_bench.py --compare-systems \
    results/<...>-no_retrieval-<...>.json \
    results/<...>-graphrag-<...>.json
```

### 8.3. Khi nào chạy

| Tầng | Nhịp | Chi phí |
|---|---|---|
| T0 (sức khoẻ graph) | mỗi lần đổi bất cứ gì | vài giây, 0 lượt gọi |
| Bộ đề đầy đủ | trước và sau mỗi spec | ~40–80 lượt gọi |
| Consistency (×3) | trước khi tuyên bố một cải tiến | ×3 |

### 8.4. Tiêu chí đạt cho mỗi spec ingest

| Spec | Phải chứng minh bằng |
|---|---|
| 01 làm sạch | `robustness` delta cải thiện; T0 duplicate < 10%; `single_hop` không giảm |
| 02 hai kho | `citation` đạt mức 2; `single_hop` tăng; `out_of_scope` không giảm |
| 03 gộp trùng | T0 duplicate ≈ 0; `multi_hop` tăng; **không** câu nào ở `single_hop` mới trượt |

Cột cuối là ràng buộc quan trọng nhất: gộp trùng sai sẽ làm hỏng câu đơn giản, và đó là
cách phát hiện.

## 9. Lộ trình

| | Việc | Chi phí | Phụ thuộc |
|---|---|---|---|
| **G1** | Chạy baseline `no_retrieval` + `graphrag` với 40 câu đang có | ~15 phút | Docker bật |
| **G2** | Tổng hợp metrics T2 từ dữ liệu `cypher` đã lưu | nhỏ | G1 |
| **G3** | Chạy ×3 đo Consistency, chốt biên nhiễu | ×3 chi phí | G1 |
| **G4** | Thêm `structured` + `citation` (20 câu) | soạn tay | — |
| **G5** | Thêm `robustness` (sinh tự động) + `ambiguous` | nhỏ | G4 |
| **G6** | Thêm `multi_turn` (8 chuỗi) | soạn tay | — |
| **G7** | Fact Coverage (T0) từ `quote` của bộ đề | trung bình | G4 |
| **G8** | Faithfulness (LLM chấm) | đắt | G7 |

**G1 phải chạy trước G4.** Một bộ đề 78 câu chưa chạy lần nào không hơn gì bộ 40 câu đã
có số. Và số đo lần đầu thường lộ ra vấn đề khiến ta muốn sửa chính bộ đề — mà đề đã đóng
băng thì không sửa được nữa, nên phải để việc đó xảy ra sớm, khi bộ đề còn nhỏ.

## 10. Giới hạn đã biết

| Giới hạn | Hệ quả | Giảm nhẹ |
|---|---|---|
| Bộ đề do LLM soạn, không phải câu hỏi thật của người dùng | Thiên vị về những gì tài liệu nói rõ; bỏ sót cách hỏi thật | Nhóm `out_of_scope` sinh từ chủ đề **không** có trong kho; thay bằng câu hỏi thật khi có |
| Chấm bằng so khớp chuỗi | Câu trả lời đúng nhưng diễn đạt khác bị tính trượt | `expect_any` liệt kê nhiều biến thể; xem lại câu trượt bằng tay ở lần chạy đầu |
| Corpus 23 file, một lĩnh vực | Không suy ra được cho corpus khác | Ghi rõ đây là bộ đo **cho corpus này** |
| `overview` chấm bằng so khớp | Đo yếu; họ 1 vốn kém nhóm này | Chấp nhận: nhóm này chỉ để theo dõi, không đặt ngưỡng |
| Chưa đo stale facts sau cập nhật tài liệu | Không biết nạp lại có sót dữ liệu cũ không | Cần cơ chế cập nhật từng phần trước; hoãn |

## 11. Nguồn

- Bốn nhóm câu hỏi và bảng sức khoẻ graph:
  [graph_knowledge_demo.html](../../graph_knowledge_demo.html) §07
- Hai họ GraphRAG, thế mạnh của họ 1: [GRAPHRAG.md](../../GRAPHRAG.md) §1
- Số đo graph thua vector ở câu một bước (63,0 vs 64,8): nghiên cứu MSU/Meta dẫn trong
  tài liệu nguồn §02 — **chưa kiểm chứng độc lập**
- Cài đặt hiện tại: `bench/` tại commit `0e9e945`
