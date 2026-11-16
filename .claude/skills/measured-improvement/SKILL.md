---
name: measured-improvement
description: >
  Dùng khi được yêu cầu cải tiến, cải thiện, tối ưu, thử nghiệm, tinh chỉnh, hay
  thay đổi chất lượng của ingest / trích xuất / graph / retrieval / prompt / chunk /
  model / Cypher. Cũng dùng khi cần biết một thay đổi trước đây có hiệu quả không,
  hoặc khi muốn so hai cấu hình. improve, optimize, tune, experiment, benchmark, sweep.
---

# Cải tiến có đo

Không có cặp số trước–sau thì không được gọi là cải tiến. Thủ tục này bắt buộc cho mọi
thay đổi nhằm làm hệ tốt lên.

Đặc tả đầy đủ: `docs/superpowers/specs/2026-08-16-measured-improvement-design.md`

## Tám bước

Tạo một todo cho mỗi bước và làm theo thứ tự.

### 1. Đặt tên và chốt giả thuyết

Đọc `docs/experiments/README.md`, lấy số kế tiếp. ID dạng `EXP-<3 chữ số>-<slug>`.

Phát biểu giả thuyết **một câu, có thể sai được** — nêu rõ chỉ số nào đổi theo hướng nào.
"Cải thiện chất lượng graph" không phải giả thuyết. "Cửa sổ 4000 làm đứt quan hệ ở biên,
tăng lên 8000 sẽ giảm tỉ lệ cạnh mồ côi" thì có.

Xác nhận tên + giả thuyết với người dùng trước khi đi tiếp.

### 2. Kiểm mốc

Đọc `docs/experiments/README.md`, tìm thí nghiệm gần nhất có **cột Commit không trống**;
mốc là file kết quả "sau" của nó trong `bench/results/`.

Chưa có thí nghiệm nào được giữ → mốc là lần chạy gốc (mốc đề v4: EXP-009). Không có lần
chạy gốc nào (`bench/results/` rỗng) → **DỪNG**, không sửa code, báo người dùng:

```bash
# cần Docker bật, CORPUS_PATH=$PWD/bench/corpus_v4, và chatbot đã nạp đúng corpus v4
uv run --project services/chat-service python bench/run_bench.py --system no_retrieval --split all
uv run --project services/chat-service python bench/run_bench.py --system chatbot
```

Hệ được tối ưu là `chatbot`; `no_retrieval`, `long_context`, `vector` chỉ là sàn / trần /
mốc tham khảo, **không tối ưu chúng**. Runner từ chối đo `chatbot` (mã 1) khi đề chưa
đóng băng (`meta.frozen_at` chưa là ngày) — đóng băng đề trước, không sửa đề để chạy được. Mốc cần có cho hệ được tối ưu: các lượt `dev` (đủ
ba lượt để đo biên nhiễu) và một lượt `--split holdout` — mốc `holdout` cho bước 7.

Lượt đối chứng ghi tập `all`, lượt `chatbot` ghi tập `dev`: khi đem so (`--compare`,
`--compare-systems`, `--gate`, `--noise-band`) mà các file thuộc tập khác nhau thì thêm
`--split dev` để chiếu về cùng tập, không thì runner từ chối ("khác tập").

**Không lấy file mới nhất theo thời gian** — nó có thể thuộc một thí nghiệm vừa bị bỏ.

**Nạp corpus một lần cho mỗi cấu hình**, không nạp lại trước từng lượt đo. Mỗi lần cấu
hình (code + tham số của `services/`) đổi: `docker compose build` (không thì chạy nhầm
image cũ), DB rỗng, nạp đúng corpus v4, và ghi vào sổ một hằng số quan sát được của lượt
nạp (số chunk, số file). Các lượt đo của cùng cấu hình dùng chung lần nạp đó.

### 3. Chọn mức bằng chứng

