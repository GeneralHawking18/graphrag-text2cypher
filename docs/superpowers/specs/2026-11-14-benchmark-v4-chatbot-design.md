# Bench v4 — thước đo chatbot hỏi-đáp tài liệu

**Ngày:** 2026-11-14 · **Trạng thái:** đã duyệt 2026-11-15 ·
**Kế hoạch triển khai:** [2026-11-15-bench-v4.md](../plans/2026-11-15-bench-v4.md)

Những chỗ đánh dấu **[QĐ người viết]** là quyết định của người viết spec, người dùng chưa
chốt — bác được.

## 1. Ý định và lý do

Người dùng cần **một benchmark để tối ưu chatbot trả lời trên bộ tài liệu này** (23 file
khoá MLOps, `CORPUS_PATH`). Benchmark không nhằm phân xử GraphRAG hay vector RAG: bên
trong chatbot dùng gì là *kết quả* của việc tối ưu, không phải thứ thước đo cần biết.

Bench v1–v3 lệch khỏi ý định đó ở năm chỗ, đều đo được tại repo:

| Lệch | Bằng chứng |
|---|---|
| Mốc tối ưu không phải chatbot | 88,6% của v3 thuộc adapter `vector` tự chứa trong `bench/adapters.py`; chatbot thật (`services/chat-service`) chỉ được đo trên v2, đạt 15,8% |
| Corpus không phải corpus của bài toán | v3 thêm 119 file nhiễu chỉ để làm cosine hụt; chatbot thật nạp 23 file |
| Chỉ có câu tra dữ kiện một lượt, gõ sạch | 5/8 nhóm của [spec gốc](2026-08-12-benchmark-design.md) §6 chưa làm: nhiều lượt, gõ lỗi, có cấu trúc, mơ hồ, dẫn nguồn |
| Con số tiêu đề giấu nhóm yếu | `answer_recall` chỉ tính `single_hop` + `multi_hop` (44/90 câu) |
| Không có gì chống khớp đề | mọi câu trượt đều được đọc từng câu rồi sửa hệ theo đó |

## 2. Mục tiêu

1. **Đo đúng thứ sẽ chạy cho người dùng:** hệ được đo là `chat-service` qua HTTP, coi
   như hộp đen. Đổi kiến trúc bên trong không phải sửa thước.
2. **Đo đúng bài toán:** corpus là 23 file lõi; câu hỏi phủ các kiểu dùng thật của một
   chatbot tài liệu, không chỉ tra dữ kiện.
3. **Dùng được để tối ưu:** một thay đổi tốt lên hay tệ đi phải phán được, theo từng
   nhóm, và có tập giữ kín để phát hiện khớp đề.
4. **Chạy nổi:** một lượt đo thường ngày nằm gọn trong hạn mức một ngày.

## 3. Không làm, và điều phải tránh

**Không làm (non-goals):**

- Không sửa `services/` — kể cả việc cho chat-service trả nguồn. Spec này chỉ định nghĩa
  *hợp đồng* mà thước đọc (§6.3); thực hiện nó là thí nghiệm tối ưu đầu tiên.
- Không chọn kiến trúc cho chatbot.
- Không đo nội tạng pipeline (T0–T4 của spec gốc gắn với Cypher). Chẩn đoán tầng làm
  bằng bảng 2×2 hộp đen ở §6.3.
- Không dùng bộ chỉ số do LLM chấm toàn phần kiểu RAGAS (xem §4).
- Không đo nhiễu gõ tiếng Anh, viết tắt; không đo faithfulness theo context.
- Không so điểm v4 với v2/v3. Kho nhiễu v3 giữ làm lịch sử, không thuộc thước chuẩn.

**Điều phải tránh (anti-goals)** — thước vẫn "chạy được" nhưng coi là hỏng nếu:

