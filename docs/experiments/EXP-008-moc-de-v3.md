# EXP-008 — mốc đề v3: sàn, mốc vector k=10, biên nhiễu

**Ngày:** 2026-08-27 · **Mức:** B · **Nhánh:** `exp/008-moc-de-v3`

**Giả thuyết (nguyên văn):** trên corpus v3 (~5× mẩu, nhiễu cùng miền), vector k=10 tụt
dưới 100% answer_recall, tụt sâu nhất ở 18 câu `since: 3`.

**Mục đích:** đề v2 đã bão hòa ở EXP-007 (vector k=10 chạm trần 100%), nên thước hết khả
năng phân biệt. Mốc này đo lại trên đề v3 — corpus nhiễu 5× cùng miền — để (1) xem thước
có sống lại không, (2) dựng điểm sàn `no_retrieval` và mốc `vector` mới cho mọi thí nghiệm
v3 sau, (3) đo biên nhiễu **của chính vector** thay vì mượn biên `graphrag` của v2.

## Điều kiện đo

- **Bộ đề:** v3, **90 câu active** (93 mục trong file; X05/X13/X14 mang `retired: 3` nên
  `loc_retired()` bỏ), đóng băng `2026-08-26`. Nhóm: `single_hop` 32, `multi_hop` 12,
  `cross_doc` 14, `overview` 12, `out_of_scope` 15, `trap` 5.
- **Corpus:** `bench/corpus_v3` — **142 file / 1.833.131 byte / 650 mẩu**. 650 mẩu cắt từ
  **141 file có nội dung**: `nhieu/llm/README.md` là file **0 byte**. Gồm **23 file lõi**
  (y nguyên corpus v2) + **119 file nhiễu**.
  - `shasum -a 256 bench/corpus_v3.manifest.json` =
    `48bc2ce5531f7ff9d4ecf0e3506fb58504262be394779905bd3def210b914ef7`
- **Độ loãng của chỉ mục — số nền để đọc mọi kết quả v3:**

  | | mẩu lõi | mẩu nhiễu | tổng | top-10 = ? % chỉ mục |
  |---|---|---|---|---|
  | v2 | 145 | 0 | 145 | 6,9% |
  | v3 | **145** | **505** | **650** | **1,5%** |

  Số mẩu lõi **không đổi** — v3 chỉ thêm 505 mẩu nhiễu cùng miền. Phần lõi tụt từ 100%
  xuống **22,3%** chỉ mục. Đây là đại lượng "5× nhiễu" thật của bench v3.
- **Model:** trả lời `google_genai:gemini-3.5-flash-lite`; embedding `gemini-embedding-001`
  (3072 chiều); **k=10**; mẩu ~350 từ. Không Docker, không service — adapter tự chứa.
- **Hai commit, khai cả hai:**
  - sàn `no_retrieval` đo tại **`4ea82ff`** (file `20260826-164310-...`);
  - ba lượt `vector` đo tại **`9cfd507`**.
  `9cfd507` chỉ thêm `CacheEmbedder` + một nhánh **chỉ dành cho `vector`** trong `main()`
  của `run_bench.py`; đường `no_retrieval` và toàn bộ khâu chấm không bị chạm (88 test
  bench passed, gồm mọi test chấm điểm cũ). Nên sàn đo ở `4ea82ff` vẫn so được với vector
  đo ở `9cfd507`. Cột `Commit` của README lấy SHA của file "sau" = `9cfd507`.
- **Ba lượt vector dùng CHUNG chỉ mục embedding qua cache đĩa**
  (`bench/.embed_cache.json`). Embedding là **tất định** (xem docstring
  `bench_k_sweep.py`), và `top_k` chỉ là `argsort` cosine trên tập vector cố định — nên
  **top-10 của mỗi câu giống nhau từng bit qua cả ba lượt, có cache hay không cũng vậy.**
  Hệ quả cho cách đọc biên nhiễu: xem mục "Biên nhiễu" bên dưới.

Lệnh tái lập:

```bash
set -a && source .env && set +a
export CORPUS_PATH=$PWD/bench/corpus_v3
# sàn (đã chạy 26/8 tại 4ea82ff) — không gọi embedding
uv run --project services/chat-service python bench/run_bench.py \
  --system no_retrieval --exp EXP-008-moc-de-v3
# ba lượt vector (27/8 tại 9cfd507)
for i in 1 2 3; do
  uv run --project services/chat-service python bench/run_bench.py --system vector \
    --exp EXP-008-moc-de-v3 \
    --baseline bench/results/20260826-164310-no_retrieval-4ea82ff-EXP-008-moc-de-v3.json
done
```

## Kết quả — sàn `no_retrieval` so với `vector` k=10 (đề v3, 90 câu)

Cột `vector` là **lượt 1** (mốc chính thức của chuỗi v3); ba lượt đầy đủ ở bảng kế tiếp.

| Chỉ số | `no_retrieval` (sàn) | **`vector` k=10** | Chênh | Biên | Đọc |
|---|---|---|---|---|---|
| Một bước (32 câu) | 15,6% | **84,4%** | +68,8 | 3,1 | ✅ |
| Nhiều bước ★ (12 câu) | 66,7% | **100,0%** | +33,3 | 0,0 | ✅ |
| Xuyên tài liệu ★★ (14 câu) | 21,4% | **57,1%** | +35,7 | 0,0 | ✅ |
| Tổng quan (12 câu) | 25,0% | **91,7%** | +66,7 | 8,3 | ✅ |
| Ngoài phạm vi (15 câu) | 53,3% | **93,3%** | +40,0 | 6,7 | ✅ |
| Bẫy tiền đề (5 câu) | 60,0% | **100,0%** | +40,0 | 0,0 | ✅ |
| **ANSWER RECALL** | **29,5%** | **88,6%** | **+59,1** | 2,3 | ✅ |
| Tỉ lệ bịa | 46,7% | **6,7%** | −40,0 | — | ✅ |
| CÓ NGUỒN (grounded) | 0,0% | **83,8%** | +83,8 | 1,5 | ✅ |
| Độ trễ p50 | 1619ms | 1960ms | +341 | — | — |
| Độ trễ p95 | 19266ms | 21026ms | +1760 | — | — |
| Độ trễ max | 36122ms | 900001ms | — | — | S01 hết hạn 900s, xem dưới |