| | Mức A — cục bộ | Mức B — hệ thống |
|---|---|---|
| Đo gì | một tầng của pipeline | tập `dev` của đề v4 (một nửa đề) qua toàn hệ |
| Công cụ | script riêng kiểu `bench_chunk_model.py` | `bench/run_bench.py` |
| Cần | không cần Docker | Docker + Neo4j + chat-service |
| Chi phí | vài phút | một lượt `dev` vừa một ngày hạn mức free-tier (hàng trăm lượt LLM) |

Thăm dò dùng mức A. **Đổi giá trị mặc định trong code chính thì bắt buộc mức B**, bất kể
mức A đẹp đến đâu — đo cục bộ mù với chuyện thay đổi làm hỏng tầng khác.

Mức A vẫn phải commit script đo, vì không có script thì con số không tái lập được.

### 4. Sửa code

Nhánh riêng đặt tên theo ID: `exp/004-chunk-window`.

### 5. Đo lại

Cùng cách đo, cùng tham số như bước 2, **trên `dev`** (mặc định của `--split`). Nếu code
đổi cấu hình của `services/` thì nạp lại theo luật ở bước 2 trước khi đo. Mức B:

```bash
uv run --project services/chat-service python bench/run_bench.py \
    --system chatbot --split dev --exp EXP-004-chunk-window --baseline bench/results/<mốc>.json
```

Mọi thí nghiệm đo trên `dev`. Được đọc từng câu trượt của `dev`; **không** mở file kết quả
`holdout` để đọc câu trượt (xem bước 7).

Lượt đo thoát **mã 2** với "KHÔNG GHI KẾT QUẢ" khi từ 20% số đơn vị trở lên là lỗi vận chuyển
(hệ chưa chạy, sai cổng, hết hạn mức): không có file, không có số đo — sửa hạ tầng rồi đo lại,
đừng ghi gì vào sổ. Bảng tổng in số đơn vị lỗi vận chuyển. **Lượt mốc có lỗi vận chuyển trên
đơn vị tiêu đề hoặc câu `out_of_scope` thì chạy lại lượt đó — không dùng làm mốc, không dùng
làm đầu vào `--noise-band`.**

### 6. Chạy gate

```bash
uv run --project services/chat-service python bench/run_bench.py \
    --gate bench/results/<trước>.json bench/results/<sau>.json
```

Mỗi phía là một hoặc nhiều file cách nhau bằng dấu phẩy (nhiều file thì lấy trung bình):
`--gate t1.json,t2.json s1.json,s2.json`. **Nếu biên nhiễu "Trả lời đúng" trên `dev` > 5
thì mỗi phía của gate phải là hai lượt lấy trung bình.** Gate chỉ phán theo **ba con số
tiêu đề** (Trả lời đúng, Bịa — in là "KHÔNG BỊA" = 100 − Bịa, không tính lỗi vận chuyển —
và Đúng có nguồn). Lỗi vận chuyển hoặc "câu hỏi đã đổi" trên đơn vị tiêu đề hay câu
`out_of_scope` ở **bất kỳ** lượt nào đem gate (không riêng lượt mốc) → gate **không phán,
exit 3**, in file có lỗi: chạy lại lượt đó rồi gate lại, không ghi gì vào sổ trước đó. Lỗi
chỉ ở đơn vị khác thì bị gạt khỏi hai phía và gate vẫn phán. Thay đổi theo nhóm (kể cả "Ngoài phạm vi") và cột "Giải thích" chỉ là
cảnh báo. Cột "Giải thích" mang nhãn "tham khảo" cho tới khi giám khảo qua hiệu chuẩn
(mọi item đã gán nhãn, khớp nhãn ≥ 0,90 và người dùng duyệt; xem `bench/README.md`).

| Kết quả | Exit | Nghĩa |
|---|---|---|
| `PASS` | 0 | có chỉ số tăng vượt nhiễu, không chỉ số nào hồi quy → giữ |
| `NEUTRAL` | 1 | không hồi quy, cũng không chứng minh được gì → không đủ cớ để giữ |
| `FAIL` | 2 | có hồi quy → hoàn nguyên hoặc sửa tiếp |

