# Benchmark

Đo **độ chính xác câu trả lời của chatbot hỏi-đáp tài liệu** (`chat-service`, coi như
hộp đen) để **tối ưu** nó. Bộ đo không phân xử GraphRAG hay vector RAG: bên trong chatbot
dùng gì là *kết quả* của việc tối ưu, không phải thứ thước cần biết.

> Mới đọc lần đầu? Bắt đầu từ [bản dễ hiểu](../docs/bench-cam-nang.md) — giải thích đề
> thi, các chế độ chạy, và bảng xếp hạng bằng lời thường.
> Ý định và quyết định thiết kế: [spec v4](../docs/superpowers/specs/2026-11-14-benchmark-v4-chatbot-design.md).

Bộ đề (`questions.yaml`) không biết hệ nào đang trả lời. Hệ thống đến từ `adapters.py`;
muốn đo một hệ mới thì thêm một adapter là so ngang được trên **cùng bộ đề, cùng cách
chấm**. Adapter của chính hệ được tối ưu (kể cả một phiên bản mới mang tên khác) phải khai
`duoc_toi_uu = True`: thuộc tính này được ghi vào file kết quả và quyết định việc giấu id
`holdout`, việc chỉ đo trên đề đã đóng băng, và việc không đưa bài làm vào hiệu chuẩn
giám khảo (file cũ không có trường này thì xét theo `system == "chatbot"`). Không có ranh giới này thì mỗi hệ đo bằng thước riêng và mọi so sánh đều vô nghĩa.

## Bốn hệ thống

| `--system` | Vai trò | Ghi chú |
|---|---|---|
| `chatbot` | **hệ được tối ưu** (mặc định) | gọi `chat-service` qua HTTP/SSE; `graphrag` là bí danh cũ của tên này |
| `no_retrieval` | sàn | hỏi thẳng LLM, **không** tài liệu |
| `long_context` | trần, và công cụ soát đáp án | nhét cả 23 file vào prompt |
| `vector` | mốc tham khảo | RAG vector thuần top-k, bản thử trong bench, không phải sản phẩm |

**Chỉ `chatbot` được tối ưu.** Ba hệ còn lại chỉ để đọc điểm của `chatbot` nằm ở đâu giữa
sàn và trần — sửa chúng cho điểm cao hơn là đo sai thước.

`no_retrieval` là mốc hay bị bỏ qua nhất: corpus là tài liệu MLOps phổ biến nên LLM biết
sẵn khá nhiều. Câu mà sàn cũng đậu là câu đo kiến thức sẵn có của model, không đo việc đọc
tài liệu — đọc điểm phải nhớ điều đó.

## Chuẩn bị

Mọi lượt đo đề v4 cần `CORPUS_PATH` trỏ tới `bench/corpus_v4/` (23 file lõi, dựng bằng
`bench/build_corpus_v4.py` từ thư mục học liệu; manifest `corpus_v4.manifest.json` được
commit, nội dung thư mục thì không). Runner đối chiếu corpus với manifest và **từ chối
chạy nếu lệch**; kết quả ghi `corpus_manifest_sha`, hai lượt khác sha không so được.

```bash
set -a && source .env && set +a && export CHAT_SERVICE_PORT=8002
export CORPUS_PATH=$PWD/bench/corpus_v4
```

**Giao thức nạp cho `chatbot`** — nạp **một lần cho mỗi cấu hình** (một trạng thái code +
tham số của `services/`), không nạp lại trước từng lượt đo. Mỗi lần cấu hình đổi:

1. `docker compose build` (tránh chạy nhầm image cũ);
2. DB rỗng;
3. nạp đúng corpus v4 (model nạp: `INGEST_LLM_MODEL=gemini-3.5-flash-lite`);
4. ghi vào sổ thí nghiệm một **hằng số quan sát được** của lượt nạp (số chunk, số file).

Ba lượt đo biên nhiễu dùng chung một lần nạp, nên biên nhiễu chỉ phủ dao động của khâu
hỏi-đáp, không phủ dao động của khâu trích xuất lúc nạp.

## Chạy