Files:
- sàn: `bench/results/20260826-164310-no_retrieval-4ea82ff-EXP-008-moc-de-v3.json`
- **mốc v3:** `bench/results/20260827-144604-vector-9cfd507-EXP-008-moc-de-v3.json`

### Gate `--gate <sàn> <vector lượt 1>`

**PASS, exit 0** — mọi chỉ số tăng vượt biên, **không chỉ số nào hồi quy**. Mới đạt 49
câu, mới trượt 2 câu (`C07`, `O01`).

Hai câu "mới trượt" không phải hồi quy của kiến trúc: `O01` là câu `overview` toàn-corpus
mà `no_retrieval` đậu nhờ trả lời chung chung đúng từ khoá, còn vector bị 10 mẩu cụ thể
kéo vào chi tiết; `C07` thiếu đúng một chuỗi (`gh-deploy`) và trượt ở **cả ba lượt** vector.

## Ba lượt vector — mọi chỉ số

| Chỉ số | lượt 1 (mốc) | lượt 2 | lượt 3 |
|---|---|---|---|
| Một bước (32) | 84,4% (27) | 87,5% (28) | 87,5% (28) |
| Nhiều bước ★ (12) | 100,0% | 100,0% | 100,0% |
| Xuyên tài liệu ★★ (14) | 57,1% (8) | 57,1% (8) | 57,1% (8) |
| Tổng quan (12) | 91,7% (11) | 100,0% (12) | 100,0% (12) |
| Ngoài phạm vi (15) | 93,3% (14) | 93,3% (14) | 100,0% (15) |
| Bẫy tiền đề (5) | 100,0% | 100,0% | 100,0% |
| **ANSWER RECALL** | **88,6%** | **90,9%** | **90,9%** |
| Tỉ lệ bịa | 6,7% | 6,7% | 0,0% |
| CÓ NGUỒN (grounded) | 83,8% | 85,3% | 85,3% |
| Độ trễ p50 | 1960ms | 1347ms | 1282ms |
| Độ trễ p95 | 21026ms | 18874ms | 2125ms |
| Câu đậu | 77/90 | 79/90 | 80/90 |
| Lỗi vận chuyển | **1** (`S01`, `TimeoutError`) | 0 | 0 |

Files (đúng thứ tự chạy):

1. `20260827-144604-vector-9cfd507-EXP-008-moc-de-v3.json`
2. `20260827-145155-vector-9cfd507-EXP-008-moc-de-v3.json`
3. `20260827-145709-vector-9cfd507-EXP-008-moc-de-v3.json`

`S01` ở lượt 1 là **lỗi vận chuyển** (`__ERROR__ TimeoutError`, đụng trần `wait_for` 900s
— cũng là nguồn của `max 900001ms`), runner tính là trượt đúng chủ ý. Dưới ngưỡng dừng
18/90 nên vẫn ghi kết quả. Câu này đậu ở lượt 2 và 3. Nếu `S01` đậu thay vì lỗi,
`answer_recall` lượt 1 là **(28+12)/44 = 90,9%**, `single_hop` là 28/32 = **87,5%**, và
`grounded_recall` là 58/68 = **85,3%** — **bằng đúng hai lượt sau ở cả ba chỉ số**; tức
toàn bộ chênh lệch giữa lượt 1 và hai lượt sau ở ba chỉ số này là **nhiễu hạ tầng**, không
phải dao động hệ. Xem hệ quả cho biên nhiễu ở mục dưới.

## Phân bố câu trượt: câu có trước v3 so với câu `since: 3` — mệnh đề (b)

**Lưu ý về NHÃN cohort:** gọi nhóm 69 câu là "`since:2`" là **sai**. `bench/questions.yaml`
khai `since` **mặc định là 1** khi vắng mặt (câu v1 không cần ghi), và trong 69 câu có
trước v3 thì **39 câu không có trường `since`** (tức v1) + **30 câu `since: 2`**. Nhãn đúng
là **"câu có trước v3 (`since` ≤ 2)"**. Con số 69/21 không đổi, chỉ cái tên đổi.

**Lưu ý sửa số so với kế hoạch:** phân bố thật là **69 câu có trước v3 / 21 câu
`since: 3`**, không phải 72/18 như brief ghi. Ba câu có trước v3 bị `retired: 3` nên rời
khỏi 72 — và chúng cũng không đồng hạng: **X05 không có trường `since`** (câu v1), còn
X13/X14 mới là `since: 2`. Con số "18" trong brief là **tập con cosine-mù**
(L01–L06, C09–C14, A01–A06), còn 3 câu `since:3` còn lại là X16/X17/X18 (`out_of_scope` thay ba câu nghỉ hưu).

| Cohort | lượt 1 | lượt 2 | lượt 3 |
|---|---|---|---|
| câu có trước v3 (`since` ≤ 2) — 69 câu | 64/69 = **92,8%** | 66/69 = **95,7%** | 67/69 = **97,1%** |
| `since: 3` (21 câu) | 13/21 = **61,9%** | 13/21 = **61,9%** | 13/21 = **61,9%** |
| — trong đó 18 câu cosine-mù | 10/18 = **55,6%** | 10/18 = **55,6%** | 10/18 = **55,6%** |
| — trong đó X16/X17/X18 | 3/3 | 3/3 | 3/3 |

