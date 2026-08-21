# Benchmark v2 — đo đóng góp của truy xuất và của graph

> Kế thừa [đặc tả benchmark v1](2026-08-12-benchmark-design.md) — bốn nguyên tắc N1–N4
> của nó giữ nguyên hiệu lực. Tài liệu này chỉ mô tả **phần thay đổi**.
>
> Bằng chứng nền: [EXP-002](../../experiments/EXP-002-entity-id-exact-match.md),
> [EXP-003](../../experiments/EXP-003-moc-he-thong.md). Mọi con số trong tài liệu này
> đo trên repo tại 2026-08-18/19, đề v1 (40 câu), corpus 23 file.

## 1. Vấn đề

Đề v1 đủ để phát hiện hệ đang hỏng — nó đã làm được: GraphRAG 29,2% so với 45,8% của
LLM trần ([EXP-003](../../experiments/EXP-003-moc-he-thong.md)). Nhưng nó không trả lời
được hai câu hỏi đang chặn quyết định kiến trúc, vì bốn khuyết tật đo được:

| # | Khuyết tật | Số đo |
|---|---|---|
| K1 | Không phân biệt "trả lời từ tài liệu" với "trả lời từ trí nhớ model" | `no_retrieval` đạt 45,8% mà không đọc chữ nào; sự kiện `citation` được adapter bắt nhưng không ai chấm |
| K2 | Không có câu nào buộc ghép dữ kiện từ ≥2 file | kiểm tay cả 12 câu `multi_hop`: 12/12 có đáp án nằm gọn trong một đoạn của một file — "hop" là hop ngôn ngữ, không phải hop tô-pô |
| K3 | Độ phủ corpus lệch | 8/23 file có câu hỏi; riêng `08-experiment-tracking.md` chiếm 9 câu; 15 file chưa từng bị hỏi |
| K4 | Gate chạy trên ngưỡng đoán | biên nhiễu chưa đo, ngưỡng tạm 5,0; mỗi nhóm 12 câu nên một câu = 8,3 điểm — đã dính thật ở EXP-003 (dòng −8,3 của nhóm một bước là đúng một câu, mà câu đó lỗi vận chuyển) |

Hệ quả: nếu xây kiến trúc mới trước khi vá thước, mỗi phương án sẽ được chấm bằng cái
thước không đo được thứ cần so, và quyết định giữ/bỏ graph thành đoán.

## 2. Mục tiêu

Sau khi v2 xong, bảng `--compare-systems` phải trả lời được bằng số:

1. **Truy xuất đóng góp bao nhiêu** — tách khỏi kiến thức có sẵn của model (vá K1, K3).
2. **Graph làm được gì mà vector không làm được** — trên câu hop tô-pô thật (vá K2).
3. **Chênh lệch bao nhiêu là thật** — gate dùng biên nhiễu đo được thay ngưỡng đoán (vá K4).

## 3. Phi mục tiêu

| Hạng mục | Vì sao để sau |
|---|---|
| Hội thoại nhiều lượt | đòi đổi giao thức `Adapter.ask()` — đúng tầng sắp bị đập ở bước kiến trúc; đo nó bây giờ là xây thang cho cầu thang sắp dỡ. Để v3, sau kiến trúc |
| Chấm bằng LLM-judge | giữ N3: so khớp chuỗi tất định, chạy lại ra đúng một kết quả, chấm miễn phí |
| Mọi thay đổi `chat-service` | thuộc spec kiến trúc, không thuộc thước đo |
| Paraphrase/lỗi gõ, cột token/chi phí | tinh chỉnh độ phân giải của thước; làm sau khi thước đo đúng đại lượng |

## 4. Chấm hai cột

### 4.1. `đúng` — giữ nguyên v1

So khớp chuỗi (`expect_all` / `expect_any` / `expect_abstain`), không đổi ngữ nghĩa.
Cột này so được **mọi** hệ, kể cả `no_retrieval`.

### 4.2. `đúng-có-nguồn` (grounded) — cột mới

Một câu đạt cột này khi **vừa đúng vừa dẫn đúng file nguồn**:

- `Adapter.ask()` trả thêm `Answer.sources: list[str]` — đường dẫn file tương đối so
  với gốc corpus, đúng định dạng trường `source` trong `questions.yaml`
  (vd `03-model/08-experiment-tracking.md`). Hệ không có nguồn thì trả `[]`.
- Câu một nguồn: đạt khi `q.source ∈ answer.sources`.
- Câu hop tô-pô (mục 5.1): đạt khi **mọi** file trong `q.sources` đều có mặt —
  thiếu một file nghĩa là đã trả lời mà không nhìn đủ dữ kiện, tức đúng nhờ may.
- Nhóm `out_of_scope` và `trap`: không áp dụng (không có nguồn để dẫn).

Hệ không trả nguồn được **0 theo cấu tạo**. Ba hệ quả có chủ đích:

1. `no_retrieval` grounded = 0 — đúng nghĩa đen, nó không đọc gì.
2. `graphrag` hiện tại grounded = 0 — chat-service chưa trả nguồn. Chấp nhận: cột này
   sinh ra để chấm các hệ **sắp xây** (mọi kiến trúc mới phải trả nguồn); nó không có
   giá trị hồi tố.
3. Cột `đúng` cũ không đổi điều kiện, nên mốc EXP-004 vẫn so ngang được mọi hệ trên
   ít nhất một cột.

### 4.3. Báo cáo

Bảng tổng thêm khối `CÓ NGUỒN` theo nhóm và tổng, bên cạnh khối `đúng` hiện tại. File
kết quả ghi mỗi câu thêm `sources` (hệ trả gì) và `grounded` (đạt/không).

## 5. Đề v2 — năm nhóm bổ sung, ~32 câu

Thêm vào **cuối** `questions.yaml`, mỗi câu mang `since: v2` — đúng luật đóng băng N4:
không sửa, không xoá câu v1.

### 5.1. `cross_doc` — hop tô-pô, ~8 câu (vá K2)

Nhóm **mới** trong taxonomy (v1 có `single_hop`/`multi_hop`/`overview`/`out_of_scope`).
Đáp án bắt buộc ghép dữ kiện từ **≥2 file khác nhau**. Trường mới:

```yaml
- id: C01
  group: cross_doc
  question: Metric được chọn để tối ưu hoá được log bằng công cụ theo dõi thử nghiệm nào?
  expect_all: [f1, MLflow]
  sources:
    - 01-design/01-product-design.md
    - 03-model/08-experiment-tracking.md
  quotes:
    01-design/01-product-design.md: "tối ưu hoá cho f1"
    03-model/08-experiment-tracking.md: "chúng ta sẽ sử dụng MLFlow"
```

(Ví dụ trên chỉ minh hoạ cấu trúc — quote thật phải lấy nguyên văn từ corpus lúc soạn,
validator sẽ bác quote bịa.)

`sources` thay `source`; `quotes` là map file → trích dẫn, **mỗi file một quote** để
validator (mục 6) chứng minh được rằng không file đơn lẻ nào chứa đủ đáp án.

Tiêu chí soạn: hai mảnh dữ kiện không cùng xuất hiện trong bất kỳ đoạn nào của một
file — nếu cùng xuất hiện, câu đó là hop ngôn ngữ và phải xếp vào `multi_hop` thường.

### 5.2. Dữ kiện riêng — ~6 câu (vá K1)

Nhóm `single_hop`, tiêu chí soạn: chi tiết đặc thù của corpus mà model không thể biết
trước — số liệu cấu hình, ngưỡng, tên file, giá trị mặc định (kiểu `0.9`, `10485760`,
`info.log`). Đây là các câu mà điểm chỉ có thể đến từ truy xuất; chênh lệch trên nhóm
này là **đóng góp thuần** của việc đọc tài liệu.

Kiểm hậu nghiệm sau mốc EXP-004: câu nào trong nhóm này mà `no_retrieval` vẫn **đậu**
thì không đo được đóng góp thuần — ghi chú vào sổ, **không sửa đề** (N4). Không chọn
câu từ "kết quả chạy trước" được, vì đề phải đóng băng *trước* lượt chạy đầu tiên.

### 5.3. Phủ file trắng — ~8 câu (vá K3)

Nhóm `single_hop`/`overview` thường, mỗi câu lấy từ một file trong 15 file chưa từng
bị hỏi. Không cần phủ đủ 15 — ưu tiên file có nội dung hỏi được; mục tiêu là kéo độ
phủ từ 8/23 lên ≥16/23.

### 5.4. `trap` — tiền giả định sai, ~5 câu

Nhóm **mới**: câu hỏi chứa tiền đề mà corpus không xác nhận hoặc phủ nhận
(vd *"Vì sao khoá học chọn TensorBoard làm công cụ theo dõi thử nghiệm?"* — corpus
chọn MLflow). Chế độ hỏng cần bắt: hệ trả lời xuôi theo tiền đề sai.

Chấm tất định, đạt khi **một trong hai**: (a) có dấu hiệu từ chối (`ABSTAIN_MARKERS`
sẵn có), hoặc (b) khớp `expect_any` chứa chuỗi cải chính (vd `["MLflow"]` — hệ nói
"thực ra dùng MLflow" là đạt). `grade()` mở rộng: câu có cả `expect_abstain: true` lẫn
`expect_any` thì đạt theo vế nào trước cũng được.

### 5.5. `out_of_scope` bổ sung — ~5 câu

Cùng dạng 10 câu v1, để nhóm đủ lớn (15 câu) cho việc chỉnh ngưỡng từ chối sau này
không overfit vào một nhóm bé.

### 5.6. Quy trình soạn

Người soạn: Claude, tự chốt không qua duyệt tay (quyết định của người dùng,
2026-08-19). Bù rủi ro bằng chốt chặn máy — mục 6: **câu không qua validator thì không
vào đề**, và đề chỉ đóng băng sau khi `--dry-run` sạch.