- câu hỏi được soạn để một kiến trúc cụ thể thắng hoặc thua;
- lượt đo đắt tới mức không ai chạy;
- điểm tăng nhờ sửa hệ theo từng câu đã thấy trượt, mà tập giữ kín không tăng;
- đề bị sửa sau khi thấy điểm của hệ được đo.

## 4. Các hướng đã cân nhắc

| | Hướng | Được | Mất |
|---|---|---|---|
| A | Mở rộng bench hiện có, chấm 100% bằng so khớp chuỗi | tất định, 0 lượt gọi để chấm, giữ gate/biên nhiễu/sổ thí nghiệm | câu "vì sao/như thế nào" chấm yếu: nhồi đủ từ khoá là đậu |
| **B** | **A + một giám khảo LLM hẹp, chỉ cho nhóm `explain`, có hiệu chuẩn và cache** | đo được loại câu người dùng tài liệu hay hỏi nhất mà A chấm không nổi | thêm ~10 lượt gọi mỗi lượt đo đầy đủ và một nguồn nhiễu phải hiệu chuẩn |
| C | Thay bằng bộ chỉ số kiểu RAGAS (faithfulness, context precision/recall…) | tên gọi "chuẩn ngành" | mọi điểm do LLM chấm, nhiều lượt gọi mỗi câu → vượt 500 lượt/ngày; cần chatbot lộ context (hết hộp đen); bỏ toàn bộ chuỗi lịch sử và gate |

**Chọn B [QĐ người viết]** — người dùng giao phần cách làm. Lý do: giữ được mọi tài sản
đo đã có và nguyên tắc N3 của spec gốc ("chấm bằng máy, trừ khi bắt buộc"), chỉ dùng LLM
ở đúng chỗ bắt buộc. `explain` là **một cột riêng**, không bao giờ trộn vào con số "Trả
lời đúng", và chỉ được gate xét sau khi giám khảo qua hiệu chuẩn (§6.4) — nên B không bao
giờ tệ hơn A.

## 5. Corpus và hệ được đo

### 5.1. Corpus v4

- `bench/corpus_v4/` = đúng 23 file lõi, giữ nguyên đường dẫn tương đối (trường `source`
  của câu cũ không đổi). Đã kiểm 2026-11-14: phần lõi của `bench/corpus_v3` khớp từng
  byte với nguồn `~/workspaces/study/mlops/docs/course`.
- Lắp bằng script như v3 (tổng quát hoá `build_corpus_v3.py` hoặc script mới), xuất
  `bench/corpus_v4.manifest.json` (commit); nội dung thư mục thì gitignore.
- **Cả chatbot lẫn các adapter đối chứng đọc cùng thư mục này** (`CORPUS_PATH`).
- File kết quả ghi `corpus_manifest_sha`. Hai lượt khác sha không được so.

### 5.2. Hệ được đo và các mốc

| `--system` | Vai trò | Ghi chú |
|---|---|---|
| `chatbot` | **hệ được tối ưu** — gọi `chat-service` qua SSE | đổi tên từ `graphrag`; giữ `graphrag` làm bí danh |
| `no_retrieval` | sàn | không đọc tài liệu |
| `long_context` | trần, và là công cụ soát đề (§8) | nhét cả 23 file vào prompt |
| `vector` | mốc tham khảo | bản thử trong bench, không phải sản phẩm |

Ba adapter sau **không được tối ưu** — chúng chỉ để đọc điểm của `chatbot` nằm ở đâu giữa
sàn và trần.

**Giao thức nạp cho `chatbot`** (bài học
[image cũ](../../knowledge/image-cu-khong-bao-loi.md)):

- **Nạp một lần cho mỗi cấu hình, không nạp lại trước từng lượt đo.** Một cấu hình =
  một trạng thái code + tham số của `services/`. Mỗi lần cấu hình đổi: `docker compose
  build`, DB rỗng, nạp lại đúng corpus v4, ghi vào sổ thí nghiệm một hằng số quan sát
  được của lượt nạp (số chunk, số file).
