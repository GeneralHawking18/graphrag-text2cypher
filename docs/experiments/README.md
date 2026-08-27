# Sổ thí nghiệm

Mỗi lần cải tiến hệ thống là một thí nghiệm có tên, có số trước–sau, có kết luận.
Thủ tục: [`.claude/skills/measured-improvement/SKILL.md`](../../.claude/skills/measured-improvement/SKILL.md) ·
Đặc tả: [thiết kế](../superpowers/specs/2026-08-16-measured-improvement-design.md)

**Cột `Commit` trống nghĩa là không giữ.** Chọn mốc cho thí nghiệm mới thì lấy file kết
quả "sau" của thí nghiệm gần nhất **có** commit — không lấy file mới nhất theo thời gian,
vì file mới nhất có thể thuộc một thí nghiệm vừa bị bỏ.

| ID | Tên | Giả thuyết | Mức | Kết luận | Commit |
|---|---|---|---|---|---|
| [EXP-001](EXP-001-chunk-window.md) | chunk-window | cửa sổ lớn hơn giảm quan hệ mất ở biên | A | ⏳ đang dở, chưa có số ghi lại | — |
| [EXP-002](EXP-002-entity-id-exact-match.md) | entity-id-exact-match | cạnh rơi im lặng vì đầu mút không khớp id chính xác | A | ❌ SAI — 0/492 cạnh rơi trên HEAD. Nhưng đo được 17 nhóm id phân mảnh (I1), là vấn đề khác | — |
| [EXP-003](EXP-003-moc-he-thong.md) | mốc hệ thống | graph giúp trả lời tốt hơn LLM trần, rõ nhất ở câu nhiều bước | B | ❌ SAI — GraphRAG 29,2% so với 45,8%; nhiều bước −25,0. Thắng ở chỗ không bịa (0% so với 40%) | `e1c2ae1` |
| [EXP-004](EXP-004-moc-de-v2.md) | mốc đề v2 | lặp lại EXP-003 trên đề v2 (72 câu, `cross_doc`/`trap`/dữ kiện riêng) không đổi kết luận | B | ❌ SAI — GraphRAG 15,8% so với 23,7% (Answer Recall); `cross_doc` 0/8 và nhóm P 0/6 cả ba lượt. Biên nhiễu: Answer Recall ±5,3, nhiều bước ±25,0 | `68371df` |
| [EXP-005](EXP-005-long-context.md) | long-context | nhét cả corpus (~100k token) vào context thì recall vượt cả no_retrieval lẫn graphrag quá biên, nhóm P ≥4/6 | B | ✅ ĐÚNG — 100,0% recall (71/71 câu chấm được, 0% bịa; 1 câu duy nhất trượt là lỗi vận chuyển), nhóm P 6/6. Khoảng cách 100↔15,8 là thiệt hại thuần của khâu truy xuất | `ff351cb` |
| [EXP-006](EXP-006-vector-baseline.md) | vector-baseline | vector top-5 tự chứa đạt ≥70% recall, vượt graphrag quá biên, grounded lần đầu > 0 | B | ✅ ĐÚNG — 92,1% recall (92% của trần), grounded 88,0%, bịa 0%. Thiếu trần dồn vào cross_doc 62,5% — chỗ đứng còn lại của graph | `0a32cdc` |
| [EXP-007](EXP-007-k-sweep.md) | k-sweep | 6 câu trượt EXP-006 do mẩu cần nằm ngoài top-5; k=10 phủ đủ ≥4/6 và kéo cross_doc lên không hồi quy | A → B | ✅ ĐÚNG (riêng P02 hoá ra lỗi chấm "31,090", không phải truy xuất) — mức A: top-10 phủ 100% fact+file; mức B gate PASS: recall 100,0%, cross_doc 100,0%, grounded 100,0%, bịa 0%. **Đề v2 bão hòa** — thí nghiệm retrieval sau cần đề khó hơn | `8b0285a` |
| [EXP-008](EXP-008-moc-de-v3.md) | mốc đề v3 | trên corpus v3 (~5× mẩu, nhiễu cùng miền), vector k=10 tụt dưới 100% answer_recall, tụt sâu nhất ở 18 câu `since: 3` | B | ✅ ĐÚNG cả hai mệnh đề — vector k=10 đạt **88,6%** (90,9/90,9 hai lượt sau), gate so sàn PASS (+59,1). `since:3` **61,9%** so với nhóm câu có trước v3 (`since` ≤ 2) 92,8–97,1%, và trượt ĐÚNG cùng 8 câu (`L02 L05 L06 C09–C13`) cả ba lượt → thất bại truy hồi thuần (tập tất định đủ là 10 câu, thêm `C07` + `P01`). `cross_doc` 57,1%. Biên nhiễu v3: recall ±2,3 (thước sống lại, hết mượn biên v2) | `df16a72` |

**Mức A** — bằng chứng cục bộ, đo một tầng của pipeline.
**Mức B** — bằng chứng hệ thống, chạy `bench/` đầy đủ. Đổi mặc định trong code chính thì
bắt buộc mức B.
