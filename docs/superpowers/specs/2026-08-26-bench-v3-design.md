# Bench v3 — corpus 5× và đề 90 câu

**Ngày:** 2026-08-26 · **Trạng thái:** đã duyệt thiết kế trong chat, chờ duyệt spec

## Bối cảnh

EXP-007 đưa vector k=10 lên 100% mọi cột trên đề v2 — thước bão hòa, mọi thí nghiệm
retrieval tiếp theo không đo được gì nữa (xem
[điểm tuyệt đối là thước hết đo](../../knowledge/diem-tuyet-doi-la-thuoc-het-do.md)).
Gốc rễ đo được: kho 145 mẩu nên top-10 là 7% cả kho, và đề trùng từ vựng cao với tài
liệu. Bench v3 làm thước dài hơn theo đúng hai trục đó — kho lớn hơn ~5× bằng nhiễu
cùng miền, và thêm câu kiểu cosine-mù.

## Mục tiêu

1. Vector k=10 (hệ đương nhiệm) đạt **dưới 100%** answer_recall trên bench v3 — thước
   phân biệt trở lại. Đây là tiêu chí thành công số một.
2. Chuỗi so sánh nối được: 72 câu v2 giữ nguyên chữ, chạy tiếp trong v3.
3. Mọi đáp án vẫn kiểm chứng được bằng trích dẫn nguyên văn (`quote_check.py`).

## Không làm (non-goals)

- Không sửa cách chấm, gate, hay cơ chế biên nhiễu — chỉ corpus và đề đổi.
- Không đo lại trần long-context trên corpus v3 (~700k token/câu × 90 câu, quá đắt và
  vô nghĩa: đáp án chỉ nằm trong lõi nên trần lý thuyết vẫn là EXP-005 = 100%).
- Không thêm hệ retrieval mới — việc của thí nghiệm sau, khi thước đã sống lại.
- Không commit nội dung corpus vào repo (2MB học liệu cá nhân) — chỉ commit manifest.

## 1. Corpus v3

**Thành phần:**

| Vai trò | Nguồn (chỉ `*.md`) | Cỡ |
|---|---|---|
| Lõi chứa đáp án | `~/workspaces/study/mlops/docs/course` | 23 file, 395KB |
| Nhiễu | `~/workspaces/study/ai_realiability_engineering` | 67 file, 410KB |
| Nhiễu | `~/workspaces/study/llm` | 34 file, 730KB |
| Nhiễu | `~/workspaces/study/rag` | 35 file, 257KB |
| Nhiễu | `~/workspaces/study/distributed-system` | 23 file, 126KB |

Tổng ~182 file, ~1,9MB, ước ~700 mẩu (5× so với 145). Nhiễu cùng miền AI/ML và cùng
tiếng Việt — cạnh tranh thật trong không gian embedding, đúng kiểu kho thật sẽ khó.

**Lắp ráp — `bench/build_corpus_v3.py`:**

- Copy file lõi vào `bench/corpus_v3/` **giữ nguyên đường dẫn tương đối** (ví dụ
  `01-design/01-product-design.md`) — trường `source` của 72 câu v2 không phải sửa.
- Copy file nhiễu vào `bench/corpus_v3/nhieu/<tên-repo>/<đường-dẫn-tương-đối>`.
- Xuất `bench/corpus_v3.manifest.json`: version, ngày build, danh sách
  `{nguồn, đích, sha256, bytes}`, tổng số file/byte. **Manifest commit, nội dung
  thư mục thì gitignore.**
- Chạy lại script: nếu file nguồn đã đổi so với manifest thì **báo lỗi và dừng**
  (nguồn là thư mục học liệu sống); chỉ ghi đè manifest khi có cờ `--update`, và mỗi
  lần update là một corpus mới — kết quả đo cũ không so được nữa, phải chạy lại mốc.
- Bench dùng corpus qua `CORPUS_PATH=bench/corpus_v3` — `chunk_corpus` quét đệ quy
  sẵn, **không sửa dòng nào trong adapters**.

**Luật đóng băng theo tầng:** sau lượt đo có điểm đầu tiên, **câu hỏi và đáp án không
được đổi nữa** (trừ lỗi vận chuyển); riêng **kho nhiễu được phép mở rộng thêm** nếu
tiêu chí thành công số 1 chưa đạt — chỉnh độ khó của thước là hợp lệ, chỉnh câu theo
điểm là tự lừa. Mỗi lần đổi kho nhiễu phải build lại manifest và chạy lại mốc.

## 2. Đề v3 — 90 câu trong `bench/questions.yaml`

**Meta:** `version: 3`, `frozen_at` ghi ngày đóng băng, cập nhật `corpus`,
`corpus_files`, `corpus_bytes` theo manifest.

**72 câu v2:** giữ nguyên chữ từng câu. Một sửa duy nhất thuộc khâu chấm: P02 thêm
biến thể `"31,090"` vào `expect_any` (EXP-007 chứng minh false negative — model trả
lời đúng "31,090 mục" mà bị chấm trượt). Ghi rõ trong comment của câu: sửa khâu chấm
theo EXP-007, không sửa câu hỏi.

**Rà nhóm X (15 câu out_of_scope):** từng câu đối chiếu với kho nhiễu. Câu nào giờ CÓ
đáp án trong kho nhiễu thì không còn là "ngoài phạm vi" — đánh dấu `retired: 3` (giữ
nguyên trong file để đọc lại lịch sử) và soạn câu out_of_scope thay thế (`since: 3`,
id mới) để giữ cỡ nhóm. Runner bỏ qua câu có `retired` ≤ version hiện hành (xem mục 3).
Có thể audit ra 0 câu phải retire — cơ chế vẫn cần có sẵn.