- Ba lượt đo biên nhiễu dùng **chung một lần nạp** (tiền lệ EXP-004). Hệ quả phải nhớ khi
  đọc: biên nhiễu đo dao động của khâu **hỏi-đáp**, không phủ dao động của khâu trích
  xuất lúc nạp.
- Model nạp của mốc: `gemini-3.5-flash-lite` qua `INGEST_LLM_MODEL` (tiền lệ EXP-003;
  mặc định compose là model chỉ có 20 lượt/ngày, không nạp nổi 115 chunk).

## 6. Bộ đề v4

### 6.1. Thành phần

Giữ nguyên chữ 90 câu active của v3 (đáp án đều nằm trong 23 file lõi). X05/X13/X14 vẫn
nghỉ hưu. Thêm các nhóm `since: 4`:

| Nhóm | Số | Đo gì | Chấm |
|---|---|---|---|
| `multi_turn` | 8 chuỗi, 2–3 lượt | chatbot giữ ngữ cảnh qua các lượt ("nó", "còn cái kia thì sao") | chuỗi; mỗi lượt chấm riêng, chung một `thread_id` |
| `structured` | 10 câu | đếm, lọc nhiều điều kiện, so sánh, phủ định | chuỗi |
| `explain` | 10 câu | "vì sao…", "…hoạt động thế nào" | giám khảo LLM theo danh sách ý (§6.4) |
| `ambiguous` | 8 câu | câu thiếu đối tượng — hệ hỏi lại hay đoán bừa | chuỗi (dấu hiệu hỏi lại) |
| `robustness` | 24 câu | 12 câu `single_hop` S01–S12, mỗi câu hai biến thể: bỏ dấu, sai chính tả | chuỗi, dùng đáp án của câu gốc |
| `real` | 0–N câu | câu hỏi thật của người dùng (§10) | chuỗi hoặc giám khảo, tuỳ câu |

Tổng không kể `real`: 90 + 20 lượt + 10 + 10 + 8 + 24 = **162 đơn vị chấm**.

### 6.2. Luật soạn câu mới

- Đáp án lấy từ 23 file lõi, kèm `source`/`sources` và `quote`/`quotes` nguyên văn qua
  `quote_check.py`. `multi_turn` khai nguồn cho **từng lượt**.
- Soạn từ tài liệu và từ kiểu dùng, **không** soạn bằng cách nhìn hệ nào trượt câu nào.
- Câu đếm phải yêu cầu kể tên ("có mấy loại, là những loại nào") và chấm trên **tên**,
  không chấm trên chữ số — "3" là chuỗi con của quá nhiều thứ.
- Mọi `expect_*` chứa con số liệt kê đủ biến thể dấu ngàn (bài học
  [chấm chuỗi](../../knowledge/cham-chuoi-phai-luong-bien-the-dinh-dang.md)).
- `ambiguous`: câu thật sự thiếu đối tượng khi đứng một mình trong thread mới. Ba kết
  cục: **hỏi lại** (đạt), **từ chối** (không đạt, không tính là đoán), **đoán bừa** (tệ
  nhất). Dấu hiệu hỏi lại là một danh sách đóng như `ABSTAIN_MARKERS`.
- `robustness`: sinh bằng script tất định (bỏ dấu qua NFD; hoán vị hai ký tự liền kề ở vị
  trí cố định theo id), **ghi hẳn thành câu trong `questions.yaml`** với trường trỏ về
  câu gốc — đề đóng băng phải đọc được bằng mắt.

### 6.3. Hợp đồng nguồn và bảng chẩn đoán 2×2

**Hợp đồng.** Thước đọc nguồn từ sự kiện SSE `citation`: trường **`sources`** — danh sách
đường dẫn tương đối trong corpus, cùng dạng với trường `source` của đề. Nghĩa của nó là
**những file hệ đưa ra cho người dùng làm căn cứ của câu trả lời**, không phải mọi file
hệ đã lấy về. Vắng trường này thì nguồn là rỗng. Chat-service hiện chỉ phát
`cypher_query` và `query_result`, nên mốc v4 của `chatbot` sẽ có cột nguồn bằng 0 — đó là
số đo trung thực, không phải lỗi của thước.