**KHÔNG được viết kết luận vào sổ trước khi lệnh này chạy xong.** Gate in `FAIL` thì
không được dùng chữ "cải thiện" ở bất kỳ đâu, kể cả khi có chỉ số khác tăng mạnh.

Mức A không có gate bằng máy; ràng buộc duy nhất là ghi đủ số trước–sau vào sổ.

### 7. Xác nhận trên `holdout`

Chỉ khi gate `PASS` trên `dev` **và** định giữ thay đổi. `NEUTRAL`/`FAIL` thì bỏ qua bước
này — `holdout` không dùng để cứu một thay đổi chưa thắng ở `dev`.

Chạy **đúng một lượt** `--split holdout`, rồi xác nhận với mốc `holdout`:

```bash
uv run --project services/chat-service python bench/run_bench.py \
    --system chatbot --split holdout --exp EXP-004-chunk-window
uv run --project services/chat-service python bench/run_bench.py \
    --confirm bench/results/<mốc holdout>.json bench/results/<lượt holdout mới>.json
```

| Kết cục | Exit | Nghĩa |
|---|---|---|
| XÁC NHẬN | 0 | cải tiến thật → giữ |
| CHƯA ĐỦ BẰNG CHỨNG | 1 | được giữ vì `dev` PASS; sổ ghi "chưa xác nhận" |
| KHÔNG XÁC NHẬN | 2 | nghi khớp đề — không ghi là cải tiến |

(Exit 3 là lỗi sử dụng — file vắng/hỏng/thiếu khoá, hai lượt khác phiên bản đề, corpus hay
thước chấm, hoặc không còn đơn vị tiêu đề nào để so (n = 0) — sửa lệnh, không đo lại.)

**Ghi kết cục vào sổ** (bước 8). **KHÔNG mở file kết quả `holdout` để đọc câu trượt** — runner
chỉ in bảng tổng cho `holdout` của `chatbot` là có chủ đích; đọc từng câu rồi sửa hệ theo đó
thì `holdout` thành `dev` thứ hai. Chỉ chạy **một** lượt `holdout` cho mỗi thí nghiệm; không
chạy lại cho tới khi "đẹp".

**KHÔNG XÁC NHẬN** thì ngoài việc không ghi là cải tiến: **không dùng lượt `holdout` đó làm
mốc mới** (mốc `holdout` giữ nguyên lượt cũ). Giữ hay hoàn nguyên code là **quyết định của
người dùng** — agent dừng lại, báo kết cục kèm b, c, p và **hỏi người dùng**; không tự giữ,
không tự hoàn nguyên.

Thí nghiệm được giữ với kết cục XÁC NHẬN hoặc CHƯA ĐỦ BẰNG CHỨNG thì lượt `holdout` mới này
**trở thành mốc `holdout`** cho thí nghiệm sau.
Nếu thay đổi đổi kiến trúc bên trong chatbot, đo lại **ba lượt `dev`** cho hệ mới trong chính
thí nghiệm này (biên nhiễu thuộc về hệ đứng ở phía "trước" của gate — hệ mới là mốc kế tiếp).

**Luật bão hoà:** nếu `chatbot` đạt ≥ 95% của trần (`long_context`) trên `holdout` thì việc
tiếp theo là đề v5, không đo tiếp.

### 8. Ghi sổ

Ba việc, cả ba bắt buộc **kể cả khi thí nghiệm thất bại** — biết một hướng đã thử và
hỏng thì lần sau khỏi thử lại:

**1. Tạo `docs/experiments/EXP-NNN-<slug>.md`:**