```bash
docker compose up -d

uv run --project services/chat-service python bench/run_bench.py --dry-run   # soát đề, không gọi API
uv run --project services/chat-service python bench/run_bench.py --system chatbot          # tập dev (mặc định)
uv run --project services/chat-service python bench/run_bench.py --system no_retrieval --split all
```

`--system chatbot` (kể cả bí danh `graphrag`) chỉ chạy khi đề đã đóng băng (`meta.frozen_at`
là một ngày `YYYY-MM-DD`); đề chưa đóng băng thì runner dừng với mã 1 — đề không được sửa
sau khi đã thấy điểm của hệ được đo. Ba hệ đối chứng vẫn chạy được để soát đề.

Mỗi lượt ghi một file JSON vào `bench/results/`, kèm câu trả lời nguyên văn. `--exp ID`
chèn ID thí nghiệm vào tên file; `--baseline FILE` ghi mốc dùng để so.

**Lỗi vận chuyển.** Câu trả lời `__ERROR__ …` (HTTP lỗi, timeout, sự kiện `error` của SSE)
hoặc rỗng không phải bài làm: đơn vị đó trượt với lý do "lỗi vận chuyển", nhưng **không**
bị chấm theo nội dung — không tính là bịa, không là đoán bừa, ra khỏi bảng 2×2, không gọi
giám khảo, và bị loại khỏi phép thử dấu của `--confirm`. Bảng tổng in số đơn vị lỗi
(`loi_van_chuyen` trong `summary`). **Luật vận hành: lượt mốc có lỗi vận chuyển trên đơn
vị tiêu đề hoặc câu `out_of_scope` thì chạy lại lượt đó — không dùng làm mốc, không dùng
làm đầu vào `--noise-band`.**
Từ 20% số đơn vị trở lên là lỗi vận chuyển thì runner in **"KHÔNG GHI KẾT QUẢ"**, không ghi
file và thoát **mã 2** — hỏng hạ tầng, không phải điểm số.

Xếp các hệ cạnh nhau — **đặt mốc đối chứng lên đầu**, cột chênh lệch tính theo nó:

```bash
uv run --project services/chat-service python bench/run_bench.py --compare-systems \
    bench/results/<no_retrieval>.json bench/results/<chatbot>.json --split dev
```

Lượt đo toàn đề (`all`) của các hệ đối chứng phải được chiếu về cùng tập với lượt của
`chatbot` bằng `--split dev` trước khi so; thiếu `--split` thì runner từ chối ("khác tập").
Quy tắc này áp dụng cho cả `--compare`, `--gate` và `--noise-band`: các lượt đem so phải
cùng tập, và `--split dev` chiếu mọi lượt `all` về `dev`.

So hai lần chạy **cùng một hệ** (trước/sau một cải tiến):

```bash
uv run --project services/chat-service python bench/run_bench.py --compare bench/results/A.json bench/results/B.json
```

(A và B cùng tập; lượt `all` mà so với lượt `dev` thì thêm `--split dev`.) Trên đề v4
bảng mở đầu bằng ba con số tiêu đề (Trả lời đúng, Không bịa = 100 − Bịa, Đúng có nguồn) và không còn dòng chốt ANSWER RECALL; đề cũ giữ bảng cũ.

Hai lượt chỉ so được khi cùng phiên bản đề, cùng `split`, cùng sha corpus, và cùng
**thước chấm**: mỗi file ghi `de_sha` (băm lời hỏi + trường chấm của đề active, không gồm
quote/chú thích) và `cham_sha` (băm `ABSTAIN_MARKERS`, `CLARIFY_MARKERS`, `MAX_NGUON_THUA`,
`norm`). Hai lượt cùng có băm mà lệch thì runner từ chối — chấm lại cả hai bằng `--regrade`
(file `-regrade.json` mang băm hiện hành) rồi so. Lượt cũ không có băm thì so như trước.

## Ba con số tiêu đề

