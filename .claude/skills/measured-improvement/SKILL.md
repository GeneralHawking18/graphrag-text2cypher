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

## Bảy bước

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

Chưa có thí nghiệm nào được giữ → mốc là lần chạy gốc. Không có lần chạy gốc nào
(`bench/results/` rỗng) → **DỪNG**, không sửa code, báo người dùng:

```bash
# cần Docker bật
uv run --project services/chat-service python bench/run_bench.py --system no_retrieval
uv run --project services/chat-service python bench/run_bench.py --system graphrag
```

**Không lấy file mới nhất theo thời gian** — nó có thể thuộc một thí nghiệm vừa bị bỏ.

### 3. Chọn mức bằng chứng

| | Mức A — cục bộ | Mức B — hệ thống |
|---|---|---|
| Đo gì | một tầng của pipeline | 40 câu qua toàn hệ |
| Công cụ | script riêng kiểu `bench_chunk_model.py` | `bench/run_bench.py` |
| Cần | không cần Docker | Docker + Neo4j + chat-service |
| Chi phí | vài phút | ~15 phút, vài chục lượt LLM |

Thăm dò dùng mức A. **Đổi giá trị mặc định trong code chính thì bắt buộc mức B**, bất kể
mức A đẹp đến đâu — đo cục bộ mù với chuyện thay đổi làm hỏng tầng khác.

Mức A vẫn phải commit script đo, vì không có script thì con số không tái lập được.

### 4. Sửa code

Nhánh riêng đặt tên theo ID: `exp/004-chunk-window`.

### 5. Đo lại

Cùng cách đo, cùng tham số như bước 2. Mức B:

```bash
uv run --project services/chat-service python bench/run_bench.py \
    --system graphrag --exp EXP-004-chunk-window --baseline bench/results/<mốc>.json
```

### 6. Chạy gate

```bash
uv run --project services/chat-service python bench/run_bench.py \
    --gate bench/results/<trước>.json bench/results/<sau>.json
```

| Kết quả | Exit | Nghĩa |
|---|---|---|
| `PASS` | 0 | có chỉ số tăng vượt nhiễu, không chỉ số nào hồi quy → giữ |
| `NEUTRAL` | 1 | không hồi quy, cũng không chứng minh được gì → không đủ cớ để giữ |
| `FAIL` | 2 | có hồi quy → hoàn nguyên hoặc sửa tiếp |

**KHÔNG được viết kết luận vào sổ trước khi lệnh này chạy xong.** Gate in `FAIL` thì
không được dùng chữ "cải thiện" ở bất kỳ đâu, kể cả khi có chỉ số khác tăng mạnh.

Mức A không có gate bằng máy; ràng buộc duy nhất là ghi đủ số trước–sau vào sổ.

### 7. Ghi sổ

Ba việc, cả ba bắt buộc **kể cả khi thí nghiệm thất bại** — biết một hướng đã thử và
hỏng thì lần sau khỏi thử lại:

**1. Tạo `docs/experiments/EXP-NNN-<slug>.md`:**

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

**Mức B** — `--gate <trước>.json <sau>.json`:

| Chỉ số | Trước | Sau | Δ | Biên | Đọc |
|---|---|---|---|---|---|
| một bước | 66,7% | 58,3% | −8,4 | 4,2 | ❌ hồi quy |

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
in cảnh báo mỗi lần. Đo bằng cách chạy **cùng một cấu hình** ba lần rồi:

```bash
uv run --project services/chat-service python bench/run_bench.py \
    --noise-band bench/results/r1.json bench/results/r2.json bench/results/r3.json
```

## Chi phí

| | Tốn gì |
|---|---|
| Một lần duy nhất, lúc đầu | mốc + ba lần đo nhiễu ≈ 1 giờ |
| Mỗi cải tiến sau đó | một lần đo ≈ 15 phút |

Vì "sau" của lần này là "trước" của lần sau.