```markdown
# EXP-004 — chunk-window

**Ngày:** 2026-08-16 · **Mức:** A → B · **Nhánh:** `exp/004-chunk-window`

**Giả thuyết:** cửa sổ 4000 làm đứt quan hệ ở biên; 8000 sẽ giảm tỉ lệ cạnh mồ côi.

**Thay đổi:** `document_loader.py` — `chunk_size` 4000 → 8000.

**Lượt nạp:** (mức B, khi cấu hình `services/` đổi) commit `<sha>`, `INGEST_LLM_MODEL=…`,
hằng số quan sát được: <số chunk> chunk, <số file> file.

**Mức A** — `bench_chunk_model.py`, một file, model `gemma-4-31b-it`:

| Chỉ số | Trước | Sau | Δ | Đọc |
|---|---|---|---|---|
| quan hệ tìm được | 47 | 51 | +4 | ✅ |
| cạnh mồ côi | 12% | 9% | −3 | ✅ |

**Mức B** — `--gate <trước>.json <sau>.json` (trên `dev`):

| Chỉ số | Trước | Sau | Δ | Biên | Đọc |
|---|---|---|---|---|---|
| Trả lời đúng | 66,7% | 58,3% | −8,4 | 4,2 | ❌ hồi quy |

**Xác nhận `holdout`:** (nếu đã chạy) kết cục XÁC NHẬN / CHƯA ĐỦ BẰNG CHỨNG / KHÔNG XÁC NHẬN.

**Phán quyết:** FAIL — bỏ, giữ 4000.

**Học được:** → [[chunk-lon-hai-tang-tra-loi]]
```

Ghi xong thì file đóng băng. Muốn thử lại hướng đó thì mở thí nghiệm mới, trỏ ngược về.

**2. Thêm một dòng vào bảng `docs/experiments/README.md`** — cột Commit để trống nếu
không giữ. Cột đó là thứ bước 2 đọc để chọn mốc, nên bỏ trống sai chỗ sẽ làm hỏng mốc
của mọi thí nghiệm sau.

**3. Có bài học tổng quát hơn thí nghiệm → thêm file vào `docs/knowledge/`**, kết bằng
dòng **Áp dụng:** (lần sau làm gì khác đi) và **Từ:** (trỏ về thí nghiệm).

## Biên nhiễu

Gate so chênh lệch với biên dao động của chính hệ. Chưa đo thì nó dùng ngưỡng tạm 5,0 và
in cảnh báo mỗi lần. Đo bằng cách chạy **cùng một cấu hình** ba lần trên `dev` (chung một
lần nạp) rồi:

```bash
uv run --project services/chat-service python bench/run_bench.py \
    --noise-band bench/results/r1.json bench/results/r2.json bench/results/r3.json
```

Biên nhiễu thuộc về hệ đứng ở phía "trước" của gate, và chỉ phủ dao động của khâu hỏi-đáp
(không phủ khâu trích xuất lúc nạp). Thí nghiệm được giữ mà đổi kiến trúc bên trong chatbot
thì đo lại ba lượt `dev` cho hệ mới. Nếu biên "Trả lời đúng" trên `dev` > 5 thì dùng hai lượt
trung bình mỗi phía của gate (bước 6).

## Đề đóng băng

Đề v4 đóng băng thì câu hỏi và đáp án **bất biến** — không sửa theo điểm đã thấy; thêm câu
thì sang v5. Khi chỉ **cách chấm** đổi (thêm biến thể đáp án, giám khảo hiệu chuẩn xong), không
đo lại: `run_bench.py --regrade bench/results/<lượt>.json` chấm lại từ câu trả lời đã lưu.
Runner từ chối so hai lượt mang băm đề (`de_sha`) hoặc băm hằng số chấm (`cham_sha`) khác
nhau — khi đó `--regrade` cả hai rồi so các file `-regrade.json`. Câu nào đã đổi lời thì
`--regrade` ghi "câu hỏi đã đổi — phải hỏi lại": phải đo lại, không chấm lại được.

## Chi phí

| | Tốn gì |
|---|---|
| Một lần duy nhất, lúc đầu | mốc đề v4 (EXP-009): ~4–5 ngày hạn mức free-tier |
| Mỗi cải tiến sau đó | một lần nạp (nếu đổi cấu hình) + một lượt `dev` ≈ một ngày hạn mức; thêm một lượt `holdout` nếu định giữ |

Vì "sau" của lần này là "trước" của lần sau. Hạn mức tính theo ngày Thái Bình Dương: trước
mỗi lượt đo có gọi API, chạy `TZ=America/Los_Angeles date`.