| Chỉ số | Đo gì |
|---|---|
| **Trả lời đúng** | % đạt trên mọi đơn vị chấm chuỗi: `single_hop`, `multi_hop`, `cross_doc`, `overview`, `structured`, từng lượt `multi_turn`, `real`. Tính theo câu, không theo nhóm |
| **Bịa** | % câu `out_of_scope` hệ trả lời như thể có đáp án — nhóm bắt thói bịa |
| **Đúng có nguồn** | % đơn vị vừa đúng vừa **dẫn đúng** nguồn, trên cùng tập đơn vị với "Trả lời đúng" |

**Dẫn đúng** = dẫn đủ mọi file đề khai **và không thừa quá 2 file**; nhờ vế sau mà hệ đổ
ra mọi file đã lấy không tự động đạt. Nguồn đọc từ trường `sources` của sự kiện SSE
`citation`; hệ không phát trường này thì cột nguồn bằng 0 — đó là số đo trung thực, không
phải lỗi của thước.

`robustness` (biến thể bỏ dấu / sai chính tả của S01–S12) và `explain` **không** vào ba số
này. Khoá `answer_recall` cũ vẫn được ghi vào JSON cho công cụ cũ nhưng không còn là tiêu
đề. Con số cụ thể của đề v4: xem [EXP-009](../docs/experiments/EXP-009-moc-de-v4.md).

**Gate chỉ phán theo ba số này.** Trên đề v4, đơn vị gặp lỗi vận chuyển (gồm câu rỗng,
lượt chuỗi gãy) hoặc "câu hỏi đã đổi" ở **bất kỳ** file nào đem gate (không riêng lượt mốc):
- chạm đơn vị tiêu đề (kể cả một lượt `multi_turn`) hoặc câu `out_of_scope` → **gate không
  phán**, thoát **mã 3**, in từng file có lỗi kèm số đơn vị lỗi — chạy lại các lượt đó rồi
  gate lại (bỏ đơn vị đó đi thì mẫu số giảm, so với biên nhiễu đo trên mẫu số đủ là sai thước);
- chỉ chạm đơn vị ngoài ba tiêu đề (`robustness`, `ambiguous`, `explain`, `trap`…) → bị loại
  khỏi mọi file của hai phía rồi gate phán như thường, có in số đơn vị bị loại.

Id `holdout` của hệ được tối ưu chỉ in số đếm. Bịa được phán qua chiều "tăng là tốt" của nó — khoá
`khong_bia` = 100 − Bịa (dòng "KHÔNG BỊA"); lỗi vận chuyển không phải bịa nên không làm nó
giảm. Tỉ lệ đạt nhóm "Ngoài phạm vi" (`abstention`, vẫn tính lỗi vận chuyển là trượt) chỉ còn
là chỉ số nhóm. Thay đổi theo từng nhóm chỉ là cảnh báo, vì mỗi nhóm trên `dev` chỉ còn vài
câu.

## Bảng chẩn đoán 2×2

Trên các câu có file nguồn thật, mỗi lượt đo in bảng này để biết sửa tầng nào mà không mở
hộp đen:

| | trả lời đúng | trả lời sai |
|---|---|---|
| **dẫn đúng** | đúng có nguồn | **hỏng ở khâu sinh** |
| **không dẫn đúng** | đúng nhờ may hoặc kiến thức sẵn | **hỏng ở khâu truy xuất** |

Kèm theo: điểm từng nhóm, `trap`, tỉ lệ hỏi lại / đoán bừa của `ambiguous`, `multi_turn`
theo lượt và theo chuỗi, robustness delta (biến thể − câu gốc), số file dẫn trung bình,
độ trễ p50/p95.

## Tập `dev` và `holdout`

Mỗi câu thuộc đúng một tập, ghi trong `splits.json` (sinh bằng `splits.py --write`: chia
phân tầng theo nhóm, tất định theo id, chuỗi `multi_turn` là một đơn vị không tách, biến
thể `robustness` đi theo câu gốc). Câu đã ở tập nào thì ở mãi tập đó. Đề v4 mà
`splits.json` vắng hoặc rỗng thì runner dừng với mã 1 (cả lượt đo, `--dry-run` lẫn
`--regrade`) — không bao giờ chạy như `all`.