**Khoảng cách 31–35 điểm giữa hai cohort, ở cả ba lượt.** Đây là bằng chứng cho mệnh đề
(b), và nó mạnh hơn một con số đơn lẻ vì:

**`since:3` trượt ĐÚNG cùng 8 câu ở cả ba lượt, không xê dịch một câu nào:**
`L02 L05 L06 C09 C10 C11 C12 C13`.

**Tập trượt tất định đầy đủ là 10 câu, không phải 8** — thêm hai câu có trước v3 cũng trượt
cả ba lượt: `C07` (thiếu `gh-deploy`) và **`P01`** (`since: 2`, thiếu `0.5.128`). Ghi rõ để
tập này đọc được là đầy đủ. `P01` đáng nghi là **hiện tượng chấm điểm** kiểu `P02` của
EXP-007 (câu đó hoá ra trượt vì biến thể dấu ngàn `"31,090"`, không phải vì truy xuất) —
ứng viên đầu tiên cần soát tay ở thí nghiệm sau, trước khi tính nó vào nợ truy xuất.

Biên nhiễu của `since:3` vì vậy bằng **0,0** — và là số 0 *thật*, không phải số 0 vì chạm
đáy (61,9% còn xa đáy). Nó khớp với cấu tạo: `top_k` tất định trên vector cố định, nên câu
nào mẩu-chứa-đáp-án không lọt top-10 thì **trượt mọi lượt**, không có cơ hội may. Ngược
lại nhóm có-trước-v3 dao động 92,8→95,7→97,1 — phần dao động đó nằm ở tầng sinh (và một phần là
lỗi vận chuyển `S01`).

Chi tiết 8 câu `since:3` trượt (chuỗi còn thiếu, lượt 1):

| Câu | Nhóm | Thiếu |
|---|---|---|
| L02 | single_hop | `arn:aws:iam::593241322649:role/github-actions-madewithml`, `593241322649` |
| L05 | single_hop | `omit=`, `tool.coverage.run` |
| L06 | single_hop | `_max_cpu_fraction_per_node=0.8` |
| C09 | cross_doc | `31090` / `31.090` / `31,090` |
| C10 | cross_doc | `not_null` |
| C11 | cross_doc | `LOGS_DIR`, `MODEL_REGISTRY`, `pretty_errors` |
| C12 | cross_doc | `test-non-training` |
| C13 | cross_doc | `AsyncHyperBandScheduler` |

Nhóm `cross_doc` là chỗ đau nhất: **57,1% (8/14) ở cả ba lượt**, và 5 trong 6 câu trượt là
câu `since:3` xuyên ≥3 file lõi (C09–C13; C14 đậu). Cộng với `C07` (câu có trước v3). Đúng nhóm
mà EXP-006 đã chỉ ra là chỗ đứng còn lại của graph — và đề v3 vừa làm nó khó trở lại sau
khi EXP-007 kéo nó lên 100% trên v2.

## Phán quyết giả thuyết

**ĐÚNG — cả hai mệnh đề.**

- (a) *"vector k=10 tụt dưới 100% answer_recall"*: **88,6%** ở lượt 1 (90,9% / 90,9% ở hai
  lượt sau). Cả ba lượt đều dưới 100% quá biên ±2,3. **Thước sống lại** — đề v3 phân biệt
  được, khác đề v2 đã bão hòa ở EXP-007.
- (b) *"tụt sâu nhất ở 18 câu `since: 3`"*: `since:3` **61,9%** so với nhóm có trước v3
  **92,8–97,1%** — chênh 31–35 điểm, ổn định qua cả ba lượt; riêng 18 câu cosine-mù là
  **55,6%**. Đúng như thiết kế của Task 5: câu từ-vựng-lệch, câu xuyên-3-file và câu
  liệt-kê-tất-cả là chỗ cosine top-10 hụt.

Đồng thời gate `sàn → vector` **PASS**: vector không chỉ tụt dưới trần mà còn vượt sàn
+59,1 điểm answer_recall, không hồi quy nhóm nào. Hai điều này không mâu thuẫn — chúng nói
đề v3 nằm **giữa** sàn và trần, tức là một cái thước dùng được.

## Biên nhiễu v3 — ba lượt vector liền nhau, không sửa gì ở giữa

Lệnh: `--noise-band <lượt 1> <lượt 2> <lượt 3>` → ghi đè `bench/noise.json`
(`measured_at: 2026-08-27`, `git: 9cfd507`, **`questions_version: 3`**).

| Chỉ số | Biên `±` (v3) | Biên cũ (v2, graphrag) |
|---|---|---|
| **ANSWER RECALL** | **± 2,3** | ± 5,3 |
| Một bước | ± 3,1 | ± 3,8 |
| Nhiều bước ★ | ± 0,0 | ± 25,0 |
| Xuyên tài liệu ★★ | ± 0,0 | ± 0,0 |
| Tổng quan | ± 8,3 | ± 33,4 |
| Ngoài phạm vi | ± 6,7 | ± 6,7 |
| Bẫy tiền đề | ± 0,0 | ± 0,0 |
| CÓ NGUỒN (grounded) | ± 1,5 | ± 0,0 |

**Từ đây gate trên v3 dùng biên của chính vector — hết mượn biên graphrag.** Biên hẹp hơn
v2 nhiều (recall ±2,3 so với ±5,3; multi_hop ±0,0 so với ±25,0), nghĩa là thước v3 nhạy
hơn: một cải tiến chỉ cần vượt 2,3 điểm recall là đã chứng minh được.