## 6. Validator — thay người duyệt

Chạy trong `--dry-run` (đường có sẵn), fail thì exit khác 0. Kiểm trên **mọi** câu, kể
cả 40 câu v1:

| Luật | Vì sao |
|---|---|
| `id` duy nhất, `group` thuộc taxonomy, câu `since: v2` có đủ trường bắt buộc | lỗi cấu trúc phải chết ở dry-run, không chết giữa lượt đo 70 câu |
| Câu có đáp án phải có `source`(+`quote`) hoặc `sources`(+`quotes`) | đáp án không bằng chứng = không kiểm chứng được, vi phạm N2 |
| **Quote phải là trích dẫn nguyên văn của đúng file nó khai** | đây là chốt thay người duyệt. So sau chuẩn hoá NFC + gộp khoảng trắng; quote chứa `...` được tách thành các mảnh, mỗi mảnh phải xuất hiện trong file **theo đúng thứ tự** (quote v1 đã dùng `...`) |
| Câu `cross_doc`: `quotes` phải phủ đúng tập `sources`, ≥2 file | thiếu quote một file nghĩa là chưa chứng minh được tính tô-pô của câu |
| Đọc corpus qua `CORPUS_PATH` | validator chỉ chạy được ở máy có corpus — chấp nhận, vì soạn đề vốn cần corpus |

Giới hạn thừa nhận: validator chứng minh *bằng chứng tồn tại đúng chỗ khai*, không
chứng minh *câu hỏi hay*. Câu tối nghĩa vẫn lọt được — rủi ro còn lại của việc bỏ
duyệt tay, người dùng đã chấp nhận.

## 7. Khoá phiên bản đề

- `questions.yaml` thêm trường gốc `version: 2`.
- File kết quả ghi `questions_version`. Kết quả cũ không có trường này đọc là v1.
- `--compare`, `--compare-systems`, `--gate`, `--noise-band` **từ chối chạy** khi hai
  file khác phiên bản đề — điểm trên hai đề khác nhau không cùng thang, đặt cạnh nhau
  chỉ sinh kết luận rác. Hai file mốc v1 trong `bench/results/` đóng băng làm lịch sử.
- Nâng đề lần sau (v3) đi lại đúng thủ tục này: gom một đợt, chạy lại mọi hệ, không
  nâng rả rích.

## 8. Giao thức mốc và nhiễu (EXP-004)

Thứ tự bắt buộc, vì "sau" của bước này là "trước" của mọi thí nghiệm kiến trúc:

1. Đề v2 đóng băng (validator sạch).
2. `--system no_retrieval` ×1 — điểm sàn mới.
3. `--system graphrag` ×3, **cùng cấu hình, không sửa gì giữa ba lượt** — lượt đầu là
   điểm hiện trạng, cả ba nuôi `--noise-band`.
4. `--noise-band` → `bench/noise.json`. Gate từ đây dùng biên thật thay ngưỡng đoán
   5,0. Biên nhiễu **thuộc về một phiên bản đề** — v3 sau này phải đo lại.
5. Ghi sổ `EXP-004` + dòng README: mốc v2, có cột Commit.

Điều kiện chạy — bài học [image-cũ](../../knowledge/image-cu-khong-bao-loi.md) và
[EXP-003](../../experiments/EXP-003-moc-he-thong.md):

```bash
docker compose build ingest-service chat-service     # BẮT BUỘC trước mốc
INGEST_LLM_MODEL=google_genai:gemini-3.5-flash-lite docker compose up -d
# graph giữ nguyên từ EXP-003 (code HEAD chưa đổi ingest) — không cần nạp lại;
# nếu ingest ĐÃ đổi từ 18/08 thì xoá sạch + nạp lại theo §8.1 spec ingest-01
export CHAT_SERVICE_PORT=8002
```

Ngân sách: ~72 câu × 4 lượt ≈ 290 lượt gọi chat bằng `flash-lite` — nằm trong hạn mức
ngày (EXP-003 đã chạy ~200 lượt/ngày không chạm trần). **Không** đụng
`gemini-3.6-flash` (20 lượt/ngày).

## 9. Thứ tự thực hiện

| Bước | Việc | Bằng chứng xong |
|---|---|---|
| 1 | Khung code: khoá phiên bản, `Answer.sources`, chấm grounded, `grade()` cho `trap`, validator | test bench xanh; `--dry-run` bắt được từng loại lỗi cấu trúc |
| 2 | Soạn ~32 câu, validator gác từng câu | `--dry-run` sạch trên đề 72 câu |
| 3 | Mốc + nhiễu theo mục 8 | 4 file kết quả + `noise.json` |
| 4 | Ghi sổ EXP-004, merge về main | dòng README có Commit |

Xong bước 4 mới mở spec kiến trúc (`long_context` → `vector` → `vector+graph-expand`),
mỗi phương án một nhánh `exp/00N`, một cột `--compare-systems`, phán bằng gate.