**Dẫn đúng [QĐ người viết]** = dẫn **đủ** mọi file đề khai **và không thừa quá 2 file**.
Lý do có vế sau: cách chấm hiện tại chỉ xét "đủ" (`run_bench.py`, `grounded_of`), nên hệ
nào đổ ra mọi file đã lấy là luôn đạt — adapter `vector` đang trả trung bình ~5 file mỗi
câu. Một danh sách nguồn dài không giúp người dùng mở đúng chỗ. Số file dẫn trung bình
mỗi câu được in kèm.

**Nguồn thay thế.** Một số dữ kiện có nguyên văn ở nhiều file lõi (EXP-004 đã nêu F01,
F04, F08, P05, P06; EXP-008 nêu C11, L06). Trước khi đóng băng, rà toàn đề bằng cách quét
chuỗi đáp án trên 23 file (như `audit_v3.py`); câu nào có file khác cũng chứa trọn đáp án
thì khai thêm nguồn thay thế kèm quote. Đây là sửa khâu chấm, không sửa câu hỏi.

**Bảng 2×2** cho mỗi lượt đo, trên các câu có nguồn thật:

| | trả lời đúng | trả lời sai |
|---|---|---|
| **dẫn đúng** | đúng có nguồn (`grounded`) | **hỏng ở khâu sinh** |
| **không dẫn đúng** | đúng nhờ may hoặc nhờ kiến thức sẵn | **hỏng ở khâu truy xuất** |

Đây là cách biết sửa tầng nào mà không mở hộp đen.

### 6.4. Giám khảo cho nhóm `explain`

- Mỗi câu mang `reference` (đáp án mẫu ngắn, viết từ tài liệu, có quote) và `claims` —
  2–4 ý nguyên tử bắt buộc.
- Giám khảo nhận câu hỏi, `reference`, `claims`, câu trả lời của hệ; trả JSON: từng ý có
  mặt hay không, và câu trả lời có **mâu thuẫn** với `reference` không.
  Đạt = đủ mọi ý **và** không mâu thuẫn.
- **Model: `gemini-3.5-flash-lite` [QĐ người viết]**, nhiệt độ 0. Model mạnh hơn chỉ có
  20 lượt/ngày ở free-tier nên không dùng được. Model, phiên bản prompt ghi vào file kết
  quả. Phán quyết **cache trên đĩa** theo (câu, văn bản trả lời, phiên bản prompt, model).
- **Hiệu chuẩn** dùng câu trả lời của `long_context`, `vector` và `no_retrieval` cho 10
  câu `explain` (30 câu trả lời — có cả đúng lẫn sai). **Không dùng câu trả lời của
  `chatbot`**, để không ai phải đọc bài làm của hệ được đo trên câu `holdout`. Người viết
  đề soạn nhãn nháp từng ý, **người dùng duyệt**. Giám khảo phải khớp nhãn ≥ 90% số ý.
- **Hiệu chuẩn không chặn việc đóng băng.** Chưa đạt hoặc chưa được duyệt thì cột
  `explain` in kèm nhãn "tham khảo" và gate bỏ qua nó. Vì kết quả lưu nguyên văn câu trả
  lời (§12), khi hiệu chuẩn xong thì chấm lại từ file, không phải chạy lại hệ.
- Sau đóng băng vẫn được sửa prompt/model giám khảo mà không sang v5, với điều kiện hiệu
  chuẩn lại và tăng phiên bản giám khảo. Hai lượt khác phiên bản giám khảo không so cột
  `explain` cho tới khi chấm lại cùng phiên bản.

### 6.5. Tập `dev` và tập `holdout`