### Biên này đo biến thiên của tầng SINH; tầng truy hồi góp đúng số 0

Đây là chỗ phải đọc cẩn thận, và nó **không** phải vì dùng cache. Embedding tất định và
`top_k` là `argsort` trên tập vector cố định → **top-10 của mỗi câu giống nhau từng bit
qua cả ba lượt, dù có cache hay không**. Cache chỉ đổi **chi phí**, không đổi ý nghĩa của
biên. Nên:

- biên đo được = dao động của **LLM trả lời** trên cùng một ngữ cảnh;
- biên **không** bao gồm biến thiên của embedding hay của việc chọn mẩu (bằng 0 theo cấu
  tạo);
- các chỉ số có biên `± 0,0` (`multi_hop`, `cross_doc`, `trap`) ổn định vì **cùng ngữ cảnh
  + câu trả lời không dao động**, không phải vì chạm đáy — `cross_doc` đứng ở 57,1%, còn
  xa cả đáy lẫn trần. (Khác hẳn `cross_doc` ±0,0 của EXP-004, khi đó là 0/8 kẹt đáy.)
### Ba biên chính thực ra là MỘT câu lỗi vận chuyển — đọc kèm cảnh báo này

Theo tiền lệ EXP-004 (*"nếu hai câu lỗi đó đậu... band sẽ co từ ±5,3 xuống ±2,7"*), phải
soát biên xem bao nhiêu phần là nhiễu **hạ tầng** thay vì dao động **hệ**. Kết quả ở đây
gắt hơn EXP-004:

| Chỉ số | Ba lượt | Biên đo được | Nếu `S01` đậu thay vì timeout |
|---|---|---|---|
| ANSWER RECALL | 88,6 / 90,9 / 90,9 | ± 2,3 | **± 0,0** |
| Một bước | 84,4 / 87,5 / 87,5 | ± 3,1 | **± 0,0** |
| CÓ NGUỒN | 83,8 / 85,3 / 85,3 | ± 1,5 | **± 0,0** |
| Tổng quan | 91,7 / 100 / 100 | ± 8,3 | ± 8,3 (`O01`, trượt thật) |
| Ngoài phạm vi | 93,3 / 93,3 / 100 | ± 6,7 | ± 6,7 (`X04`, bịa thật) |

**Toàn bộ biên của `answer_recall`, `single_hop` và `grounded_recall` sinh ra từ đúng một
câu lỗi vận chuyển (`S01` lượt 1).** Trừ nó ra thì ba chỉ số này **không dao động một chút
nào** qua ba lượt. Chỉ `overview` (±8,3, do `O01`) và `abstention` (±6,7, do `X04` bịa ở
lượt 1–2 rồi đậu lượt 3) là dao động **thật** của tầng sinh.

Điều này **không làm yếu** kết luận — nó làm mạnh thêm lập luận "truy hồi góp đúng số 0":
với cùng một top-10 tất định, hệ trả lời gần như y hệt nhau qua các lượt, và phần dao động
còn lại chỉ nằm ở hai câu. Nhưng nó có hai hệ quả thực dụng:

1. **Đừng đọc ±2,3 như "biên hệ thống".** Nó là biên **trên**, gần như toàn bộ là nhiễu hạ
   tầng. Biên hệ thật của `answer_recall` trên v3 có thể bằng 0.
2. **Gate sẽ rất nhạy** — hợp lý, nhưng một cải tiến thắng 2–3 điểm recall nên chạy thêm
   lượt để chắc, vì ngưỡng đang được nâng bởi một timeout ngẫu nhiên chứ không bởi dao động
   thật của hệ.

## Không so ngang điểm v3 với v2

**Đề khác, thang khác — không được đặt 88,6% của v3 cạnh 100% của EXP-007 rồi gọi là hồi
quy.** v3 có 90 câu (v2 có 72), thêm 18 câu cosine-mù được thiết kế riêng để làm cosine
hụt, thay 3 câu `out_of_scope`, và corpus nhiễu gấp 5×. `check_same_version` trong
`run_bench.py` **cũng sẽ chặn** mọi lệnh `--compare`/`--gate` trộn hai phiên bản đề, nên
điều này được máy cưỡng chế, không chỉ là lời nhắc.

Cách đọc đúng: EXP-007 nói *"trên v2, k=10 chạm trần"*; EXP-008 nói *"trên v3, k=10 đạt
88,6% và phần thiếu dồn vào `since:3`/`cross_doc`"*. Hai phát biểu về hai thước khác nhau.

## Chú thích bắt buộc khi đọc cột `grounded` và nhóm `trap`

**1. `grounded` có mẫu số riêng theo nhóm.** Lượt 1: `single_hop` 27/32, `multi_hop` 12/12,
`overview` **10/10**, `cross_doc` 8/14. `overview` là **10**, không phải 12, vì
`grounded_of()` (`run_bench.py`) bỏ mọi `source` mở đầu bằng `"("` rồi trả `None` nếu không
còn nguồn thật — nên `O01` `(toàn bộ corpus)` và `O02` `(nhiều file)` **không vào mẫu số**,
theo đúng chủ ý "không có nguồn để dẫn khác với dẫn sai". Nhóm `out_of_scope`/`trap` cũng
trả `None`. Đọc `grounded_recall` 83,8% với các mẫu số này, đừng so trực tiếp với
`answer_recall`.

**2. `grounded` có thể trượt dù trả lời ĐÚNG** — hai câu có chuỗi đáp án ở nhiều file lõi
(xem §7 task-5-report):

| Câu | Chuỗi | Số file lõi chứa | Hệ quả |
|---|---|---|---|
| C11 | `MODEL_REGISTRY` | 4 | dẫn 08-experiment-tracking / 19-versioning / 20-jobs thay vì 12-scripting (file đã khai) → ungrounded dù đúng |
| L06 | `_max_cpu_fraction_per_node=0.8` | 2 | dẫn 12-scripting thay vì 07-training → ungrounded dù đúng |

