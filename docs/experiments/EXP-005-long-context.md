# EXP-005 — long-context

**Ngày:** 2026-08-23 · **Mức:** B · **Nhánh:** `exp/005-long-context`

**Giả thuyết:** Nhét toàn bộ corpus (~336k ký tự ≈ 100k token) vào context của
`gemini-3.5-flash-lite`, answer_recall trên đề v2 vượt cả `no_retrieval` (23,7%) lẫn
`graphrag` (15,8%) quá biên nhiễu (±5,3), và nhóm dữ kiện riêng P đạt ≥4/6.

**Vì sao đo:** EXP-004 chỉ nói graphrag thua LLM trần, không nói lỗi nằm ở tài liệu
hay ở khâu truy xuất. Trần "được đọc tất cả" tách bạch hai trường hợp đó: mọi hệ
retrieval chỉ đưa model một phần tài liệu, nên khoảng cách trần↔hệ quy được cho khâu
truy xuất.

**Thay đổi:** `bench/adapters.py` — thêm `LongContextAdapter` (`long_context`): đọc một
lần cả 23 file từ `CORPUS_PATH`, mỗi file kèm header `### FILE: <đường dẫn tương đối>`,
prompt chỉ dẫn "chỉ trả lời từ tài liệu, không thấy thì nói không tìm thấy".
`sources=[]` có chủ đích — không truy xuất thì không có nguồn để dẫn, grounded = 0 theo
cấu tạo như `no_retrieval`. Kèm hai sửa vận chuyển học được khi chạy: bóc text từ
content dạng list block của gemini (`content_text`), và chờ-thử-lại khi 429
(`ainvoke_retry` — mỗi lượt ~100k token nên trần token-mỗi-phút dính thường xuyên;
lượt chạy đầu không có retry hỏng 23/72 câu vì 429 và bị runner chặn ghi đúng thiết kế).

## Kết quả — `--compare-systems`, đề v2 (72 câu)

| Chỉ số | no_retrieval | graphrag | long_context |
|---|---|---|---|
| Một bước | 7,7% | 11,5% | **100,0%** |
| Nhiều bước ★ | 58,3% | 25,0% | **100,0%** |
| Xuyên tài liệu ★★ | 37,5% | 0,0% | **100,0%** |
| Tổng quan | 50,0% | 66,7% | **100,0%** |
| Ngoài phạm vi | 46,7% | 100,0% | **100,0%** |
| Bẫy tiền đề | 60,0% | 100,0% | 80,0%* |
| **ANSWER RECALL** | 23,7% | 15,8% | **100,0%** |
| Tỉ lệ bịa | 53,3% | 0,0% | **0,0%** |
| CÓ NGUỒN (grounded) | 0,0% | 0,0% | 0,0% (theo cấu tạo) |
| Độ trễ p50 | 1,7s | 2,6s | 2,2s (p95 59s — gồm quãng chờ 429) |

\* Câu trượt duy nhất toàn lượt là **T05 lỗi tầng vận chuyển** (`__ERROR__ ReadError`,
không phải model bịa — kiểm bằng `jq` trên file kết quả). 4 trap còn lại: 3 từ chối,
1 cải chính tiền đề. Về thực chất long_context đạt **71/71 câu chấm được**.

File kết quả: `bench/results/20260823-162747-long_context-ff351cb-EXP-005-long-context.json`
(baseline: `20260823-123509-graphrag-68371df-EXP-004-moc-de-v2.json`).

## Gate (hình thức, giữa hai HỆ khác nhau)

`--gate <graphrag lượt 1> <long_context>` in **FAIL, exit 2** — đúng một hàng hồi quy:
Bẫy tiền đề −20,0 (biên 0,0), tức chính câu T05 lỗi vận chuyển nêu trên. Mọi hàng khác
✅ vượt biên (ANSWER RECALL +84,2, biên 5,3) hoặc ⚠️ trong biên. Theo luật gate, sổ này
không dùng chữ "cải thiện"; và gate giữa hai hệ khác nhau vốn không phải phép giữ/bỏ —
phép đọc chính của thí nghiệm này là bảng so ba hệ ở trên.

## Phán quyết giả thuyết

**ĐÚNG, vượt xa dự đoán:** answer_recall 100,0% — vượt no_retrieval +76,3 và graphrag
+84,2, đều quá biên ±5,3 hàng chục lần. Nhóm P đạt 6/6 (dự đoán ≥4/6). Corpus chứa đủ
đáp án cho mọi câu của đề v2 và model đọc được hết.

## Hệ quả cho kiến trúc

1. **Khoảng cách 100% ↔ 15,8% là thiệt hại thuần của khâu truy xuất hiện tại** — không
   đổ được cho tài liệu thiếu, model yếu, hay đề khó. Mọi công sức tiếp theo dồn vào
   tầng truy xuất là đúng chỗ.
2. Mọi kiến trúc sau này (vector, vector+graph-expand) được chấm bằng "% của trần
   100%", không so mù với nhau.
3. Long_context **không phải hướng sản phẩm**: mỗi câu tốn ~100k token input (72 câu
   dính 429 liên tục, phải chờ-thử-lại), không trả nguồn (grounded 0), và chỉ đứng vững
   khi corpus ≤ context — corpus thật sẽ lớn hơn. Nhưng với corpus cỡ này, mọi hệ
   truy xuất đạt dưới ~90% đều phải tự vấn: nó đang thêm giá trị gì so với nhét cả kho?

## Điều kiện đo

- Model `gemini-3.5-flash-lite`, temperature 0 (bị model bỏ qua — cảnh báo langchain),
  corpus 23 file ~336k ký tự tại `CORPUS_PATH`, đề v2 72 câu đóng băng 2026-08-23.
- Code đo tại `ff351cb` (nhánh `exp/005-long-context`); không đụng service nào, không
  cần Docker (adapter gọi thẳng API).
- Một lượt đo duy nhất — biên nhiễu của riêng long_context chưa đo; đọc chênh lệch
  bằng biên đã đo của graphrag (`bench/noise.json`, v2). Với chênh +84,2 trên biên
  ±5,3, kết luận không nhạy với lựa chọn này.

**Học được:** → [[tran-long-context-truoc-khi-xay-retrieval]]