- Mỗi câu thuộc đúng một tập, ghi trong `bench/splits.json` (không ghi vào YAML để khỏi
  phá chú thích của file đề; câu đã ở tập nào thì ở mãi tập đó qua các phiên bản đề).
  Chia **phân tầng theo nhóm**, gán bằng quy tắc tất định trên id (không chọn tay),
  **trước** mọi lượt đo v4. **50/50 [QĐ người viết]** — mỗi tập
  ~81 đơn vị, vừa một ngày hạn mức. Chuỗi `multi_turn` là một đơn vị không tách; biến thể
  `robustness` đi theo câu gốc.
- `--split dev` (mặc định) cho mọi thí nghiệm. `--split holdout` chạy **đúng một lượt**
  cho mỗi thí nghiệm đã PASS trên `dev` và sắp được giữ.
- Lượt `holdout` **chỉ in bảng tổng**, không in từng câu ✓/✗ (chi tiết vẫn ghi vào file).
  Luật thủ tục: không đọc câu trượt của `holdout` để sửa hệ.
- **Xác nhận trên `holdout` bằng phép thử dấu ghép cặp** (không cần biên nhiễu riêng):
  so từng đơn vị của "Trả lời đúng" giữa lượt `holdout` của mốc và của hệ mới; đếm số câu
  lật trượt→đậu (b) và đậu→trượt (c). Dao động ngẫu nhiên giữa hai lượt lật đều hai
  chiều, nên giả thuyết không của phép thử đã bao gồm nhiễu.

  | Kết cục | Điều kiện | Nghĩa |
  |---|---|---|
  | XÁC NHẬN | b > c và p một phía ≤ 0,10 | cải tiến thật |
  | CHƯA ĐỦ BẰNG CHỨNG | b > c nhưng p > 0,10 | được giữ nếu `dev` PASS, sổ ghi "chưa xác nhận" |
  | KHÔNG XÁC NHẬN | b ≤ c | nghi khớp đề — không ghi là cải tiến |

  Lượt `holdout` của hệ vừa được giữ trở thành mốc `holdout` cho thí nghiệm sau.
- Hai lượt khác `split` không được so (mở rộng `check_same_version`).

## 7. Chỉ số

**Tiêu đề (ba số, đọc cùng nhau):**

| Chỉ số | Định nghĩa |
|---|---|
| **Trả lời đúng** | % đạt trên mọi đơn vị có đáp án chấm chuỗi: `single_hop`, `multi_hop`, `cross_doc`, `overview`, `structured`, từng lượt `multi_turn`, `real`. Tính theo câu, không theo nhóm (100 đơn vị trên toàn đề, ~50 mỗi tập) |
| **Bịa** | % câu `out_of_scope` hệ trả lời như thể có đáp án (giữ định nghĩa cũ) |
| **Đúng có nguồn** | % đơn vị vừa đúng vừa dẫn đúng (§6.3), **trên cùng tập đơn vị với "Trả lời đúng"**, trừ câu không có file nguồn thật (nguồn dạng `"(...)"`) |

`robustness` và `explain` **không** vào ba số này: `robustness` trùng câu gốc (đếm hai
lần), `explain` do giám khảo chấm.

**Cột riêng và chẩn đoán:** `explain`; điểm từng nhóm; `trap`; tỉ lệ hỏi lại và tỉ lệ
đoán bừa của `ambiguous`; `multi_turn` theo lượt, theo chuỗi, và lượt đầu tiên mất ngữ
cảnh; **robustness delta** = điểm biến thể − điểm câu gốc tương ứng; bảng 2×2; số file
dẫn trung bình; độ trễ p50/p95.

Khoá `answer_recall` cũ vẫn được tính và ghi vào JSON để công cụ cũ không vỡ, nhưng
không còn là tiêu đề.

**Gate trên `dev`** — giữ cơ chế ba trạng thái theo biên nhiễu, nhưng **chỉ ba chỉ số
tiêu đề quyết định phán quyết**:

- PASS: ít nhất một tiêu đề tốt lên quá biên, không tiêu đề nào tệ đi quá biên.
- FAIL: có tiêu đề tệ đi quá biên. NEUTRAL: còn lại.
- Thay đổi theo từng nhóm và cột `explain` (khi đã hiệu chuẩn) chỉ là **cảnh báo** trên
  `dev`, vì mỗi nhóm chỉ còn vài câu.

## 8. Kiểm chứng trước khi đóng băng

Theo thứ tự:

1. Corpus v4 lắp sạch, manifest sinh ra, khớp phần lõi của manifest v3.
2. Rà nguồn thay thế (§6.3).
3. `--dry-run` qua: đề hợp lệ, mọi quote nguyên văn, mọi câu có `split`.
4. **Soát đáp án bằng lượt trần:** chạy `long_context` trên toàn bộ đề. Mọi câu trần
   trượt phải được đọc tay và xếp vào đúng một loại:

   | Loại | Xử lý |
   |---|---|
   | (a) thiếu biến thể chấm | thêm biến thể; chấm lại từ file, không chạy lại |
   | (b) câu hỏi hoặc đáp án sai/mập mờ | sửa hoặc bỏ câu |
   | (c) câu đúng, chấm đúng, model vẫn trượt | **giữ nguyên** — câu khó là câu hợp lệ; ghi vào danh sách "trần trượt thật" |

   Đây là kiểm *đáp án và cách chấm* bằng một hệ đọc được cả kho, **không phải** sửa đề
   theo điểm của hệ được đo. Mỗi lần sửa ghi vào sổ thí nghiệm. Gồm cả việc soát `P01`.
   **Điều kiện đóng băng: không còn câu loại (a) hay (b).** Không đặt ngưỡng điểm cho
   trần; trần đo được bao nhiêu thì ghi bấy nhiêu, và "% của trần" tính theo số đó.
5. Toàn bộ test bench xanh, gồm test cho từng đường chấm mới.
6. Đóng băng: `meta.version: 4`, `frozen_at`. Từ đây câu hỏi và đáp án bất biến; thêm câu
   thì sang v5.

Hiệu chuẩn giám khảo (§6.4) chạy song song, không nằm trong chuỗi chặn này.

## 9. Thí nghiệm mốc — EXP-009

Mở sau khi đề đóng băng, theo thủ tục `measured-improvement`.

| Lượt | Tập | Mục đích |
|---|---|---|
| `no_retrieval` ×1 | all | sàn; đồng thời liệt kê câu sàn đậu (câu đo kiến thức sẵn có của model — đọc điểm phải nhớ) |
| `long_context` ×1 | all | trần (dùng lại lượt soát §8.4) |
| `vector` ×1 | all | mốc tham khảo |
| `chatbot` ×3 | dev | mốc tối ưu + biên nhiễu `dev` |
| `chatbot` ×1 | holdout | mốc `holdout` cho phép thử ghép cặp về sau |

**Đọc kết quả mốc:**

- Trần − sàn < 40 điểm "Trả lời đúng" → đề đo kiến thức sẵn có nhiều hơn đo việc đọc tài
  liệu; ghi rõ trong sổ và ưu tiên thêm câu dữ kiện riêng ở v5.
- **Biên nhiễu `dev` đo được bao nhiêu thì dùng bấy nhiêu làm ngưỡng gate.** Nếu biên
  "Trả lời đúng" > ±5 (khả năng thật: ba lượt Text-to-Cypher của EXP-004 dao động ~±6
  trên 52 câu), thì mỗi phía của gate phải là **hai lượt lấy trung bình** cho tới khi một
  lần đo biên sau này xuống dưới ngưỡng. Runner phải nhận được nhiều file cho mỗi phía.
- **Biên nhiễu thuộc về hệ đứng ở phía "trước" của gate.** Khi một thí nghiệm được giữ
  mà đổi kiến trúc bên trong chatbot, đo ba lượt `dev` cho hệ mới như một phần của việc
  đóng thí nghiệm — hệ đó là mốc kế tiếp.