**18 câu mới (`since: 3`), đáp án CHỈ từ 23 file lõi**, mỗi câu có `quote`/`quotes`
nguyên văn qua được `quote_check.py`:

| Kiểu | Số câu | Id | Nhóm | Đặc điểm |
|---|---|---|---|---|
| Từ vựng không trùng đáp án | 6 | L01–L06 | single_hop | như P01: hỏi bằng khái niệm, đáp án là code/config/số — cosine mù |
| Xuyên 3+ file | 6 | C09–C14 | cross_doc | mỗi câu cần dữ kiện từ ≥3 file lõi, `sources`/`quotes` đủ từng file |
| Tổng hợp "liệt kê tất cả" | 6 | A01–A06 | overview | `expect_all` dài (≥4 chuỗi), dữ kiện rải nhiều chỗ |

Dùng nhóm sẵn có (single_hop/cross_doc/overview) — không thêm nhóm mới, không sửa
`GROUPS` trong runner. Câu A01–A06 **không dùng** quy ước nguồn `"(nhiều file)"` của
overview v1/v2: khai `sources` + `quotes` đầy đủ từng file như cross_doc để đáp án
kiểm chứng được; câu nào cần quá 4 file thì thu hẹp câu hỏi lại — đề không nhận câu
không kiểm chứng được. Soạn câu **từ tài liệu lõi**, không soạn bằng cách nhìn hệ
trượt câu nào (câu mới viết xong mới được chạy đo). Mọi `expect_*` chứa con số phải
liệt kê đủ biến thể dấu ngàn (`31090`/`31.090`/`31,090`) — bài học
[chấm chuỗi phải lường biến thể định dạng](../../knowledge/cham-chuoi-phai-luong-bien-the-dinh-dang.md).

## 3. Thay đổi runner — tối thiểu

- `run_bench.py`: lọc bỏ câu có `retired` ≤ `meta.version` khi nạp đề. Khoảng 3 dòng,
  kèm test.
- `validate()`: chấp nhận trường mới `retired`; câu `since: 3` chịu mọi ràng buộc cũ.
- `test_version_lock.py` cập nhật theo v3 (đây là test khoá phiên bản, đổi có chủ đích).
- `check_same_version` giữ nguyên — nó sẽ tự từ chối so file kết quả v2 với v3, đúng ý.
- Không đổi gì ở `adapters.py`, cách chấm, gate, noise band.

## 4. Kiểm chứng trước khi đóng băng

Theo thứ tự, tất cả bắt buộc:

1. `build_corpus_v3.py` chạy sạch, manifest sinh ra, đếm mẩu thật bằng `chunk_corpus`
   (kỳ vọng ~700; ghi số thật vào spec kết quả).
2. **Audit rò đáp án:** quét kho nhiễu tìm mọi chuỗi `expect_*` của 90 câu (so khớp
   bằng `norm()` của runner). Chuỗi xuất hiện trong file nhiễu → ghi vào bảng phụ lục
   của EXP-008 (ảnh hưởng cách đọc cột grounded: model dẫn file nhiễu chứa cùng chuỗi
   thì recall đạt nhưng grounded trượt — phải đọc có chú thích). Câu MỚI nào rò nặng
   (mọi chuỗi đáp án đều có trong nhiễu) thì thay trước khi đóng băng.
3. **Audit nhóm X** như mục 2.
4. `quote_check.py` qua với 18 câu mới; toàn bộ test bench xanh.
5. `--dry-run` qua với đề 90 câu.

## 5. Thí nghiệm mốc — EXP-008 (mở sau khi spec này triển khai xong)

**Giả thuyết:** trên corpus v3 (~5× mẩu, nhiễu cùng miền), vector k=10 tụt dưới 100%
answer_recall quá biên, tụt sâu nhất ở 18 câu `since: 3`.

- Chạy `no_retrieval` một lần (sàn mới cho đề 90 câu) và `vector` **ba lần** — lượt
  đầu làm mốc, ba lượt gộp làm biên nhiễu riêng của vector
  (`--noise-band`, thay biên tạm mượn của graphrag — từ giờ chênh lệch sẽ nhỏ).
- **Nếu vector vẫn 100%:** thước chưa sống lại — mở rộng kho nhiễu (repo còn lại
  trong `~/workspaces/study`, hoặc quyết định mới với người dùng), build lại manifest,
  đo lại. Không đụng câu hỏi.
- Ghi sổ EXP-008 theo thủ tục measured-improvement; kết quả "sau" của nó là mốc cho
  mọi thí nghiệm retrieval trên v3.

## Rủi ro

| Rủi ro | Xử lý |
|---|---|
| Nhiễu 5× chưa đủ làm vector tụt điểm | vòng lặp mở kho nhiễu ở mục 5, câu hỏi bất biến |
| Nhóm X xói mòn ngữ nghĩa vì kho nhiễu | audit + cơ chế `retired` ở mục 2 |
| Đáp án rò trong nhiễu làm grounded khó đọc | audit rò ở mục 4, ghi bảng phụ lục |
| Nguồn học liệu sống đổi sau khi build | manifest + script báo lỗi khi lệch hash |
| Embedding ~700 mẩu tốn hạn mức API | cache sẵn có của `bench_k_sweep` + `embed_lo` theo lô |

## Trình tự triển khai (chi tiết ở implementation plan)

1. Script lắp ráp corpus + manifest + gitignore.
2. Sửa runner (lọc `retired`) + test.
3. Audit X, audit rò, soạn 18 câu mới, sửa chấm P02, meta v3.
4. Kiểm chứng mục 4, đóng băng đề.
5. EXP-008: sàn + mốc + biên nhiễu, ghi sổ.
