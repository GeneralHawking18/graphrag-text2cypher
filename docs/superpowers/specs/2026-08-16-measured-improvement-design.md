# Skill `measured-improvement` — đặc tả

> Thủ tục bắt buộc mỗi khi cải tiến hệ thống: đặt tên, đo trước, sửa, đo sau, ghi sổ.
> Dựa trên bộ đo đã đặc tả ở [benchmark](2026-08-12-benchmark-design.md) — tài liệu này
> không định nghĩa thêm chỉ số nào, chỉ định nghĩa **cách dùng** chúng.
>
> Trạng thái: `bench/` đã cài (commit `0e9e945`) nhưng **chưa chạy lần nào** —
> `bench/results/` rỗng. Hệ quả với thiết kế này: xem [mục 9](#9-nhánh-chưa-có-mốc).

## 1. Vấn đề

Cách làm thí nghiệm hiện nay, quan sát từ chính kho này:

`services/ingest-service/sweep_tmp.py` và `bench_chunk_model.py` — hai script không được
theo dõi bởi git, đo cỡ cửa sổ chunk bằng các chỉ số tự chế (cạnh mồ côi, quan hệ ngoài
từ vựng đóng, id gần trùng), in kết quả ra terminal.

Sau khi phiên làm việc đóng lại, mất ba thứ:

| Mất gì | Hệ quả |
|---|---|
| Con số | Không biết cấu hình cũ cho kết quả bao nhiêu, muốn biết phải chạy lại |
| Lý do | Ba tuần sau không ai trả lời được "vì sao `chunk_size` là 4000" |
| Bài học | Cùng một ngõ cụt bị đâm vào lần thứ hai |

Cái mất nặng nhất không phải code — là **lý do**. Code còn trong git; lý do thì không ở
đâu cả.

Thêm một chế độ hỏng riêng: đo cục bộ nhìn được một tầng, nên một thay đổi có thể **đẹp
ở tầng được đo và hỏng ở tầng không được đo**. Cửa sổ chunk lớn hơn cho nhiều quan hệ
hơn ở tầng trích xuất, đồng thời làm loãng ngữ cảnh ở tầng trả lời. Nhìn qua
`sweep_tmp.py` thì thay đổi đó toàn màu hồng.

## 2. Mục tiêu

1. Mỗi cải tiến có **tên gọi** tra cứu được, xuyên suốt từ nhánh git tới sổ.
2. Mọi tuyên bố "tốt hơn" đều có **cặp số trước–sau**, không có ngoại lệ.
3. Thay đổi làm hỏng chỗ khác bị **chặn lại**, không lọt vào code chính.
4. Bài học tích luỹ ở nơi tra được, không bốc hơi cùng phiên làm việc.

## 3. Phi mục tiêu

| Không làm | Vì sao |
|---|---|
| Bắt mọi thí nghiệm thăm dò chạy bench đầy đủ | 15 phút + vài chục lượt LLM cho một lần sweep là cái giá khiến skill bị bỏ qua |
| Tự động sinh khung file thí nghiệm | Chưa chạy thí nghiệm thật nào theo khung này; sinh code cho một phỏng đoán rồi phải sửa cả code lẫn file đã sinh |
| Thay `bench/` bằng công cụ đo mới | Bộ đo đã đặc tả và cài xong; đây chỉ là thủ tục dùng nó |
| Chấm điểm chất lượng code | Việc của `/code-review` |

## 4. Kiến trúc

Ba thành phần, tách theo **vòng đời** chứ không theo chủ đề:

| Thành phần | Ở đâu | Vòng đời | Ai đọc |
|---|---|---|---|
| Thủ tục | `.claude/skills/measured-improvement/SKILL.md` | hiếm đổi | Claude, mỗi lần kích hoạt |
| Cửa chặn | `bench/run_bench.py --gate` | hiếm đổi | máy |
| Sổ thí nghiệm | `docs/experiments/` | mọc thêm mỗi lần | người + Claude, khi tra |

**Vì sao tách sổ khỏi skill.** Nội dung `SKILL.md` được nạp vào ngữ cảnh mỗi lần skill
kích hoạt. Sổ nhét vào đó thì sau hai mươi thí nghiệm, mỗi lần cải tiến phải nạp lại
toàn bộ lịch sử — vừa tốn vừa làm loãng chính phần thủ tục. Sổ chỉ mở khi có lý do mở.

## 5. Cò súng

Skill chỉ chạy nếu `description` khớp với câu người dùng gõ. Đây là quyết định thiết kế,
không phải chi tiết cài đặt: description hụt thì skill không bao giờ kích hoạt và toàn bộ
phần còn lại vô nghĩa.

```yaml
---
name: measured-improvement
description: >
  Dùng khi được yêu cầu cải tiến, cải thiện, tối ưu, thử nghiệm, tinh chỉnh, hay
  thay đổi chất lượng của ingest / trích xuất / graph / retrieval / prompt / chunk /
  model / Cypher. Cũng dùng khi cần biết một thay đổi trước đây có hiệu quả không,
  hoặc khi muốn so hai cấu hình. improve, optimize, tune, experiment, benchmark, sweep.
---
```

Phủ cả tiếng Việt lẫn tiếng Anh vì cả hai đều xuất hiện trong cách người dùng đặt câu.

## 6. Thủ tục bảy bước

```
1 đặt tên → 2 kiểm mốc → 3 chọn mức → 4 sửa → 5 đo lại → 6 gate → 7 ghi sổ
                 │
                 └─ chưa có mốc → DỪNG (mục 9)
```

### 6.1. Đặt tên và chốt giả thuyết

Sinh ID kế tiếp bằng cách đọc `docs/experiments/README.md`. Dạng
`EXP-<số 3 chữ số>-<slug>`, ví dụ `EXP-004-chunk-window`.

Phát biểu giả thuyết **một câu, có thể sai được** — nêu rõ chỉ số nào sẽ đổi theo hướng
nào. "Cải thiện chất lượng graph" không phải giả thuyết; "cửa sổ 4000 làm đứt quan hệ ở
biên, tăng lên 8000 sẽ giảm tỉ lệ cạnh mồ côi" thì có.

Xác nhận tên + giả thuyết với người dùng trước khi đi tiếp.

### 6.2. Kiểm mốc

Đọc `bench/results/`. Không có file nào của hệ liên quan → **dừng**, xem mục 9.

Mốc "trước" là **lần đo gần nhất của code hiện đang có**, không phải lần đo gần nhất theo
thời gian. Thí nghiệm bị bỏ (code hoàn nguyên) thì kết quả của nó **không** được dùng làm
mốc cho lần sau.

Luật này không suy ra được từ tên file: thứ duy nhất máy đọc được trong file kết quả là
`git` (SHA ngắn), và từ đó không biết được thay đổi ấy còn nằm trong HEAD hay đã bị hoàn
nguyên. Nên cơ chế là **ghi thẳng vào dữ liệu**: `--exp` ghi thêm trường `baseline` trỏ
tới file kết quả được dùng làm mốc.

```json
{"run_id": "20260816-101500-graphrag-9d8e7f6",
 "exp": "EXP-004-chunk-window",
 "baseline": "20260815-143022-graphrag-f808ce9.json"}
```

Thủ tục chọn mốc, theo thứ tự:

1. Đọc `docs/experiments/README.md`, tìm thí nghiệm gần nhất có **cột Commit không trống**
   (tức là được giữ) — mốc là file kết quả "sau" của nó.
2. Chưa có thí nghiệm nào được giữ → mốc là lần chạy mốc gốc (mục 9).

Lấy file mới nhất theo thời gian là **sai**, vì file mới nhất có thể thuộc một thí nghiệm
vừa bị bỏ.

### 6.3. Chọn mức bằng chứng

Xem mục 7. Chọn sai mức là chế độ hỏng chính của thủ tục này, nên bước chọn tách riêng và
phải nói rõ ra, không ngầm định.

### 6.4. Sửa code

Trên nhánh riêng đặt tên theo ID: `exp/004-chunk-window`.

### 6.5. Đo lại

Cùng cách đo, cùng tham số như bước 6.2. Đổi cách đo giữa hai lần thì cặp số không so
được, và đây là lỗi khó phát hiện sau khi đã ghi sổ.

Với mức hệ thống, truyền ID vào runner để kết quả gắn được với thí nghiệm:

```bash
uv run python bench/run_bench.py --system graphrag --exp EXP-004-chunk-window
```

### 6.6. Chạy gate

```bash
uv run python bench/run_bench.py --gate <trước.json> <sau.json>
```

**Không được viết kết luận vào sổ trước khi lệnh này chạy xong.** Hợp đồng ở mục 8.1.

### 6.7. Ghi sổ

Ba việc, cả ba đều bắt buộc, kể cả khi thí nghiệm thất bại:

1. Tạo `docs/experiments/EXP-004-chunk-window.md` (khung ở mục 8.2)
2. Thêm một dòng vào bảng `docs/experiments/README.md`
3. Có bài học tổng quát hơn thí nghiệm → thêm file vào `docs/knowledge/`

**Thí nghiệm thất bại vẫn ghi sổ.** Đây là điều khoản dễ bị bỏ nhất và cũng đáng giá
nhất: biết một hướng đã thử và hỏng thì lần sau khỏi thử lại.

## 7. Hai mức bằng chứng

| | Mức A — cục bộ | Mức B — hệ thống |
|---|---|---|
| Đo gì | một tầng của pipeline | 40 câu qua toàn hệ |
| Công cụ | script riêng kiểu `bench_chunk_model.py` | `bench/run_bench.py` |
| Cần | không cần Docker | Docker + Neo4j + chat-service |
| Chi phí | vài phút | ~15 phút, vài chục lượt LLM |
| Trả lời được | "tầng này có tốt lên không" | "người dùng hỏi có được đáp đúng không" |
| Mù chỗ nào | cuối đường ống | hỏng ở tầng nào |

**Quy tắc:** thăm dò dùng mức A. **Đổi giá trị mặc định trong code chính thì bắt buộc
mức B**, bất kể mức A đẹp đến đâu.

Ranh giới nằm đúng ở bước nhảy từ "thăm dò thấy khá" sang "sửa code chính rồi commit" —
chỗ trượt tự nhiên nhất, vì lúc đó con số đẹp đã có trong tay và việc sửa chỉ mất một
dòng.

Mức A vẫn phải: ghi số trước/sau của chính phép đo đó, và **commit script đo** (không để
untracked như `sweep_tmp.py`), vì không có script thì con số không tái lập được.

Sổ ghi rõ mức của từng thí nghiệm. Kết quả mức A **không** được phát biểu như kết luận
về hệ thống.

## 8. Định dạng

### 8.1. Gate — hợp đồng

Thêm chế độ `--gate` vào `bench/run_bench.py`. Hàm `compare()` hiện có tính đúng những
chênh lệch cần thiết nhưng **in thẳng ra màn hình, không trả về gì** — nên bước đầu là
tách nó làm hai: một hàm `diff(a, b) -> dict` trả về Δ theo từng nhóm cùng danh sách câu
mới đạt / mới trượt, và một hàm in dùng kết quả đó. `--compare` và `--gate` dùng chung
hàm tính, khác nhau ở phần in và ở việc `--gate` thêm **ngưỡng và phán quyết**.

Ngưỡng đọc từ `bench/noise.json` — **ngoài** `bench/results/`, vì runner đang
`glob("*.json")` trên thư mục đó để tìm lần chạy trước; để trong đó thì biên nhiễu bị
nhặt nhầm thành một kết quả chạy:

```json
{"measured_at": "2026-08-16", "git": "a1b2c3d", "runs": 3,
 "band": {"answer_recall": 2.1, "single_hop": 4.2, "multi_hop": 3.5,
          "overview": 5.0, "abstention": 3.1}}
```

Sinh bằng: `--noise-band f1.json f2.json f3.json` — biên mỗi nhóm là `max − min` qua các
lần chạy. Ba lần là tối thiểu; nhiều hơn thì chặt hơn.

Không có `bench/noise.json` → dùng ngưỡng tạm **5,0 điểm cho mọi nhóm**, và in cảnh báo ở mỗi
lần chạy. Cảnh báo lặp lại là cố ý: chỗ thiếu phải hiện ra chứ không lặng lẽ trôi.

Phân loại mỗi nhóm chỉ số:

| Điều kiện | Nhãn |
|---|---|
| `Δ > biên` | ✅ tăng thật |
| `\|Δ\| ≤ biên` | ⚠️ trong nhiễu, chưa kết luận được |
| `Δ < −biên` | ❌ hồi quy |

Phán quyết, ba trạng thái:

| Trạng thái | Khi nào | Nghĩa |
|---|---|---|
| `FAIL` | có ≥1 nhóm hồi quy | không được ghi "cải thiện"; hoàn nguyên hoặc sửa tiếp |
| `NEUTRAL` | không hồi quy, cũng không nhóm nào tăng thật | không chứng minh được gì; không đủ cớ để giữ |
| `PASS` | có ≥1 nhóm tăng thật, không nhóm nào hồi quy | giữ |

Ba trạng thái chứ không phải hai, vì "không hỏng gì" khác hẳn "tốt lên" — gộp lại thì
mọi thay đổi vô thưởng vô phạt đều được ghi công.

Exit code: 0 cho `PASS`, 1 cho `NEUTRAL`, 2 cho `FAIL`.

Gate chỉ phục vụ mức B. Mức A không có định dạng chung nên không kiểm bằng máy được;
ràng buộc duy nhất là ghi sổ.

### 8.2. `docs/experiments/README.md`

```markdown
| ID | Tên | Giả thuyết | Mức | Kết luận | Commit |
|---|---|---|---|---|---|
| EXP-004 | chunk-window | cửa sổ 8000 giảm cạnh mồ côi | A→B | ❌ bỏ — hại câu một bước | — |
| EXP-003 | alias-merge | chuẩn hoá tên tăng câu nhiều bước | B | ✅ giữ +6,2 | a1b2c3d |
```

Cột `Commit` trống nghĩa là **không giữ** — và đó là dấu hiệu tra được để biết code hiện
tại không chứa thay đổi này, phục vụ quy tắc chọn mốc ở 6.2.

### 8.3. `docs/experiments/EXP-NNN-<slug>.md`

```markdown
# EXP-004 — chunk-window

**Ngày:** 2026-08-16 · **Mức:** A → B · **Nhánh:** `exp/004-chunk-window`

**Giả thuyết:** cửa sổ 4000 làm đứt quan hệ ở biên; 8000 sẽ giảm tỉ lệ cạnh mồ côi.

**Thay đổi:** `document_loader.py` — `chunk_size` 4000 → 8000.

**Mức A** — `bench_chunk_model.py`, một file, model `gemma-4-31b-it`:

| Chỉ số | Trước | Sau | Δ | Đọc |
|---|---|---|---|---|
| quan hệ tìm được | 47 | 51 | +4 | ✅ |
| cạnh mồ côi | 12% | 9% | −3 | ✅ |

Mức A đẹp, nhưng thay đổi này sửa mặc định trong code chính nên bắt buộc xác nhận
bằng mức B (mục 7).

**Mức B** — `--gate 20260816-...-f808ce9.json 20260816-...-9d8e7f6.json`:

| Chỉ số | Trước | Sau | Δ | Biên | Đọc |
|---|---|---|---|---|---|
| một bước | 66,7% | 58,3% | −8,4 | 4,2 | ❌ hồi quy |
| nhiều bước | 41,7% | 43,1% | +1,4 | 3,5 | ⚠️ trong nhiễu |

**Phán quyết:** FAIL — bỏ, giữ 4000.

**Học được:** → [[chunk-lon-hai-tang-tra-loi]]
```

Sau khi ghi, file đóng băng. Muốn thử lại hướng đó thì mở thí nghiệm mới và tham chiếu
ngược về.

### 8.4. `docs/knowledge/<slug>.md`

Bài học tách khỏi thí nghiệm vì vòng đời khác nhau: thí nghiệm hỏng vẫn để lại bài học
đúng, và một bài học thường được nhiều thí nghiệm sau tham chiếu.

```markdown
# Chunk lớn giúp tầng trích xuất, hại tầng trả lời

Cửa sổ lớn hơn cho tầng trích xuất nhiều ngữ cảnh hơn nên nối được nhiều quan hệ hơn.
Nhưng cùng khối đó khi truy xuất sẽ lôi về nhiều văn bản không liên quan, làm loãng
prompt trả lời — câu hỏi một bước hỏng trước tiên.

**Áp dụng:** muốn giảm mất mát ở biên thì tăng phần chồng lấn, đừng tăng cửa sổ.
Và mọi thay đổi ở tầng chunk phải đo bằng mức B.

**Từ:** [[EXP-004-chunk-window]]
```

Viết văn xuôi ngắn có lý do, không phải gạch đầu dòng khô — người dùng đọc lại sau nhiều
tháng là người đọc chính, ngang với Claude.

### 8.5. ID xuyên suốt

Cùng một chuỗi `EXP-004-chunk-window` xuất hiện ở: nhánh git, trường `exp` trong file kết
quả, file sổ, dòng bảng, và commit message. Không có sợi chỉ này thì sáu tháng sau việc
đặt tên chẳng để làm gì.

`--exp` ghi hai trường vào JSON kết quả: `exp` (ID) và `baseline` (file mốc, mục 6.2).
Trường thứ hai làm chuỗi thí nghiệm hiện lên trong **dữ liệu** chứ không chỉ trong bảng
markdown — đọc ngược `baseline` là dựng lại được đúng đường đi của các thay đổi được giữ.

## 9. Nhánh chưa có mốc

`bench/results/` hiện rỗng. Skill phải xử lý tình huống này ở bước 6.2 chứ không giả định
mốc luôn tồn tại — nếu không, lần chạy đầu tiên sẽ tắc mà không biết làm gì tiếp.

Khi không tìm thấy mốc, skill dừng và đưa đúng các lệnh sau, không tự chạy (cần người
dùng bật Docker):

```bash
# 1. mốc sàn — không cần Neo4j
uv run python bench/run_bench.py --system no_retrieval

# 2. mốc thật của hệ hiện tại
uv run python bench/run_bench.py --system graphrag

# 3. (nên) đo biên nhiễu — chạy thêm hai lần rồi chốt
uv run python bench/run_bench.py --system graphrag
uv run python bench/run_bench.py --system graphrag
uv run python bench/run_bench.py --noise-band r1.json r2.json r3.json
```

Bước 3 có thể hoãn; hoãn thì gate dùng ngưỡng tạm 5,0 và nói rõ ở mỗi lần chạy.

Chi phí thật của thủ tục, để không ai hiểu nhầm là mỗi lần cải tiến phải đo hai lần:

| | Tốn gì |
|---|---|
| Một lần duy nhất, lúc đầu | mốc + ba lần đo nhiễu ≈ 1 giờ |
| Mỗi cải tiến sau đó | một lần đo ≈ 15 phút |

Vì "sau" của lần này là "trước" của lần sau.

## 10. Lộ trình

| | Việc | Phụ thuộc |
|---|---|---|
| **M1** | `docs/experiments/README.md` + `docs/knowledge/` (khung rỗng) | — |
| **M2** | tách `compare()` thành `diff()` + hàm in; thêm `--exp`, `--gate`, `--noise-band` | — |
| **M3** | `SKILL.md` | M1, M2 |
| **M4** | Chạy mốc + biên nhiễu (mục 9) | Docker bật |
| **M5** | Ghi ngược `sweep_tmp.py` / `bench_chunk_model.py` thành EXP-001, EXP-002 | M1 |

M5 vừa cứu lại kiến thức đang treo trên nhánh này, vừa là phép thử thật cho khung sổ
trước khi nó bị dùng rộng.

M2 làm được mà chưa cần Docker: kiểm bằng file JSON dựng tay theo đúng định dạng
`summarize()` đang sinh.

## 11. Giới hạn đã biết

| Giới hạn | Hệ quả | Giảm nhẹ |
|---|---|---|
| Skill chỉ chạy nếu `description` khớp | Người dùng gõ cách khác thì thủ tục bị bỏ qua lặng lẽ | Phủ rộng từ khoá; bổ sung khi gặp câu không kích hoạt |
| Gate chỉ phủ mức B | Thí nghiệm cục bộ vẫn dựa vào kỷ luật, không có cửa máy | Chấp nhận: mức A không có định dạng chung |
| Bộ đề 40 câu, chưa đủ tám nhóm | Gate chỉ thấy bốn nhóm; `citation`, `structured`… chưa đo được | Theo lộ trình G4–G6 của spec benchmark |
| Biên nhiễu đo một lần, không tự cập nhật | Đổi model hay hạ tầng thì biên cũ sai | Ghi `git` + `measured_at` vào `noise.json`; đo lại khi đổi model |
| Ngưỡng tạm 5,0 là số phỏng đoán | Có thể quá lỏng hoặc quá chặt | In cảnh báo mỗi lần dùng; thay bằng số đo ngay khi có |

## 12. Nguồn

- Bộ đo, năm tầng chỉ số, quy tắc "Δ phải lớn hơn biên nhiễu":
  [benchmark](2026-08-12-benchmark-design.md) §5.6, §8
- Cài đặt runner hiện có (`compare()`, `summarize()`): `bench/run_bench.py`
- Thí nghiệm ad-hoc làm bằng chứng cho mục 1:
  `services/ingest-service/sweep_tmp.py`, `bench_chunk_model.py` (chưa theo dõi bởi git)
