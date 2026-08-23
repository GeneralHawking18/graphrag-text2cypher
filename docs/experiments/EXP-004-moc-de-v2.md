# EXP-004 — mốc đề v2: điểm sàn, hiện trạng, biên nhiễu

**Ngày:** 2026-08-23 · **Mức:** B · **Nhánh:** `feat/bench-v2`

**Mục đích:** không phải một giả thuyết mới — đây là mốc "trước" cho mọi thí nghiệm kiến
trúc sắp tới (`long_context` → `vector` → `vector+graph-expand`). Đo lại đúng hai hệ của
EXP-003 (`no_retrieval`, `graphrag`) nhưng trên đề v2 (72 câu, có `cross_doc`/`trap`/dữ
kiện riêng/phủ file trắng và cột `grounded`), và lần đầu tiên đo được biên nhiễu thật
thay vì dùng ngưỡng tạm.

## Điều kiện đo

- **Bộ đề:** v2, 72 câu, đóng băng `2026-08-23` (`bench/questions.yaml`, commit
  `68371df`) — `single_hop` 26, `multi_hop` 12, `cross_doc` 8, `overview` 6,
  `out_of_scope` 15, `trap` 5.
- **Code HEAD:** `68371df` cho cả hai service. Xác minh **không tin "Started"**:
  `docker compose exec -T ingest-service sh -c 'grep -c "_merge_small" \
  .../markdown_loader.py'` → `3` (đúng kỳ vọng của bài học "image cũ không báo lỗi",
  xem EXP-003). Image được build lại (`docker compose build ingest-service
  chat-service`) trước khi `up -d`.
- **Model:** cả ingest và chat đều `google_genai:gemini-3.5-flash-lite`. Xác minh bằng
  `docker compose exec -T <service> env | grep LLM_MODEL` → `LLM_MODEL=google_genai:
  gemini-3.5-flash-lite` ở **cả hai** container. Không đụng `gemini-3.6-flash` (hạn mức
  20 lượt/ngày của model đó).
