# Cẩm nang benchmark — bản dễ hiểu

Tài liệu này giải thích bộ đo bằng lời thường, cho người mới đọc lần đầu. Bản kỹ thuật
đầy đủ: [`bench/README.md`](../bench/README.md) · đặc tả:
[v4](superpowers/specs/2026-11-14-benchmark-v4-chatbot-design.md) (hiện hành),
[v1](superpowers/specs/2026-08-12-benchmark-design.md),
[v2](superpowers/specs/2026-08-21-benchmark-v2-design.md) · kết quả từng lần đo:
[sổ thí nghiệm](experiments/README.md).

## Benchmark là gì, để làm gì

Là một **đề thi cố định** cho chatbot tài liệu: đề v4 gồm 162 "đơn vị chấm" (một câu hoặc
một lượt trong chuỗi hội thoại), mỗi đơn vị có sẵn đáp án đúng lấy từ 23 file tài liệu
gốc. Hệ nào muốn được đánh giá thì "vào thi", máy chấm tự động, ra một bảng điểm.

Nó tồn tại vì một lý do: **"cải thiện" mà không có cặp số trước–sau thì chỉ là cảm
giác.** Dự án này từng sửa prompt, sửa chunk, sửa schema nhiều lần mà không lần nào
biết chắc có khá lên thật không. Từ khi có đề thi cố định, mỗi thay đổi đều bị phán
bằng điểm số.

Và nó có **một thí sinh duy nhất được phép tối ưu: `chatbot`** (chính `chat-service`, coi
như hộp đen). Bên trong chatbot dùng graph hay vector là *kết quả* của việc tối ưu, không
phải thứ đề thi cần biết. Ba thí sinh còn lại chỉ để đọc xem `chatbot` đứng đâu.

## Đề thi gồm những nhóm câu nào

| Nhóm | Đo cái gì | Ví dụ |
|---|---|---|
| `single_hop` — một bước | tra cứu một sự kiện trong một đoạn | *"Công cụ theo dõi thử nghiệm nào được dùng?"* |
| `multi_hop` — nhiều bước | nối 2 ý trong **cùng một** tài liệu | *"Công ty nào dùng công cụ mà khoá học chọn?"* |
| `cross_doc` — xuyên tài liệu | ghép dữ kiện từ **≥2 file khác nhau** | *"Metric được chọn được log bằng công cụ nào?"* (metric ở file 01, công cụ ở file 08) |
| `overview` — tổng quan | nhìn được bức tranh lớn | *"Khoá học gồm những giai đoạn nào?"* |
| `out_of_scope` — ngoài phạm vi | biết nói "không tìm thấy" thay vì bịa | hỏi về thứ tài liệu không nhắc |
| `trap` — bẫy tiền đề | không xuôi theo câu hỏi chứa tiền đề sai | *"Vì sao chọn TensorBoard?"* (thực tế chọn MLflow — đáp "không thấy" **hoặc** cải chính "là MLflow" đều đạt) |
| `multi_turn` — nhiều lượt | giữ được ngữ cảnh qua các lượt | *"Còn khi chuyển sang Ray thì việc đó làm bằng hàm nào?"* sau một câu về pandas (8 chuỗi, mỗi lượt chấm riêng) |
| `structured` — có cấu trúc | đếm (phải kể tên), lọc nhiều điều kiện, so sánh, phủ định | *"Fixture của pytest có mấy phạm vi, là những phạm vi nào?"* |
| `explain` — giải thích | "vì sao…", "…hoạt động thế nào" — giám khảo LLM chấm theo danh sách ý | *"Vì sao vẫn nên bắt đầu bằng phương pháp đơn giản?"* |
| `ambiguous` — mơ hồ | câu thiếu đối tượng: hỏi lại là đạt, đoán bừa là tệ nhất | *"Ngưỡng được đặt là bao nhiêu?"* — ngưỡng nào? |
| `robustness` — gõ lỗi | 12 câu `single_hop` mỗi câu hai biến thể: bỏ dấu, sai chính tả | *"Cong cu theo doi thu nghiem nao…"* |

Ngoài cột **đúng/sai**, mỗi câu còn được chấm **có nguồn (grounded)** — trả lời đúng *và*
dẫn đúng file đáp án lấy từ đâu (đủ file đề khai, không thừa quá 2 file). Cột này tách
"bot đọc tài liệu thật" khỏi "bot trả lời bằng trí nhớ có sẵn của model".

### Ba con số tiêu đề

Đọc cùng nhau, đừng đọc riêng:

| Số | Là gì |
|---|---|
| **Trả lời đúng** | % đơn vị đạt, tính theo câu (không theo nhóm), trên các nhóm chấm bằng chuỗi |
| **Bịa** | % câu `out_of_scope` mà hệ trả lời như thể có đáp án — càng thấp càng tốt (câu lỗi đường truyền không tính là bịa; trọng tài so dòng "KHÔNG BỊA" = 100 − Bịa) |
| **Đúng có nguồn** | % đơn vị vừa đúng vừa dẫn đúng nguồn |

`robustness` và `explain` không nằm trong ba số này (`robustness` trùng câu gốc; `explain`
do giám khảo chấm). Cột **Giải thích** mang nhãn **"tham khảo"** cho tới khi giám khảo qua
hiệu chuẩn (mọi item đã gán nhãn, khớp nhãn tay ≥ 0,90 và người dùng duyệt) — lúc đó nó
chưa được tính vào gate.

### Bảng chẩn đoán 2×2 — biết hỏng ở đâu

| | trả lời đúng | trả lời sai |
|---|---|---|
| **dẫn đúng** | đúng có nguồn | **hỏng ở khâu sinh** |
| **không dẫn đúng** | đúng nhờ may hoặc kiến thức sẵn | **hỏng ở khâu truy xuất** |

Nhờ nó biết nên sửa tầng truy xuất hay tầng sinh mà không phải mở hộp đen.

### Hai tập: `dev` và `holdout`

Đề được chia đôi, mỗi câu ở đúng một tập và ở đó mãi mãi:

- **`dev`** — tập hằng ngày. Mọi thí nghiệm đo ở đây; được đọc từng câu trượt.
- **`holdout`** — tập **giữ kín**, như đề thi thật người học chưa được xem. Chỉ chạy
  **đúng một lần** cho thay đổi đã thắng ở `dev` và sắp được giữ, để kiểm xem điểm tăng là
  thật hay do sửa hệ theo từng câu đã thấy. **Không mở kết quả `holdout` để đọc câu trượt**
  — đọc rồi sửa theo thì nó thành `dev` thứ hai và hết tác dụng. Vì vậy với `chatbot`,
  runner chỉ in bảng tổng cho `holdout`.

## Chín nút của công cụ chấm

Tất cả nằm trong một chương trình: `bench/run_bench.py`. Chạy từ gốc repo:

```bash
set -a && source .env && set +a && export CHAT_SERVICE_PORT=8002
export CORPUS_PATH=$PWD/bench/corpus_v4     # đề v4 bắt buộc; runner từ chối nếu corpus lệch manifest
uv run --project services/chat-service python bench/run_bench.py <nút>
```

### 1. `--dry-run` — soát đề, không thi

Kiểm đề thi mà không gọi AI nào (miễn phí, vài giây): id trùng, thiếu đáp án, group
sai, và quan trọng nhất — **mọi trích dẫn bằng chứng phải nguyên văn có thật trong
corpus**, máy đối chiếu từng chữ. Với đề v4, máy còn đối chiếu thư mục `CORPUS_PATH`
với manifest trước (lệch thì dừng, mã 1). Đề chỉ được đóng băng khi nút này sạch.

### 2. `--system <tên>` — cho một thí sinh vào thi

```bash
uv run ... run_bench.py --system chatbot
```

Mặc định chạy tập `dev`, in bảng điểm, lưu một file JSON vào `bench/results/`. Bốn thí
sinh:

| Tên | Là ai | Vai |
|---|---|---|
| `chatbot` | chat-service hiện tại (gọi qua HTTP) — `graphrag` là tên cũ, vẫn chạy | **hệ được tối ưu** |
| `no_retrieval` | LLM trần, không đọc tài liệu | **điểm sàn**: hệ nào thua nó là công cốc |
| `long_context` | nhét cả 23 file vào prompt, không truy xuất gì | **điểm trần**, và dùng soát đáp án của đề |
| `vector` | tìm 10 đoạn văn giống câu hỏi nhất rồi trả lời từ đó | mốc tham khảo |

Chỉ `chatbot` được sửa cho tốt lên. Với ba hệ kia dùng `--split all` (đo cả đề).
`chatbot` chỉ được thi khi đề đã đóng băng (có ngày `frozen_at`); trước đó máy từ chối (mã
1), còn ba hệ kia vẫn thi được để soát đề.