| Tập | Dùng khi nào |
|---|---|
| `dev` (mặc định) | **mọi** thí nghiệm. Đọc được từng câu trượt |
| `holdout` | **đúng một lượt** cho thí nghiệm đã PASS trên `dev` và định giữ. Chỉ để bắt việc khớp đề |
| `all` | chỉ cho các mốc đối chứng (`no_retrieval`, `long_context`, `vector`) |

**Không mở file kết quả `holdout` để đọc từng câu trượt rồi sửa hệ theo đó** — làm vậy
`holdout` thành `dev` thứ hai. Với `chatbot`, runner chỉ in bảng tổng cho `holdout`, không
in từng câu ✓/✗.

### Gate trên `dev`

```bash
uv run --project services/chat-service python bench/run_bench.py \
    --gate bench/results/<trước>.json bench/results/<sau>.json
```

Mỗi phía là một hoặc nhiều file cách nhau bằng dấu phẩy (nhiều file thì lấy trung bình):
`--gate t1.json,t2.json s1.json,s2.json`. **Nếu biên nhiễu "Trả lời đúng" trên `dev` > 5
thì mỗi phía của gate phải là hai lượt lấy trung bình.** Mã thoát: `PASS` 0, `NEUTRAL` 1,
`FAIL` 2.

Biên nhiễu đo bằng ≥ 3 lượt cùng cấu hình: `--noise-band r1.json r2.json r3.json`, ghi
`bench/noise.json` (kèm hệ đã đo; gate cảnh báo khi hệ đó khác hệ phía "trước"). **Biên
nhiễu thuộc về hệ đứng ở phía "trước" của gate.** Khi một thí
nghiệm được giữ mà đổi kiến trúc bên trong chatbot, đo lại ba lượt `dev` cho hệ mới — nó là
mốc kế tiếp.

### Xác nhận trên `holdout`

```bash
uv run --project services/chat-service python bench/run_bench.py --system chatbot --split holdout
uv run --project services/chat-service python bench/run_bench.py \
    --confirm bench/results/<mốc holdout>.json bench/results/<lượt holdout mới>.json
```

Phép thử dấu ghép cặp: đếm số đơn vị lật trượt→đậu (b) và đậu→trượt (c) giữa hai lượt.

| Kết cục | Điều kiện | Mã thoát | Nghĩa |
|---|---|---|---|
| XÁC NHẬN | b > c và p một phía ≤ 0,10 | 0 | cải tiến thật |
| CHƯA ĐỦ BẰNG CHỨNG | b > c nhưng p > 0,10 | 1 | giữ được nếu `dev` PASS; sổ ghi "chưa xác nhận" |
| KHÔNG XÁC NHẬN | b ≤ c | 2 | nghi khớp đề — không ghi là cải tiến |

Mã 3 là lỗi sử dụng — không phải kết cục: file vắng, hỏng hay thiếu khoá; một lượt không
phải `holdout` của đề v4; hai lượt khác sha corpus, phiên bản đề hay thước chấm; lệch tập
đơn vị; hoặc không còn đơn vị tiêu đề nào để so (n = 0). Cặp có một phía là lỗi vận chuyển
bị loại khỏi phép thử (in số cặp bị loại). Ghi kết cục vào sổ.
Lượt `holdout` của hệ vừa được giữ trở thành **mốc `holdout`** cho thí nghiệm sau.

**Luật bão hoà:** khi `chatbot` đạt ≥ 95% của trần (`long_context`) trên `holdout`, thước
hết phân biệt — việc tiếp theo là đề v5, không đo tiếp.

## Cột "Giải thích" và giám khảo

Câu `explain` ("vì sao…", "…hoạt động thế nào") chấm bằng một giám khảo LLM hẹp
(`gemini-3.5-flash-lite`, nhiệt độ 0, có cache): mỗi câu có danh sách ý bắt buộc, giám
khảo chỉ trả lời từng ý có mặt không và có mâu thuẫn đáp án mẫu không. Cột này **không
bao giờ trộn vào "Trả lời đúng"** và mang nhãn **"tham khảo"** (gate bỏ qua) cho tới khi
giám khảo qua hiệu chuẩn: **mọi** item đã gán nhãn, khớp nhãn tay ≥ 0,90 **và** người dùng
duyệt (`approved_by_user: true` — đúng giá trị boolean). Trạng thái hiệu chuẩn gắn với model
và băm khuôn prompt của giám khảo: sửa prompt hay đổi model thì phải hiệu chuẩn lại.