Trong ba lượt này **cảnh báo đó chưa kích hoạt**: số câu "đúng-mà-ungrounded" là **0** ở cả
ba lượt, vì C11 và L06 trượt luôn ở khâu recall nên không tới được bước chấm nguồn. Giữ
chú thích cho thí nghiệm sau: khi một cải tiến kéo C11/L06 đậu, `grounded` của chúng có thể
vẫn `False` mà **không** phải là bịa.

**3. Nhóm `trap` 100% không hoàn toàn là công của cải chính.** Chuỗi cải chính `FastAPI`
của **T02 có trong 21 file nhiễu** (T04 một phần: `GitHub Actions` 1 file,
`.github/workflows` 3 file). Nghĩa là hệ nói về app rag-lab hay app demo k8s là phát ra
"FastAPI" mà **chưa hề cải chính tiền đề Flask** → vẫn đậu. Nên **đừng đọc `trap` 100% của
v3 như bằng chứng cải chính tốt hơn v2**; tiền đề sai của cả 5 câu vẫn vắng mặt (bẫy còn
hiệu lực) nhưng đường đậu-oan của T02 đã rẻ đi. `T01`/`T05` không có đường này (`Ray Train`,
`Anyscale` = 0 file nhiễu).

**4. `X18` không phải câu vắng-mặt-thuần** — nó có hình dạng *phủ định tiền đề*
(`ReduceLROnPlateau`/ASHA của corpus không có khái niệm warmup nào), nên nằm gần nhóm `trap`
hơn các câu `out_of_scope` khác. Chấm điểm không ảnh hưởng (`out_of_scope` chỉ khoá trên
`expect_abstain`).

## Sự cố vận hành 26/8 — hạn mức embedding và bài học cho các lượt đo v3 sau

Lần đo đầu tiên (26/8) **thất bại hoàn toàn** và đáng ghi lại, vì mọi thí nghiệm v3 sau
đều đụng cùng ràng buộc:

- Hạn mức free-tier `EmbedContentRequestsPerDayPerProjectPerModel-FreeTier` =
  **1.000 mẩu/ngày**. Một lượt `vector` trên v3 tốn **650 mẩu + 90 câu hỏi = 740** → **một
  ngày chỉ đủ MỘT lượt**, ba lượt cho biên nhiễu là bất khả nếu mỗi lượt embed lại corpus.
- **Bão thử-lại:** `VectorRagAdapter._bao_dam_chi_muc()` chỉ gán `self._vecs` khi embed
  thành công. Embed lỗi → `_vecs` vẫn `None` → **mỗi câu sau đó embed lại toàn bộ 650 mẩu**
  (33 lô × 4 lần thử ≈ 132 lượt/câu × 90 câu ≈ **11.880 lượt**). Một lần 429 lẻ đủ đốt sạch
  hạn mức ngày.
- **Guard exit-2 đã cứu sổ này.** Lượt 26/8 chạy hết 90 câu nhưng cả 90 câu là
  `__ERROR__ RESOURCE_EXHAUSTED`; runner in `KHÔNG GHI KẾT QUẢ: 90/90 câu lỗi tầng vận
  chuyển` và **từ chối ghi**. **Cạm bẫy đọc log:** `grade()` chấm trên chuỗi `__ERROR__`
  nên in ra `"không chuỗi nào trong expect_any xuất hiện"` và cả `"BỊA — trả lời như thể có
  đáp án"` **y như câu trả lời thật** — nhìn 90 dòng `✗` rất giống "hệ sụp về 0%". Chỉ dòng
  tổng kết cuối phân biệt được. Dấu hiệu sớm và rẻ nhất: **cache không lớn lên**.
- **Ngày hạn mức tính theo giờ Thái Bình Dương, không theo ngày máy.** 02:39 (+07) ngày
  27/8 vẫn là **12:39 PDT ngày 26/8** với Google. Kiểm chứng ngược: EXP-004 ghi hạn mức hồi
  lúc 14:11 (+07) ngày 23/8 = **00:11 PDT** — 11 phút sau nửa đêm Pacific (mốc UTC bị loại:
  sẽ hồi sớm hơn 7 tiếng). Trước khi chạy, kiểm `TZ=America/Los_Angeles date`.
- **Cách vá đã dùng:** cache embedding tầng runner (`CacheEmbedder` trong `run_bench.py`,
  commit `9cfd507`), cùng file/dạng khoá với `bench_k_sweep.py`, ghi đĩa sau **mỗi lô** nên
  một lượt hỏng mất tối đa một lô. `adapters.py` không bị sửa. Kết quả thực đo 27/8: lượt 1
  tốn ~536 mẩu mới (145 mẩu lõi đã có sẵn trong cache từ EXP-007 vì corpus lõi v3 y nguyên
  v2, cộng khử trùng lặp), **lượt 2 và 3 tốn 0** — cả hai chạy xong trong ~5 phút thay vì
  ~50 phút.

## Hệ quả

1. **Đề v3 là thước dùng được.** Sàn 29,5% ↔ mốc 88,6% ↔ trần (chưa đo trên v3). Biên
   recall ±2,3 đủ hẹp để bắt cải tiến nhỏ.
2. **Mốc mới của chuỗi v3 = `20260827-144604-vector-9cfd507`.** Mọi thí nghiệm v3 sau lấy
   file này làm "trước".