Câu nào hỏng đường truyền (lỗi mạng, hết hạn mức, máy chủ trả lỗi) hoặc trả về rỗng thì
ghi "lỗi vận chuyển": tính là trượt, nhưng không bị coi là bịa hay đoán bừa. Bảng điểm in
số câu lỗi. **Luật cứng: lượt mốc có lỗi đường truyền trên câu tiêu đề hoặc câu
`out_of_scope` thì chạy lại lượt đó — không dùng làm mốc, không dùng để đo độ rung
(`--noise-band`).** Nếu từ 20% số câu trở lên lỗi như vậy thì
máy in "KHÔNG GHI KẾT QUẢ" và thoát mã 2 — đó là hỏng hạ tầng (hệ chưa chạy, sai cổng, hết
hạn mức), không phải điểm số; sửa hạ tầng rồi chạy lại.

Riêng `chatbot`, nạp tài liệu **một lần cho mỗi cấu hình**, không nạp lại trước từng lượt
đo. Khi cấu hình đổi: `docker compose build`, DB rỗng, nạp đúng corpus v4, ghi lại một số
quan sát được của lượt nạp (số chunk, số file) vào sổ.

### 3. `--split {dev,holdout,all}` — chọn tập câu

`dev` là mặc định; `holdout` chỉ khi sắp giữ một thay đổi; `all` cho các hệ đối chứng. Các
nút so sánh cũng nhận `--split` để chiếu lượt toàn đề về một tập trước khi so. Hai lượt khác
tập không so được. Bảng chia tập nằm ở `bench/splits.json`; thiếu file này máy từ chối chạy
đề v4 (mã 1) thay vì lặng lẽ thi cả đề.

### 4. `--compare A.json B.json` — cùng thí sinh, trước và sau khi sửa

Bảng trước/sau + danh sách câu nào từ trượt thành đậu và ngược lại. Dùng khi bạn vừa
tinh chỉnh một hệ và muốn biết nó khá lên hay tệ đi.

### 5. `--compare-systems A.json B.json C.json ...` — xếp hạng nhiều thí sinh

Nhiều hệ cạnh nhau trên cùng đề, kèm cột chênh so với hệ đầu tiên (thường đặt
`no_retrieval` đứng đầu để thấy truy xuất *thực sự* đóng góp bao nhiêu). Hệ đối chứng thi
cả đề (`all`) còn `chatbot` thi `dev`, nên thêm `--split dev` để chiếu về cùng tập — không
thì máy từ chối ("khác tập"). Điều này đúng cho cả `--compare`, `--gate`, `--noise-band`:
các lượt đem so phải cùng tập.

### 6. `--noise-band r1.json r2.json r3.json` — đo độ rung

LLM không cho điểm y hệt nhau mỗi lần chạy. Nhận ≥ 3 file điểm của **cùng một hệ chạy
y hệt**, tính ra độ rung của từng chỉ số, lưu vào `bench/noise.json`. Không có số này thì
"tăng 4 điểm" không phân biệt được với may rủi. Độ rung thuộc về hệ ở phía "trước" của gate:
đổi kiến trúc bên trong chatbot thì đo lại ba lượt `dev`.

### 7. `--gate trước.json sau.json` — trọng tài phán quyết

So hai file điểm **và đối chiếu với độ rung** rồi phán — **chỉ theo ba con số tiêu đề**;
nhóm nào tụt chỉ là cảnh báo. Với đề v4, nếu ở **bất kỳ** file nào đem so có câu lỗi đường
truyền (hoặc đã đổi lời) mà câu đó là câu tính điểm tiêu đề hay câu ngoài phạm vi, trọng tài
**không phán** (mã 3) và chỉ ra file cần chạy lại; lỗi ở câu khác thì câu đó bị gạt khỏi
cả hai phía, trọng tài in số câu bị gạt rồi phán bình thường:

| Phán quyết | Nghĩa | Exit code |
|---|---|---|
| `PASS` | có chỉ số tăng vượt độ rung, không chỉ số nào tụt → **giữ thay đổi** | 0 |
| `NEUTRAL` | chênh lệch nằm trong độ rung → chưa chứng minh được gì → không đủ cớ giữ | 1 |
| `FAIL` | có chỉ số tụt quá độ rung → **hoàn nguyên** | 2 |
| (không phán) | dùng sai hoặc lượt có lỗi đường truyền ở câu tiêu đề / ngoài phạm vi → chạy lại lượt đó rồi so lại | 3 |

Mỗi phía nhận một hoặc nhiều file cách nhau bằng dấu phẩy (lấy trung bình). Nếu độ rung của
"Trả lời đúng" trên `dev` lớn hơn 5 thì mỗi phía phải là **hai lượt**. Luật sắt: chưa chạy
gate thì chưa được viết chữ "cải thiện" vào bất cứ đâu.

### 8. `--confirm mốc-holdout.json lượt-mới.json` — thử lửa trên tập giữ kín