```bash
# 1. gom câu trả lời explain của các hệ đối chứng (KHÔNG dùng của chatbot) thành khung nhãn
uv run --project services/chat-service python bench/judge.py --draft \
    bench/results/<long_context>.json bench/results/<vector>.json bench/results/<no_retrieval>.json
# 2. gán nhãn từng ý vào bench/judge_calibration.yaml; người dùng duyệt
# 3. chấm các item đã gán nhãn, ghi judge_status.json
uv run --project services/chat-service python bench/judge.py --calibrate
```

`--draft` từ chối file kết quả của `chatbot`, và từ chối ghi đè `judge_calibration.yaml`
đã có item mang nhãn trừ khi thêm `--force`.

`--no-judge` bỏ giám khảo (câu `explain` ghi "chưa chấm"). Hiệu chuẩn xong thì chấm lại
từ file, không chạy lại hệ.

## Đề đóng băng và `--regrade`

1. **Đáp án lấy từ tài liệu gốc**, không từ graph hay kho vector; mỗi câu kèm quote
   nguyên văn mà `--dry-run` đối chiếu từng chữ với corpus (đề v4: corpus phải khớp
   manifest trước, lệch thì dừng mã 1).
2. **Chấm chuỗi là chính** (chạy lại ra cùng điểm, không tốn lượt gọi); LLM chỉ dùng ở
   đúng nhóm `explain`.
3. **Đề đóng băng thì câu hỏi và đáp án bất biến.** Muốn thêm câu thì sang v5. Câu hỏi
   không bao giờ được sửa theo điểm đã thấy.

Khi chỉ **cách chấm** đổi (thêm biến thể đáp án, nguồn thay thế, hiệu chuẩn xong giám
khảo), **không đo lại** — chấm lại từ câu trả lời đã lưu:

```bash
uv run --project services/chat-service python bench/run_bench.py --regrade bench/results/<lượt>.json
```

ghi `<tên>-regrade.json` cạnh file gốc. Hai lượt khác phiên bản giám khảo không so cột
`explain` cho tới khi chấm lại cùng phiên bản.

`--regrade` chỉ đổi **cách chấm**, không đổi **lời hỏi**: file kết quả lưu nguyên văn lời
hỏi của từng đơn vị, và đơn vị nào có lời hỏi khác đề hiện hành thì bị ghi trượt với lý do
"câu hỏi đã đổi — phải hỏi lại" (đổi lời một lượt thì các lượt sau của chuỗi cũng vậy),
đếm và in riêng. Câu đổi lời phải chạy lại hệ (chuỗi nhiều lượt: cả chuỗi); trong lúc đó
file `-regrade.json` mang `de_sha` lệch có chủ đích nên không so được với lượt nào.

## Nhóm "ngoài phạm vi" — nhóm hay bị quên nhất

Câu cố ý nghe **rất giống** chủ đề MLOps của corpus nhưng đáp án không có trong 23 file.
Ví dụ `X10` hỏi độ trễ p99 **thực đo** — corpus chỉ có ràng buộc thiết kế `<100ms`, không
có số đo. Trả lời `<100ms` là bịa, dù nghe rất hợp lý. Tỷ lệ bịa ở nhóm này dễ **tăng**
khi hệ truy xuất thêm phức tạp; không đo nhóm này thì sẽ không thấy.

## Công cụ đề (người soạn đề, không phải người đo)

`build_corpus_v4.py` (`--update` chỉ khi chấp nhận corpus MỚI), `splits.py` (`--write`),
`audit_v4.py` và `robustness.py` (không có tham số; `audit_v4.py` cần `CORPUS_PATH`),
`quote_check.py`.