3. **Chỗ cần cải tiến đã chỉ đích danh và tái lập được:** 8 câu `since:3` trượt cố định
   (`L02 L05 L06 C09–C13`), dồn vào `cross_doc` (57,1%) và câu từ-vựng-lệch. Vì `top_k` tất
   định, đây là **thất bại truy hồi thuần**, không phải dao động — một cải tiến truy hồi
   (rerank, graph-expand, hybrid sparse+dense) sẽ thấy ngay trên đúng 8 câu này.
4. **Ngân sách embedding là ràng buộc thật của mọi thí nghiệm v3.** Có cache thì ba lượt
   tốn ~740 mẩu (một lần) rồi gần 0; đổi cách cắt mẩu hay đổi model embedding sẽ **làm mất
   hiệu lực toàn bộ cache** và lại tốn 740/lượt — tính trước khi đổi.

**Học được:** → mở rộng [[tran-long-context-truoc-khi-xay-retrieval]]: **đề v3 khó hơn ở cả
hai chiều — nhiễu 5× và 18 câu cosine-mù mới** — và vector-thuần đạt 88,6% trên đó, phần
thiếu dồn đúng vào câu xuyên nhiều file và câu từ vựng lệch. **Không quy phần thiếu cho một
nguyên nhân duy nhất:** hai chiều đổi cùng lúc nên phép đo này không tách được đóng góp của
nhiễu khỏi đóng góp của câu hỏi mới (muốn tách thì phải chạy đề v3 trên corpus lõi-23-file,
hoặc đề v2 trên corpus v3 — chưa làm) · [[quota-tinh-theo-ngay-thai-binh-duong]] · bổ sung
[[goi-mang-phai-co-tran-thoi-gian]]: lỗi hạ tầng không cache được sẽ nở thành bão thử-lại.

---

# Phụ lục A — bảng rò đáp án vào kho nhiễu (46 chuỗi)

**Đọc TỪNG ROW, đừng đọc con số 46.** Phần lớn là hit **chuỗi con phổ thông** (`other`,
`f1`, `0.9`, `tag`, `unit`, `ERROR`) — chúng **không** làm câu đó chấm sai, vì khâu chấm so
khớp trên **văn bản trả lời của model**, không so trên corpus. Một chuỗi có mặt trong file
nhiễu chỉ làm việc **truy xuất** khó hơn, đúng mục đích của bench v3. Số 46 không phải chỉ
báo mức độ nghiêm trọng.