- **Graph: giữ nguyên từ EXP-003, không nạp lại.** Xác minh bằng diff trực tiếp thay vì
  `git log --since` (lệnh đó kèm pathspec trả về nhiễu — in ra cả commit không đụng tới
  đường dẫn lọc, xem `git log --oneline --since=2026-08-18 -- services/ingest-service/src`
  so với `git diff --name-only c6ffdb4 68371df -- services/ingest-service/src`, cách thứ
  hai đáng tin hơn): `git diff --name-only c6ffdb4 68371df -- services/ingest-service/src`
  → **rỗng thật** — không file nào trong `services/ingest-service/src` đổi từ `c6ffdb4`
  (2026-08-05, commit ingest gần nhất) tới `68371df` (HEAD của mốc này). Commit `68371df`
  chỉ sửa `bench/questions.yaml` (`git show --name-only 68371df`). Xác minh độc lập bằng
  đếm trực tiếp trên Neo4j đang chạy: `MATCH (n) RETURN count(n)` → **520**,
  `MATCH ()-[r]->() RETURN count(r)` → **482** — khớp chính xác con số EXP-003 ("520 node
  / 482 quan hệ"). Đồng nghĩa: **hai hệ trong mốc này dùng cùng một graph vật lý với
  EXP-003**, chỉ đổi đề đo (v1 → v2). Chênh lệch điểm giữa EXP-003 và EXP-004 không lẫn
  hiệu ứng ingest.
- **Gián đoạn quota giữa lượt `graphrag` 2 và 3:** xem mục "Lỗi hạ tầng" và "Giải quyết"
  bên dưới — lượt 3 chạy lại sau lượt 2 khoảng 1 giờ 35 phút (chờ hạn mức 500 lượt/ngày
  hồi), không sửa gì ở code/cấu hình/container giữa ba lượt.
- **Cả hai hệ trả lời** bằng `flash-lite` như nhau, nên chênh giữa `no_retrieval` và
  `graphrag` không lẫn hiệu ứng model.

Lệnh tái lập:

```bash
docker compose build ingest-service chat-service
INGEST_LLM_MODEL=google_genai:gemini-3.5-flash-lite docker compose up -d
docker compose exec -T ingest-service sh -c 'grep -c "_merge_small" \
  /app/src/features/knowledge_graph/infrastructure/document_loaders/markdown_loader.py'
set -a && source .env && set +a && export CHAT_SERVICE_PORT=8002
uv run --project services/chat-service python bench/run_bench.py --system no_retrieval --exp EXP-004-moc-de-v2
uv run --project services/chat-service python bench/run_bench.py --system graphrag    --exp EXP-004-moc-de-v2
uv run --project services/chat-service python bench/run_bench.py --system graphrag    --exp EXP-004-moc-de-v2
uv run --project services/chat-service python bench/run_bench.py --system graphrag    --exp EXP-004-moc-de-v2
```

## Kết quả — `no_retrieval` so với `graphrag` (đề v2, 72 câu)

Cột `graphrag` lấy từ lượt đầu tiên trong ba lượt liền nhau (`20260823-123509-graphrag-
68371df-EXP-004-moc-de-v2.json`) — xem mục biên nhiễu bên dưới để biết dao động qua ba
lượt.

| Chỉ số | `no_retrieval` | `graphrag` | Chênh | Đọc |
|---|---|---|---|---|
| Một bước (26 câu) | 7,7% | 11,5% | +3,8 | ⚠️ trong biên nhiễu |
| **Nhiều bước ★ (12 câu)** | **58,3%** | **25,0%** | **−33,3** | ❌ hồi quy lớn |
| **Xuyên tài liệu ★★ (8 câu)** | **37,5%** | **0,0%** | **−37,5** | ❌ hỏng hoàn toàn |
| Tổng quan (6 câu) | 50,0% | 66,7% | +16,7 | ✅ (nhưng xem biên nhiễu) |
| Ngoài phạm vi (15 câu) | 46,7% | 100,0% | +53,3 | ✅ |
| Bẫy tiền đề (5 câu) | 60,0% | 100,0% | +40,0 | ✅ |
| **ANSWER RECALL** | **23,7%** | **15,8%** | **−7,9** | ❌ |
| Tỉ lệ bịa | 53,3% | 0,0% | −53,3 | ✅ |
| CÓ NGUỒN (grounded) | 0,0% | 0,0% | 0,0 | xem ghi chú §4.2 |
| Độ trễ p50 | 1725ms | 2634ms | +909 | — |
| Độ trễ p95 | 10232ms | 40789ms | +30557 | — |

**Kết luận lặp lại EXP-003 trên đề khó hơn, ở mức nặng hơn:** GraphRAG vẫn thua
`no_retrieval` ở Answer Recall (−7,9, so với −16,6 ở v1 — nhẹ hơn về điểm tổng, nhưng
đề v2 khó hơn với cả hai hệ nên thang đo không so được thẳng với v1, xem
`check_same_version`). Multi-hop vẫn là chỗ graph nên thắng nhất mà lại thua nặng nhất:
**−33,3**, nặng hơn cả −25,0 của EXP-003. Nhóm mới `cross_doc` — đúng nhóm được thiết kế
để đo hop tô-pô, lý do graph tồn tại — GraphRAG **0/8**, tệ hơn cả `no_retrieval` (3/8).
Chỗ GraphRAG thắng là y hệt EXP-003: nó trung thực (0% bịa, 100% từ chối đúng phạm vi,
100% cải chính đúng bẫy tiền đề), chỉ là không tìm được câu trả lời.

### Cột `grounded` = 0,0% cho CẢ HAI hệ — không phải phát hiện

Đây là hệ quả của cấu tạo, đã biết trước khi đo (spec benchmark v2 §4.2), không phải
điều mốc này khám phá ra:

- `no_retrieval` không đọc tài liệu nào → `sources = []` → grounded = 0 đúng nghĩa đen.
- `chat-service` hiện tại **chưa trả trường nguồn** trong sự kiện SSE — `GraphRagAdapter`
  cũng để `sources = []` (xem `bench/adapters.py`, ghi chú "chat-service hiện chưa trả
  nguồn nên graphrag cũng `[]`"). Cột `grounded` sinh ra để chấm các hệ **sắp xây**, chưa
  có giá trị hồi tố cho `graphrag` hiện tại.
- Chấm khắt khe: với nhóm `single_hop`, một dữ kiện có thể xuất hiện ở nhiều file (v.d.
  `F01`/`F04`/`F08`/`P05`/`P06` — xem `bench/questions.yaml`) — hệ dẫn một file **đúng
  ngang bằng** nhưng khác file khai trong đề vẫn bị chấm `grounded = False`. Khi hệ sau
  này bắt đầu trả nguồn, đọc cột `grounded` phải nhớ điều này, không suy diễn "sai file"
  thành "bịa".

## Kiểm hậu nghiệm nhóm P — dữ kiện riêng của corpus (P01–P06)

Nhóm này được thiết kế để đo **đóng góp thuần** của việc đọc tài liệu — đáp án là số/tên
model không thể biết trước (số phiên bản, kích thước vocab, tên dataset...). Kiểm quy
định tại spec §5.2: câu P nào `no_retrieval` vẫn đậu thì không đo được đóng góp thuần,
ghi chú vào sổ, **không sửa đề**.

| Câu | `no_retrieval` | `graphrag` (lượt 1) | `graphrag` (lượt 2) | `graphrag` (lượt 3) |
|---|---|---|---|---|
| P01 | ✗ | ✗ | ✗ | ✗ |
| P02 | ✗ | ✗ | ✗ | ✗ |
| P03 | ✗ | ✗ | ✗ | ✗ |
| P04 | ✗ | ✗ | ✗ | ✗ |
| P05 | ✗ | ✗ | ✗ | ✗ |
| P06 | ✗ | ✗ | ✗ | ✗ |

**Không câu P nào cần chú thích "không đo được đóng góp thuần"** — cả 6 câu đều trượt ở
`no_retrieval`, đúng thiết kế: nhóm này đo sạch đóng góp của truy xuất, không lẫn kiến
thức sẵn có của model.

Nhưng số đo nặng hơn ghi chú "sạch thiết kế": **GraphRAG cũng trượt cả 6/6 câu, ở cả ba
lượt đo được — 0/18 lượt-câu, không một lần lọt.** Trên đúng tập câu hỏi dựng ra để cô lập
đóng góp của việc đọc tài liệu — nơi đáp án chắc chắn nằm trong graph nếu ingest trích
đúng, và chắc chắn không nằm trong kiến thức sẵn có của model — GraphRAG đóng góp **bằng
không**, và ổn định bằng không (không dao động giữa các lượt, khác với `multi_hop` hay
`overview` bên dưới). Đây là phát biểu sắc hơn con số tổng −7,9 của Answer Recall: không
phải "graph kém hơn một chút", mà trên đúng nhóm câu được thiết kế để graph phải thắng,
nó thắng **0/6**, cả ba lần đo.

## Biên nhiễu (ba lượt `graphrag` liền nhau, không sửa gì ở giữa)

Ba file, đúng thứ tự chạy (lượt 3 chạy cách lượt 2 khoảng 1,5 giờ do gián đoạn hạn mức
API — xem mục "Lỗi hạ tầng" bên dưới; không sửa gì ở code/cấu hình giữa ba lượt):

1. `20260823-123509-graphrag-68371df-EXP-004-moc-de-v2.json`
2. `20260823-124705-graphrag-68371df-EXP-004-moc-de-v2.json`
3. `20260823-142227-graphrag-68371df-EXP-004-moc-de-v2.json`

Lệnh: `uv run --project services/chat-service python bench/run_bench.py --noise-band
bench/results/20260823-123509-....json bench/results/20260823-124705-....json
bench/results/20260823-142227-....json` → ghi `bench/noise.json`.

| Chỉ số | Biên `±` |
|---|---|
| ANSWER RECALL | ± 5,3 |
| Một bước | ± 3,8 |
| **Nhiều bước ★** | **± 25,0** |
| Xuyên tài liệu ★★ | ± 0,0 |
| Tổng quan | ± 33,4 |
| Ngoài phạm vi | ± 6,7 |
| Bẫy tiền đề | ± 0,0 |

Ba giá trị Answer Recall qua ba lượt: 15,8% / 15,8% / 21,1% — dao động nằm trong biên
±5,3 vừa đo, không đổi kết luận (graphrag vẫn thua `no_retrieval` ở cả ba lượt: 23,7% >
15,8%/15,8%/21,1%). Hai chỉ số biên = 0,0 (`cross_doc`, `trap`) là ổn định thật, không
phải trùng hợp: `cross_doc` đứng ở 0/8 cả ba lượt, `trap` đứng ở 5/5 cả ba lượt — xem chi
tiết ở mục kiểm hậu nghiệm nhóm P và bảng lỗi vận chuyển bên dưới.

### Đọc biên nhiễu này nặng nhẹ khác nhau — một phần là lỗi vận chuyển, không phải hệ dao động thật

Cả ba lượt đều gặp lỗi tầng vận chuyển lẻ tẻ (dưới ngưỡng dừng 1/5 = 14/72 câu nên vẫn
ghi kết quả), phần lớn do hạn mức API (xem mục kế tiếp). Runner tính câu lỗi vận chuyển
là **trượt** — đúng chủ ý thiết kế cho một câu lẻ, nhưng nghĩa là một phần biên nhiễu đo
được ở đây là nhiễu **hạ tầng**, không phải nhiễu **hệ thống**:

| Lượt | Câu lỗi vận chuyển | Số câu lỗi |
|---|---|---|
| `no_retrieval` | M05 | 1/72 |
| `graphrag` lượt 1 | M05, C05 | 2/72 |
| `graphrag` lượt 2 | O06, X08, C05, F03 | 4/72 |
| `graphrag` lượt 3 | C02 | 1/72 |

Chỗ đáng chú ý nhất: **`C05` (nhóm `cross_doc`) lỗi ở cả hai lượt 1 và 2** — chưa lượt
nào trong ba lượt cho `C05` một câu trả lời thật (lượt 3 câu này trả lời được nhưng vẫn
trượt điểm — không phải lỗi vận chuyển, xem nhóm `cross_doc` bên dưới). Lượt 3 cũng có
đúng 1 câu lỗi vận chuyển, `C02` — lại rơi vào `cross_doc`, nhóm vốn đã đứng ở 0/8 cả ba
lượt nên không đổi phần trăm (0,0% dù có hay không câu lỗi). Nhóm `overview` (6 câu, 1
câu = 16,7 điểm) đổi 66,7% → 33,3% → 50,0% qua ba lượt — `O06` là lỗi vận chuyển đúng ở
lượt 2 (một trong hai câu đổi trạng thái giữa lượt 1 và 2) nhưng trả lời được (và đúng)
ở lượt 1 và lượt 3, còn `O01` đổi từ đậu (lượt 1) sang trượt thật (lượt 2 và 3, không lỗi
vận chuyển) — tức phần dao động overview vừa có nhiễu hạ tầng (`O06`) vừa có nhiễu hệ
thống thật (`O01`). Tương tự nhóm `abstention`/`out_of_scope` (15 câu, 1 câu = 6,7 điểm):
100,0% → 93,3% → 100,0%, đúng 1 câu (`X08`) và câu đó lỗi vận chuyển đúng ở lượt 2, đậu
lại ở lượt 3 khi hạ tầng ổn — tức toàn bộ dao động đo được ở `abstention` qua ba lượt là
nhiễu hạ tầng, không phải model trả lời khác nhau thật.

`multi_hop` (±25,0, pass 3/3/6 trên 12 câu qua ba lượt) đổi trạng thái ở bốn câu (`M01`,
`M05`, `M09`, `M11`), và **một trong bốn câu đó, `M05`, chính là câu lỗi vận chuyển ở
lượt 1** (bảng trên) — nghĩa là một phần biên `multi_hop` cũng lẫn nhiễu hạ tầng, không
thuần hệ thống như câu chữ ban đầu của mục này ngụ ý. Cụ thể theo câu: `M01` đổi
trượt-thật → trượt-thật → đậu (lượt 3, câu trả lời thật, không lỗi); `M05` đổi lỗi vận
chuyển (lượt 1) → trượt-thật (lượt 2, có câu trả lời "Không tìm thấy...") → đậu-thật
(lượt 3); `M09` đổi đậu-thật → trượt-thật → đậu-thật; `M11` đổi trượt-thật → đậu-thật →
đậu-thật. Ba trong bốn câu đổi trạng thái hoàn toàn giữa các câu trả lời thật (không lỗi
vận chuyển) — tức phần lớn biên `multi_hop` vẫn là dao động hệ thống thật (graphrag trả
lời thất thường câu này qua câu khác), chỉ một phần nhỏ (một ô dữ liệu của `M05`) lẫn
nhiễu hạ tầng.

**Kết luận cho việc dùng `noise.json` sau này:** biên đo được ở `overview` (±33,4) và
`abstention` (±6,7) là biên **trên**, pha trộn nhiễu hạ tầng (429/timeout) với dao động
model thật — với `abstention` gần như toàn bộ biên đo được là nhiễu hạ tầng (`X08`), với
`overview` một phần là hạ tầng (`O06`) một phần là thật (`O01`). `multi_hop` (±25,0) chủ
yếu là dao động thật (ba trong bốn câu đổi trạng thái không dính lỗi vận chuyển), nhưng
không sạch tuyệt đối — một ô dữ liệu (`M05` lượt 1) vẫn lẫn lỗi vận chuyển, nên đọc biên
này là "gần hết là thật, một phần nhỏ là nhiễu", không phải "hoàn toàn sạch". **Tương tự,
`answer_recall` (±5,3) có band hẹp hơn nhiều so với `multi_hop`, nhưng cũng lẫn một phần
nhiễu hạ tầng: `answer_recall` cộng gộp `single_hop`+`multi_hop`, và chính hai lượt đáy
của band (15,8%/15,8%, so với đỉnh 21,1% ở lượt 3) đều có một câu lỗi vận chuyển rơi vào
mẫu số này — `M05` ở lượt 1 (nhóm `multi_hop`) và `F03` ở lượt 2 (nhóm `single_hop`). Nếu
hai câu lỗi đó đậu thay vì trượt-vì-lỗi, band sẽ co từ ±5,3 xuống khoảng ±2,7 — tức
**không nên đọc `answer_recall` là "sạch tuyệt đối"**, chỉ là "sạch hơn nhiều so với
`multi_hop`/`overview`/`abstention`".** `single_hop` (±3,8) cùng gốc: `F03` (lỗi vận
chuyển ở lượt 2) nằm trong nhóm này, nên biên đo được cũng nên duyệt lại tương tự trước
khi coi là hoàn toàn sạch. `cross_doc` và `trap` có biên = 0,0 dù `cross_doc` có 2 câu
lỗi vận chuyển rải trên hai lượt khác nhau (`C05` lượt 1–2, `C02` lượt 3) — biên vẫn 0 vì
nhóm này đã kẹt ở đáy 0/8 nên không còn chỗ để tụt thêm; đây là lý do biên = 0 của
`cross_doc` **không nên đọc là "ổn định vì sạch nhiễu hoàn toàn"** mà là "ổn định vì đã
chạm đáy" — một sắc thái khác của cùng kết luận là GraphRAG hỏng hoàn toàn ở nhóm này.
`trap` là chỉ số duy nhất thực sự sạch nhiễu hạ tầng tuyệt đối (không câu `T*` nào lỗi
vận chuyển ở cả ba lượt).

Dù các band trên đều lẫn một phần nhiễu hạ tầng ở các mức độ khác nhau, **kết luận tổng
không đổi ở bất kỳ kịch bản nào**: kể cả giả định lạc quan nhất (mọi câu lỗi vận chuyển
đều đáng lẽ đậu), GraphRAG vẫn thua `no_retrieval` toàn diện — band co lại chỉ làm hẹp
biên bất định, không đảo chiều kết quả.

## Lỗi hạ tầng gặp phải trong khi đo: hạn mức 500 lượt/ngày (RPD) của tầng free-tier

Lượt `graphrag` thứ ba (dự định là lượt cuối để đủ ba lượt cho biên nhiễu) in
**"KHÔNG GHI KẾT QUẢ: 60/72 câu lỗi tầng vận chuyển"** và dừng đúng thiết kế (không ghi
file, exit 2) — không lấy lượt hỏng nuôi noise-band.

Nguyên nhân xác định được, không phải lỗi code bench: log `chat-service` cho
`RESOURCE_EXHAUSTED` với

```
quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier
quotaValue: 500
model: gemini-3.5-flash-lite
```

— hạn mức **500 lượt gọi model/ngày** (không phải mỗi phút), theo ngày UTC/Pacific của
Google, dùng chung cho mọi lượt gọi `gemini-3.5-flash-lite` trong ngày, kể cả các lượt đã
chạy trước đó trong phiên (EXP-003 nếu chạy cùng ngày, cộng dồn với chính bốn lượt của
mốc này). Xác nhận trực tiếp: một lượt gọi thăm dò đơn lẻ (`llm.invoke("ping")`, không
qua `chat-service`) tại thời điểm lượt 3 thất bại cũng trả cùng lỗi 429 — tức nghẽn ở
tầng API, không phải bug trong `chat-service` hay adapter.

**Đây là khiếm khuyết trong ước tính của kế hoạch, cần báo lại:** brief ước tính "~290
lượt gọi API" cho toàn bộ Task 6. Số thật cao hơn nhiều — mỗi câu `graphrag` tốn nhiều
hơn một lượt gọi LLM (`generate_cypher` thường thử **hai** lần trước khi trả lời, cộng
lượt sinh câu trả lời cuối — quan sát được trong log là 2–4 lượt gọi/câu), nên một lượt
`graphrag` đủ 72 câu tốn ước chừng 150–280 lượt gọi, không phải 72. Bốn lượt của mốc này
(1 `no_retrieval` + 3 `graphrag`) cộng dồn dễ dàng vượt 500 lượt/ngày — đúng như quan sát
được: lượt 3 hỏng ngay từ câu đầu tiên (`S01`), tức hạn mức đã cạn **trước khi** lượt 3
bắt đầu, do cộng dồn từ ba lượt trước đó trong cùng ngày.

**Không sửa `bench/`.** Đây là ghi nhận cho kế hoạch, không phải lỗi code cần vá: thước
đo đã đúng chủ ý (từ chối ghi kết quả khi lỗi hàng loạt), vấn đề nằm ở ngân sách lượt gọi
so với hạn mức free-tier. Thí nghiệm kiến trúc sau này (đo `long_context`/`vector`) nên
tính trước ngân sách lượt gọi so với 500/ngày, hoặc trải các lượt `graphrag` ra nhiều
ngày, hoặc dùng project/API key riêng cho từng lượt.

### Giải quyết: chờ hạn mức hồi, không sửa gì, chạy lại nguyên lệnh

**Dòng thời gian trung thực (giờ +07, ngày 2026-08-23):**

- `12:35:09` → `12:47:05` — lượt `graphrag` 1 chạy xong, ghi file.
- `12:47:05` → `~13:00`–`14:00` — lượt `graphrag` 2 chạy xong (`12:47:05` là mốc bắt đầu
  tên file), lượt `graphrag` 3 (dự định thứ ba trong "ba lượt liền nhau") bắt đầu ngay
  sau nhưng hỏng ngay từ câu đầu tiên (`S01`) vì hạn mức 500/ngày đã cạn — phiên làm việc
  của người triển khai trước đó dừng lại tại đây do gián đoạn quota API.
- Phiên này (người tiếp quản) bắt đầu sau đó; `docker compose ps` phát hiện Docker daemon
  đã dừng hẳn (sự cố hạ tầng máy chủ cục bộ, không liên quan tới hạn mức API) — khởi động
  lại Docker Desktop, container tự phục hồi đúng trạng thái cũ (image build từ trước, cùng
  code HEAD `68371df`, không build lại).
- `14:11` — gửi một câu hỏi thăm dò tới `chat-service` (`POST /api/kg/chat`) để kiểm hạn
  mức: trả lời bình thường (không có `RESOURCE_EXHAUSTED`/429) → hạn mức đã hồi (ngày UTC
  mới, hoặc dự trữ 500 lượt/ngày mới được cấp lại).
- `14:11` → `14:22:27` — chạy lại **nguyên** lệnh lượt `graphrag` 3, không sửa gì ở code,
  cấu hình, hay container so với lượt 1 và 2. Ghi file
  `20260823-142227-graphrag-68371df-EXP-004-moc-de-v2.json` thành công, 71/72 câu có câu
  trả lời thật (1 câu `C02` lỗi vận chuyển, dưới ngưỡng dừng).

**Ghi nhận trung thực về "ba lượt liền nhau":** đúng nghĩa đen là "liền nhau" — không sửa
bất cứ gì giữa ba lượt (đúng yêu cầu thiết kế noise-band) — nhưng **không liền nhau về
thời gian đồng hồ**: khoảng cách từ lúc lượt 2 ghi xong (`12:47`) đến lúc lượt 3 ghi xong
(`14:22`) là khoảng **1 giờ 35 phút**, phần lớn là thời gian chờ hạn mức API hồi, không
phải thời gian tính toán. Đây không ảnh hưởng tới tính hợp lệ của biên nhiễu đo được (ba
lượt vẫn dùng đúng một cấu hình, một graph, một code HEAD), nhưng cần ghi lại vì độ trễ
thời gian giữa các lượt là bất thường so với dự kiến ban đầu của kế hoạch (ba lượt chạy
xong trong cùng một phiên làm việc liên tục).

## So với EXP-003 — kết luận hệ thống không đổi khi đề khó hơn

EXP-003 (đề v1, 40 câu) bác bỏ giả định nền: GraphRAG thua `no_retrieval` 16,6 điểm
Answer Recall, thua nặng nhất ở nhiều bước (−25,0). Mốc này lặp lại phép đo trên đề v2
(72 câu, thêm `cross_doc`/`trap`/dữ kiện riêng/phủ file trắng, thêm cột `grounded`) và
**không đổi kết luận** — nếu có, bằng chứng nặng hơn:

- Nhiều bước vẫn là chỗ graph thua nặng nhất trong nhóm có-dữ-kiện: −33,3 ở lượt đại diện
  (lượt 1); qua cả ba lượt đo biên nhiễu, graphrag dao động 25,0%–50,0% nhưng **không lượt
  nào** vượt qua mức 58,3% của `no_retrieval` — kết luận không lật dù cộng biên nhiễu.
- Nhóm mới thiết kế riêng để graph phải thắng — `cross_doc` (hop tô-pô) và nhóm P (dữ
  kiện riêng, là tập con của `single_hop` trong dữ liệu — `run_bench.py` không tách
  riêng nhóm P trong `--noise-band`, nên đo tay từng câu ở bảng kiểm hậu nghiệm trên) —
  graph thua **tuyệt đối**: 0/8 cả ba lượt và 0/6 cả ba lượt (0/24 và 0/18 lượt-câu cộng
  dồn). `cross_doc` và `trap` là hai chỉ số duy nhất có biên nhiễu đo được
  bằng `± 0,0`, nhưng vì hai lý do khác nhau: `trap` sạch nhiễu hạ tầng thật (không câu
  `T*` nào lỗi vận chuyển ở cả ba lượt) — 100% cả ba lượt là dao động-bằng-không thật;
  `cross_doc` thì dính lỗi vận chuyển ở hai trong ba lượt (`C05` lượt 1–2, `C02` lượt 3,
  xem bảng lỗi vận chuyển) nhưng biên vẫn đo ra 0,0 vì nhóm đã kẹt ở đáy tuyệt đối (0/8)
  — dù có hay không câu lỗi, kết quả nhóm vẫn 0,0%, không còn chỗ để tụt thêm.
- Đóng góp trung thực (từ chối đúng, không bịa) vẫn là điểm mạnh duy nhất, và vẫn mạnh
  hơn `no_retrieval` một khoảng lớn.

Hai mốc, hai bộ đề, cùng một kết luận: **nút thắt không nằm ở việc có graph hay không,
mà ở tầng Text-to-Cypher không tới được dữ kiện đã có trong graph** (xem phân tích Cypher
sinh sai trong EXP-003). Mốc này là điểm "trước" để so khi thử kiến trúc khác
(`long_context` → `vector` → `vector+graph-expand`, ngoài phạm vi tài liệu này).