Sau khi `dev` PASS và định giữ: chạy **đúng một** lượt `--system chatbot --split holdout`,
rồi dùng nút này. Nó đếm số câu "trượt → đậu" so với "đậu → trượt" giữa hai lượt (phép thử
dấu) và kết luận:

| Kết cục | Nghĩa | Exit code |
|---|---|---|
| XÁC NHẬN | cải tiến thật | 0 |
| CHƯA ĐỦ BẰNG CHỨNG | nghiêng về tốt nhưng chưa đủ chắc — vẫn giữ được, sổ ghi "chưa xác nhận" | 1 |
| KHÔNG XÁC NHẬN | nghi khớp đề — không ghi là cải tiến | 2 |

(Mã 3: dùng sai — file vắng/hỏng, hai lượt khác phiên bản đề, hay không còn câu nào để so.) Ghi kết cục vào sổ; lượt `holdout` mới
trở thành mốc `holdout` cho thí nghiệm sau.

### 9. `--regrade lượt.json` — chấm lại, không thi lại

Khi **cách chấm** đổi (thêm biến thể đáp án, giám khảo vừa hiệu chuẩn xong) thì không
phải chạy lại hệ — câu trả lời nguyên văn đã lưu trong file. Lệnh này chấm lại từ file
bằng đề hiện hành và ghi `<tên>-regrade.json`. (Câu hỏi và đáp án thì khác: đề đóng băng
là bất biến; sửa chúng nghĩa là sang đề mới.) Câu nào đã đổi lời so với lúc thi thì máy
không chấm lại câu trả lời cũ — ghi "câu hỏi đã đổi — phải hỏi lại" và đếm riêng.

Hiệu chuẩn giám khảo là việc riêng: `judge.py --draft <các file kết quả>` gom câu trả lời
thành khung nhãn (không nhận file của `chatbot`; không ghi đè khung đã có nhãn nếu thiếu
`--force`) → gán nhãn tay → `judge.py --calibrate`.

## Chúng nối với nhau thành quy trình

```
--dry-run            soát đề          (một lần, khi ra đề)
--system             thi → file điểm  (chatbot trên dev; hệ đối chứng trên all)
--noise-band         ≥3 file giống nhau → độ rung   (cho mỗi cấu hình mốc)
--compare / --gate   trước–sau trên dev → phán giữ/bỏ
--system … --split holdout → --confirm   một lượt xác nhận trước khi giữ
--compare-systems    nhiều hệ → bảng xếp hạng
--regrade            đổi cách chấm → chấm lại từ file
```

Thứ tự khi bắt đầu một vòng cải tiến: **đóng thước** (đề dry-run sạch) → **đo độ rung**
(3 lượt `dev`) → **đóng cọc mốc** (ghi sổ, kèm một lượt `holdout`) → từ đó mỗi thay đổi
tốn một lượt `dev` + một lần gate, và một lượt `holdout` + `--confirm` nếu định giữ.

Ba luật đi kèm:

- **Đề đóng băng.** Câu hỏi và đáp án bất biến sau khi đóng băng; muốn thêm câu thì nâng
  phiên bản (v5), và chạy lại *mọi* hệ.
- **Không so điểm khác phiên bản đề, khác tập, khác corpus, khác thước chấm.** Mọi nút so
  sánh tự từ chối chạy. Điểm v4 không so với v2/v3. Mỗi file điểm mang dấu băm của đề và
  của các hằng số chấm; hai file khác dấu thì chấm lại bằng `--regrade` rồi mới so.
- **Luật bão hoà.** Khi `chatbot` đạt ≥ 95% của trần trên `holdout`, thước hết phân biệt —
  việc tiếp theo là đề v5, không đo tiếp.

## Bảng xếp hạng hiện tại

**Đề v4: xem [EXP-009](experiments/EXP-009-moc-de-v4.md)** — mốc v4 đang được đo, chưa có
số ở đây. Điểm các đề cũ (v2: 72 câu, v3) thuộc thước khác và không so được với v4; chúng
nằm ở [EXP-004](experiments/EXP-004-moc-de-v2.md),
[EXP-005](experiments/EXP-005-long-context.md),
[EXP-006](experiments/EXP-006-vector-baseline.md) làm lịch sử.

Cách đọc bảng khi nó có: hệ đứng đầu là **trần** (`long_context`), hệ chót là **sàn**
(`no_retrieval`); khoảng cách trần − sàn là phần đề thực sự đo việc đọc tài liệu (nếu
nhỏ hơn 40 điểm thì đề đo kiến thức sẵn có nhiều hơn), và `chatbot` nằm ở đâu giữa hai
mốc cho biết còn bao nhiêu để tối ưu.