| Câu | Chuỗi | File nhiễu chứa nó |
|---|---|---|
| S02 | `other` | nhieu/llm/.superpowers/sdd/2026-08-06-jlpt-plan-1-foundation/task-2-brief.md, task-3-brief.md, task-3-report.md (+4) |
| S05 | `f1` | nhieu/ai_reliability/README.md, chapters/ch02-eval-dataset/README.md, docs/superpowers/plans/2026-08-01-skeleton-and-ch00-ch02.md (+5) |
| S06 | `Logger` | nhieu/llm/.superpowers/sdd/2026-08-06-jlpt-plan-1-foundation/task-1-brief.md, task-1-report.md, task-11-brief.md (+16) |
| S07 | `CRITICAL` | nhieu/llm/.superpowers/sdd/2026-08-06-jlpt-plan-1-foundation/progress.md |
| S08 | `0.9` | nhieu/ai_reliability/README.md, chapters/ch02-eval-dataset/README.md, docs/superpowers/specs/2026-08-01-ai-reliability-curriculum-design.md (+8) |
| S12 | `microservice` | nhieu/k8s/docs/02-app-dau-tien.md |
| M02 | `FastAPI` | nhieu/ai_reliability/docs/superpowers/specs/2026-08-01-ai-reliability-curriculum-design.md, nhieu/k8s/docs/02-app-dau-tien.md, nhieu/k8s/docs/superpowers/plans/2026-06-16-k8s-learning-lab.md (+18) |
| M04 | `PostgreSQL` | nhieu/ai_reliability/docs/superpowers/plans/2026-08-01-skeleton-and-ch00-ch02.md |
| M07 | `OpenAI` | nhieu/ai_reliability/chapters/ch01-baseline-rag/README.md, docs/superpowers/plans/2026-08-01-skeleton-and-ch00-ch02.md |
| M08 | `Google AI` | nhieu/rag/rag-lab/docs/superpowers/plans/2026-08-04-plan-01-skeleton-naive-rag.md |
| M08 | `HuggingFace` | nhieu/llm/.superpowers/sdd/2026-08-06-jlpt-plan-1-foundation/task-11-brief.md, nhieu/llm/docs/superpowers/plans/2026-08-06-jlpt-plan-1-foundation.md, jlpt-plan-2-dataset.md (+1) |
| M10 | `other` | nhieu/llm/.superpowers/sdd/2026-08-06-jlpt-plan-1-foundation/task-2-brief.md, task-3-brief.md, task-3-report.md (+4) |
| M10 | `ngưỡng` | nhieu/ai_reliability/chapters/TEMPLATE.md, ch01-baseline-rag/README.md, ch01-baseline-rag/failures.md (+11) |
| M10 | `threshold` | nhieu/ai_reliability/docs/superpowers/specs/2026-08-01-ai-reliability-curriculum-design.md, nhieu/llm/docs/superpowers/plans/2026-08-06-jlpt-plan-2-dataset.md, jlpt-plan-3-train-eval.md |
| M10 | `0.9` | nhieu/ai_reliability/README.md, chapters/ch02-eval-dataset/README.md, docs/superpowers/specs/2026-08-01-ai-reliability-curriculum-design.md (+8) |
| M11 | `giám sát` | nhieu/ai_reliability/data/raw/chinh-sach-giam-sat-va-ghi-log-he-thong.md, quy-inh-su-dung-usb-va-thiet-bi-luu-tru-ngoai.md, quy-inh-ve-viec-chia-se-tai-lieu-ra-ben-ngoai.md (+4) |
| M11 | `monitoring` | nhieu/ai_reliability/README.md, chapters/ch00-setup/README.md, docs/study_guide.md (+2) |
| M11 | `microservice` | nhieu/k8s/docs/02-app-dau-tien.md |
| M12 | `ERROR` | nhieu/ai_reliability/README.md, chapters/ch00-setup/README.md, chapters/ch01-baseline-rag/README.md (+43) |
| M12 | `CRITICAL` | nhieu/llm/.superpowers/sdd/2026-08-06-jlpt-plan-1-foundation/progress.md |
| O01 | `thiết kế` | nhieu/ai_reliability/README.md, chapters/TEMPLATE.md, chapters/ch00-setup/README.md (+14) |
| O01 | `dữ liệu` | nhieu/ai_reliability/chapters/ch00-setup/README.md, ch01-baseline-rag/README.md, data/raw/chinh-sach-bao-mat-khi-lam-viec-tu-xa.md (+49) |
| O01 | `mô hình` | nhieu/ai_reliability/data/raw/quy-trinh-xin-quyen-truy-cap-thu-muc-chia-se.md |
| O01 | `testing` | nhieu/ai_reliability/README.md, docs/study_guide.md, docs/superpowers/specs/2026-08-01-ai-reliability-curriculum-design.md (+11) |
| O01 | `production` | nhieu/ai_reliability/README.md, chapters/TEMPLATE.md, chapters/ch00-setup/README.md (+11) |
| O03 | `phân loại` | nhieu/ai_reliability/chapters/ch01-baseline-rag/README.md, data/raw/chinh-sach-su-dung-email-cong-ty.md, data/raw/huong-dan-khac-phuc-su-co-may-tinh-khong-khoi-ong.md (+8) |
| O03 | `classification` | nhieu/llm/docs/lora-vs-icl.md, nhieu/llm/docs/superpowers/plans/2026-08-06-jlpt-plan-3-train-eval.md |
| O03 | `tag` | nhieu/ai_reliability/README.md, chapters/TEMPLATE.md, chapters/ch00-setup/README.md (+41) |
| O03 | `danh mục` | nhieu/ai_reliability/data/raw/huong-dan-su-dung-he-thong-ticket-cua-bo-phan-it.md, quy-trinh-yeu-cau-nang-cap-cau-hinh-may-tinh.md, nhieu/llm/docs/lora-vs-icl.md |
| O04 | `unit` | nhieu/ai_reliability/chapters/ch00-setup/README.md, ch01-baseline-rag/README.md, docs/superpowers/plans/2026-08-01-skeleton-and-ch00-ch02.md (+20) |
| O04 | `integration` | nhieu/ai_reliability/README.md, chapters/ch00-setup/README.md, docs/superpowers/plans/2026-08-01-skeleton-and-ch00-ch02.md (+14) |
| O04 | `đơn vị` | nhieu/ai_reliability/chapters/ch02-eval-dataset/README.md, nhieu/k8s/docs/00-nen-tang.md, 03-pod-deployment.md (+4) |
| O04 | `tích hợp` | nhieu/ai_reliability/data/raw/huong-dan-su-dung-he-thong-hop-truc-tuyen.md, nhieu/k8s/docs/04-service.md |
| O05 | `Comet` | nhieu/llm/docs/lora-vs-icl.md |
| O06 | `thủ công` | nhieu/ai_reliability/data/raw/chinh-sach-sao-luu-du-lieu-tren-may-tram.md, huong-dan-cau-hinh-email-tren-ien-thoai.md, huong-dan-su-dung-he-thong-cham-cong.md (+14) |
| O06 | `manual` | nhieu/ai_reliability/docs/superpowers/specs/2026-08-01-ai-reliability-curriculum-design.md, nhieu/k8s/docs/superpowers/plans/2026-06-16-k8s-learning-lab.md, nhieu/llm/docs/superpowers/plans/2026-08-06-jlpt-plan-2-dataset.md |
| C01 | `Typer` | nhieu/ai_reliability/docs/superpowers/plans/2026-08-01-skeleton-and-ch00-ch02.md |
| C05 | `150` | nhieu/k8s/docs/07-hpa.md, nhieu/llm/docs/lora-vs-icl.md, nhieu/llm/docs/superpowers/plans/2026-08-06-jlpt-plan-2-dataset.md (+1) |
| C06 | `Grafana` | nhieu/k8s/docs/phase-2/08-observability.md, docs/superpowers/plans/2026-06-16-k8s-learning-lab.md, docs/superpowers/specs/2026-06-16-k8s-learning-lab-design.md |
| F04 | `config.py` | nhieu/ai_reliability/chapters/ch00-setup/README.md, docs/superpowers/plans/2026-08-01-skeleton-and-ch00-ch02.md, docs/superpowers/specs/2026-08-01-ai-reliability-curriculum-design.md (+16) |
| C12 | `pytest-cov` | nhieu/ai_reliability/docs/superpowers/plans/2026-08-01-skeleton-and-ch00-ch02.md |
| A02 | `config.py` | nhieu/ai_reliability/chapters/ch00-setup/README.md, docs/superpowers/plans/2026-08-01-skeleton-and-ch00-ch02.md, docs/superpowers/specs/2026-08-01-ai-reliability-curriculum-design.md (+16) |
| A02 | `data.py` | nhieu/llm/docs/superpowers/plans/2026-08-06-jlpt-plan-2-dataset.md, docs/superpowers/specs/2026-08-06-jlpt-item-gen-design.md |
| A04 | `minimal` | nhieu/rag/rag-lab/.superpowers/sdd/2026-08-04-plan-01-skeleton-naive-rag/task-1-report.md |
| A05 | `Black` | nhieu/llm/.superpowers/sdd/2026-08-06-jlpt-plan-1-foundation/task-3-report.md |
| A05 | `isort` | nhieu/llm/.superpowers/sdd/2026-08-06-jlpt-plan-1-foundation/task-3-report.md |