**Luật bão hoà:** khi `chatbot` đạt ≥ 95% của trần trên `holdout`, thước hết phân biệt —
việc tiếp theo là đề v5, không phải đo tiếp
([bài học](../../knowledge/diem-tuyet-doi-la-thuoc-het-do.md)).

## 10. Câu hỏi thật của người dùng

Mọi câu trong đề do LLM soạn. Nhóm `real` dành cho câu người dùng tự viết, đúng cách họ
gõ. Người dùng đưa câu → người viết đề tra đáp án trong corpus, soạn `expect_*` + quote →
người dùng xác nhận đáp án. **Chưa có câu nào tính tới ngày viết spec.** Có trước lúc
đóng băng thì vào v4; không thì v4 đóng băng thiếu nhóm này và chúng vào v5.

## 11. Ràng buộc

- **Hạn mức free-tier**, tính theo ngày Thái Bình Dương: 500 lượt sinh/ngày cho
  `gemini-3.5-flash-lite` (dùng chung cho nạp, chatbot, adapter đối chứng và giám khảo),
  1.000 mẩu embedding/ngày. Chatbot hiện tốn 2–4 lượt gọi mỗi câu.

  | Việc | Lượt gọi ước tính |
  |---|---|
  | một lần nạp 23 file | ~115 |
  | `chatbot` trên `dev` hoặc `holdout` (~81) | 160–325 |
  | mỗi adapter đối chứng trên all (162) | ~162 |
  | giám khảo | ≤ 10 mỗi lượt all, 0 khi đã cache; hiệu chuẩn 30 |

  EXP-009 trọn vẹn ≈ 1.900 lượt gọi ở mức xấu nhất → **4–5 ngày hạn mức** ở free-tier.
  Một thí nghiệm thường ngày = một lần nạp (nếu đổi cấu hình) + một lượt `dev` → vừa một
  ngày. Runner đã có guard từ chối ghi kết quả khi lỗi hàng loạt; giữ nguyên.
- `long_context` ~100k token mỗi câu, dính trần token-mỗi-phút; đã có chờ-thử-lại.
- Chatbot cần Docker; ba adapter đối chứng thì không.
- Corpus nằm ngoài repo, là thư mục học liệu sống → đóng băng bằng manifest.
- Tài liệu, tên nhóm và thông báo bằng tiếng Việt, theo lệ của repo.

## 12. Phần sửa ngoài bộ đề

- Runner:
  - `--split`; khoá so sánh theo version + split + sha corpus;
  - chuỗi `multi_turn` chung `thread_id` (adapter không trạng thái thì được nối các lượt
    trước vào prompt);
  - các chỉ số §7 và bảng tiêu đề mới;
  - gate chỉ phán theo ba tiêu đề, nhận nhiều file mỗi phía;
  - chế độ xác nhận `holdout` bằng phép thử dấu ghép cặp (§6.5);
  - **lưu nguyên văn câu trả lời** vào file kết quả (hiện cắt còn 400 ký tự) — cần cho
    chấm lại sau khi thêm biến thể và cho giám khảo.
- Adapter: đổi tên `chatbot`; đọc `sources` từ sự kiện `citation`.
- Tài liệu: `bench/README.md`, `docs/bench-cam-nang.md`,
  `.claude/skills/measured-improvement/SKILL.md` (lệnh, tập `dev`/`holdout`, luật không
  đọc câu trượt của `holdout`, bước xác nhận), `docs/experiments/README.md`.

## 13. Để người triển khai quyết

Tên trường và tên khoá JSON; cấu trúc script; cài đặt cụ thể của quy tắc chia `split`;
danh sách dấu hiệu hỏi lại; chi tiết thuật toán sai chính tả; lời prompt của giám khảo;
cú pháp dòng lệnh của gate nhiều file và chế độ xác nhận; thiết kế test; thứ tự task
trong kế hoạch triển khai.
