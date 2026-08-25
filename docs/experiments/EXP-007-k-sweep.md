# EXP-007 — k-sweep

**Ngày:** 2026-08-25 · **Mức:** A → B · **Nhánh:** `exp/007-k-sweep`

**Giả thuyết:** 6 câu trượt của EXP-006 đều do mẩu cần thiết nằm ngoài top-5; nâng k
lên 10 sẽ phủ đủ chuỗi đáp án cho ≥4/6 câu đó (mức A), và mức B kéo cross_doc lên
≥87,5% mà không hồi quy nhóm khác.

**Thay đổi:** `bench/bench_k_sweep.py` (mới) — đo tất định "mẩu cần thiết đứng hạng
mấy", không gọi LLM; `bench/adapters.py` — `VectorRagAdapter` k 5 → 10.

## Mức A — `bench_k_sweep.py`, embedding `gemini-embedding-001`, 145 mẩu

Độ phủ = văn bản top-k chứa đủ chuỗi `expect_*` (fact) / top-k có mẩu từ đủ file
nguồn (file). Phép đếm tất định, không có biên nhiễu.

| Chỉ số | k=5 (trước) | k=10 (sau) | Δ | Đọc |
|---|---|---|---|---|
| fact đủ (52 câu có đáp án) | 90,4% | 100,0% | +9,6 | ✅ |
| file đủ (50 câu có file thật) | 92,0% | 100,0% | +8,0 | ✅ |
| fact đủ, riêng cross_doc (8 câu) | 62,5% | 100,0% | +37,5 | ✅ |

Hạng cần thiết của 6 câu trượt EXP-006: C04 cần k=9, C02 k=7, C03 k=6, P01 k=6,
F06 k=6 — và **P02 cần k=1**: mẩu chứa đáp án đứng hạng nhất ngay từ đầu.

**Phát hiện phụ (P02):** ở EXP-006 nó trả lời đúng — "có **31,090** mục" — nhưng đề
chỉ nhận `31090`/`31.090`, thiếu biến thể dấu phẩy → false negative của khâu chấm,
không phải lỗi truy xuất. Ở lượt EXP-007 nó viết "31090" nên đạt: số phận câu này
xoay theo cách LLM định dạng số từng lượt. Vế "cả 6 câu do truy xuất" của giả thuyết
**sai cho P02**. Đề v2 đóng băng nên chưa sửa; đề v3 phải thêm biến thể (xem Học được).

Độ phủ@5 của cross_doc (62,5%) trùng khít recall cross_doc EXP-006 — xác nhận chéo
rằng phần trượt (trừ P02) đúng là bị chặn ở tầng truy xuất.

## Mức B — `--gate <EXP-006 k=5> <EXP-007 k=10>`, đề v2, 72 câu, 0 lỗi vận chuyển

| Chỉ số | Trước | Sau | Δ | Biên | Đọc |
|---|---|---|---|---|---|
| Một bước | 88,5% | 100,0% | +11,5 | 3,8 | ✅ |
| Nhiều bước ★ | 100,0% | 100,0% | +0,0 | 25,0 | ⚠️ |
| Xuyên tài liệu ★★ | 62,5% | 100,0% | +37,5 | 0,0 | ✅ |
| Tổng quan | 100,0% | 100,0% | +0,0 | 33,4 | ⚠️ |
| Ngoài phạm vi | 100,0% | 100,0% | +0,0 | 6,7 | ⚠️ |
| Bẫy tiền đề | 100,0% | 100,0% | +0,0 | 0,0 | ⚠️ |
| **ANSWER RECALL** | 92,1% | **100,0%** | +7,9 | 5,3 | ✅ |
| CÓ NGUỒN (grounded) | 88,0% | **100,0%** | +12,0 | 0,0 | ✅ |

Tỉ lệ bịa giữ 0,0%. Độ trễ p50 1,8s (ngang k=5). Mới đạt (6): C02, C03, C04, F06,
P01, P02. File kết quả: `bench/results/20260825-224131-vector-8b0285a-EXP-007-k-sweep.json`.

**Phán quyết: PASS, exit 0 — giữ k=10.** Giả thuyết ĐÚNG ở mọi vế đo được (phủ 6/6 ≥
4/6 tại k=10; cross_doc 100% ≥ 87,5%; không hồi quy), trừ vế chẩn đoán nguyên nhân
sai cho P02 như trên.

## Hệ quả cho kiến trúc

1. **Vector-thuần k=10 chạm trần long-context trên đề v2: 100% mọi cột, grounded
   100%, bịa 0%, với ~10 mẩu/câu thay vì cả corpus.** Con đường chính của
   chat-service (spec ingest-02) giữ nguyên: vector + nguyên văn + trả nguồn, k=10.
2. **Đề v2 đã bão hòa** — một hệ đạt điểm tuyệt đối thì thước hết khả năng phân biệt.
   Gốc rễ đo được: kho chỉ 145 mẩu nên top-10 là 7% cả kho, và đề soạn từ chính tài
   liệu nên trùng từ vựng cao. Thí nghiệm retrieval tiếp theo (graph-expand, hybrid,
   rerank…) **không đo được gì trên đề này nữa** — phải làm thước dài hơn trước:
   corpus lớn hơn (~10×) và/hoặc đề v3 có câu kiểu cosine mù (từ vựng không trùng
   đáp án, xuyên 3+ file, tổng hợp "liệt kê tất cả").
3. **Chỗ đứng cross_doc của graph biến mất TRÊN ĐỀ NÀY** — kết luận này không suy ra
   được cho corpus lớn: khi top-10 chỉ còn là <1% kho, câu xuyên tài liệu có thể lại
   là chỗ vector hụt. Câu hỏi đó thuộc về bench khó hơn.

## Điều kiện đo

- Như EXP-006, chỉ khác k=10: model trả lời `gemini-3.5-flash-lite`, embedding
  `gemini-embedding-001`, 145 mẩu ~350 từ, đề v2 đóng băng 2026-08-23.
- Code đo tại `8b0285a`; một lượt mức B; biên đọc từ `bench/noise.json` (graphrag,
  v2). Mức A tất định nên không cần biên; cache embedding tại
  `bench/.embed_cache.json` (gitignore).

**Học được:** → [[diem-tuyet-doi-la-thuoc-het-do]] ·
[[cham-chuoi-phai-luong-bien-the-dinh-dang]]