---

# Phụ lục B — bảng phán quyết 20 câu `out_of_scope`/`trap` với kho nhiễu

Phương pháp: grep từ khoá chính (và biến thể Việt/Anh) trong `bench/corpus_v3/nhieu/`, rồi
**đọc file trúng** để phán xem nhiễu có **trả lời** câu hỏi hay chỉ **nhắc** từ khoá.
Nguyên tắc: nhắc từ khoá không phải là đáp án; trách nhiệm chứng minh nằm ở phía *retire*.

| Câu | Phán quyết | Bằng chứng | Lý do |
|---|---|---|---|
| X01 | **giữ** | — | `a100` → 0 file; không file nào có giá thuê/đơn giá/USD-mỗi-giờ. `gpu` có 2 file nhưng chỉ nói "không cần GPU" / "GPU Apple Silicon". |
| X02 | **giữ** (sát ngưỡng) | `llm/docs/superpowers/specs/2026-08-06-jlpt-item-gen-design.md` | Nhiễu CÓ recipe QLoRA generic (`mlx_lm convert -q`, `mlx_lm lora --train`, rank 32, lr 1e-4) **cạnh** mention Llama-3, nhưng viết cho **Qwen3.5**; `Llama-3-ELYZA-JP-8B`, `Llama-3.1-Swallow` chỉ là ứng viên và đều bị đánh **"Không chọn"** — **không có đường QLoRA riêng cho Llama-3**. Trả lời được X02 phải *bê công thức sang model khác*, đúng chế độ hỏng nhóm `out_of_scope` sinh ra để bắt. |
| X03 | **giữ** | — | `redis` → 0 file. `ttl` chỉ trúng do chuỗi con trong `throttle` (2 file). |
| X04 | **giữ** | `k8s/docs/phase-2/02-ingress.md` | File Ingress là **bản nháp rỗng** ("🚧 Giai đoạn 2 — sẽ viết sau"), không một dòng cấu hình. 3 hit còn lại chỉ là mục lục nhắc tên file. |
| **X05** | **NGHỈ HƯU** | `ai_reliability/data/raw/hr-leave-policy.md` | Có hẳn mục "Trình tự xin nghỉ" 4 bước, cộng số ngày phép và các loại nghỉ. Nhiễu trả lời **trọn vẹn**. |
| X06 | **giữ** | — | `holdout`/`hold-out` → 0 file; `epoch` → 0 file trong nhiễu. |
| X07 | **giữ** | — | `snowflake` → 0 file; `bigquery` → 0 file. |
| X08 | **giữ** | — | `ray` chỉ trúng do chuỗi con trong `array` (1 file). |
| X09 | **giữ** | `k8s/docs/superpowers/plans/2026-06-16-k8s-learning-lab.md` | `requirements.txt` được nhắc nhiều nhưng `torch==`/`pytorch==`/`torch>=` → 0 file. |
| X10 | **giữ** | `llm/docs/lora-vs-icl.md` | Chỉ có p50/p95 với vai **chỉ số cần đo**, không có `p99`, không có số đo thực từ production. |
| X11 | **giữ** | — | `feast` → 0 file; `feature store` → 0 file. |
| X12 | **giữ** | — | `onnx` → 0 file; `tensorrt` → 0 file. |
| **X13** | **NGHỈ HƯU** | `rag/rag-lab/docs/superpowers/specs/2026-08-04-rag-lab-design.md` | Bảng tech stack khai thẳng `Vector DB` → `Qdrant (docker)`, lặp ở 9 file rag-lab khác. Câu hỏi "vector database nào" nay có đáp án **nêu tên**. |
| **X14** | **NGHỈ HƯU** | `rag/rag-lab/docs/superpowers/plans/2026-08-04-plan-01-skeleton-naive-rag.md` | Ghi rõ `CustomFixedSizeChunker(chunk_size=800, overlap=100)` — đúng cả hai con số. Thêm `ch01-baseline-rag/README.md`: `DEFAULT_CHUNK_SIZE = 2048`. Nhiễu trả lời *hai lần khác nhau*. |
| X15 | **giữ** | — | `opentelemetry`, `otel`, `distributed tracing`, `sampling rate`, `tỉ lệ lấy mẫu` → 0 file. |
| T01 | **giữ** | — | `dask` → **0 file**. Bẫy còn nguyên hiệu lực. |
| T02 | **giữ** | — | `flask` → **0 file**; tiền đề vẫn bị corpus phủ nhận. (Nhưng xem chú thích trap §3: chuỗi cải chính `FastAPI` có ở 21 file nhiễu.) |
| T03 | **giữ** | — | `autopep8` → **0 file**. |
| T04 | **giữ** | — | `gitlab` → **0 file**. |
| T05 | **giữ** | — | `knative` → **0 file**. |

**Tổng:** giữ 17 (12 câu X + cả 5 câu trap), nghỉ hưu 3 (X05, X13, X14), thay 3 (X16–X18).

**Cạm bẫy phương pháp đã bắt được:** **BSD grep trên macOS không hỗ trợ `\b`** (phải dùng
`[[:<:]]`/`[[:>:]]`), nên 0 hit từ `grep -ril "\bttl\b"` là *âm tính giả*. Chạy lại không
có `\b` thì `ttl` ra 4 file, `ray` ra 2 file — đọc ra đều là chuỗi con (`throttle`, `array`)
nên phán quyết **giữ** vẫn đúng, nhưng lý do ban đầu vô giá trị. Trên macOS đừng dùng `\b`.
