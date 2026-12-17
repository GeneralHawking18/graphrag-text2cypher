# EXP-006 — vector-baseline

**Ngày:** 2026-08-24 · **Mức:** B · **Nhánh:** `exp/006-vector-baseline`

**Giả thuyết:** Vector RAG top-5 mẩu (~350 từ/mẩu, embedding `gemini-embedding-001`)
trên đề v2 đạt ≥70% answer_recall — vượt `graphrag` (15,8%) quá biên ±5,3 — và
`grounded_recall` lần đầu > 0.

**Vì sao đo TRƯỚC khi xây thật:** EXP-005 chốt trần 100%; câu hỏi còn lại là kiến trúc
rẻ nhất (vector-thuần, tài liệu Microsoft gọi là *basic search*) với tới bao nhiêu phần
của trần — con số này quyết định spec ingest-02 (kho vector Qdrant) đáng xây đến đâu và
graph còn chỗ đứng nào.

**Thay đổi:** `bench/adapters.py` — cài thật `VectorRagAdapter` (trước là placeholder
chờ Qdrant), TỰ CHỨA trong bench: `chunk_corpus` cắt corpus thành 145 mẩu ~350 từ (theo
vai trò "đơn vị tìm kiếm" của spec ingest-02, đoạn quá khổ tự cắt theo từ), embed một
lần theo lô (`embed_lo`, chờ-thử-lại 429), mỗi câu hỏi lấy top-5 mẩu theo cosine, prompt
kèm header file nguồn + chỉ dẫn từ chối. **Adapter đầu tiên trả `sources`** — cột
grounded sống. Kèm một vá quan trọng cho cả bộ đo: `ainvoke_retry` và mọi lời gọi
embedding có **trần thời gian** (`asyncio.wait_for`) — lượt chạy đầu của thí nghiệm này
treo 6h38m với 1,2s CPU vì đúng một request mạng không bao giờ trả lời.

## Kết quả — `--compare-systems`, đề v2 (72 câu, 0 lỗi vận chuyển)

| Chỉ số | no_retrieval | graphrag | **vector** | long_context (trần) |
|---|---|---|---|---|
| Một bước | 7,7% | 11,5% | **88,5%** | 100,0% |
| Nhiều bước ★ | 58,3% | 25,0% | **100,0%** | 100,0% |
| Xuyên tài liệu ★★ | 37,5% | 0,0% | **62,5%** | 100,0% |
| Tổng quan | 50,0% | 66,7% | **100,0%** | 100,0% |
| Ngoài phạm vi | 46,7% | 100,0% | **100,0%** | 100,0% |
| Bẫy tiền đề | 60,0% | 100,0% | **100,0%** | 80,0%* |
| **ANSWER RECALL** | 23,7% | 15,8% | **92,1%** | 100,0% |
| Tỉ lệ bịa | 53,3% | 0,0% | **0,0%** | 0,0% |
| CÓ NGUỒN (grounded) | 0,0% | 0,0% | **88,0%** | 0,0% (theo cấu tạo) |
| Độ trễ p50 | 1,7s | 2,6s | **1,7s** | 2,2s |

\* 80% của long_context ở trap là câu T05 lỗi vận chuyển của lượt EXP-005, không phải bịa.

File kết quả: `bench/results/20260824-214529-vector-5488e95-EXP-006-vector-baseline.json`
(baseline khai trong file: mốc chuỗi EXP-005 long_context).

## Gate so với TRẦN (long_context → vector)

**FAIL, exit 2** — theo đúng luật, sổ này không dùng chữ "cải thiện". Ba hàng hồi quy
so với trần, và chúng chỉ đích danh chỗ vector-thuần còn thiếu:

| Hàng hồi quy | Chênh | Câu trượt |
|---|---|---|
| Xuyên tài liệu | −37,5 | C02, C03, C04 — mỗi câu thiếu đúng 1 chuỗi: top-5 mẩu không phủ đủ CẢ HAI file nguồn |
| Một bước | −11,5 | F06 (thiếu 2 chuỗi), P01, P02 — mẩu chứa đáp án không lọt top-5 theo cosine |
| ANSWER RECALL | −7,9 | hệ quả của hai hàng trên |

(Bẫy tiền đề +20 chỉ là T05 hết lỗi vận chuyển; CÓ NGUỒN +88,0 là cột mới sống.)

## Phán quyết giả thuyết

**ĐÚNG:** 92,1% ≥ 70%; vượt graphrag +76,3 (biên ±5,3); grounded_recall 88,0% > 0.
Vector-thuần tự chứa — chưa Qdrant, chưa rerank, chưa tinh chỉnh k — đã đạt **92% của
trần** với chi phí ~5 mẩu/câu (so với nhét cả corpus ~100k token/câu của trần).

## Hệ quả cho kiến trúc

1. **Xây kho vector thật (spec ingest-02) là đáng tiền** — kiến trúc này đã chứng minh
   92% trần bằng bản thô nhất. Con đường chính của chat-service: vector + nguyên văn +
   trả nguồn.
2. **Chỗ đứng còn lại của graph rất cụ thể: nhóm xuyên tài liệu (62,5% so với trần
   100%)** — đúng giả thuyết nền của GraphRAG. Phương án `vector+graph-expand` chỉ cần
   chứng minh nó kéo cross_doc lên mà không phá các nhóm khác; gate hiện có đủ sức bắt
   điều đó. Ngoài cross_doc, graph hiện không còn nhóm nào để đóng góp — vector đã kịch
   trần 4/6 nhóm.
3. grounded 88,0% < recall 92,1%: vài câu đúng nhưng dẫn file khác-mà-cũng-đúng (dữ kiện
   xuất hiện ở nhiều file — ghi chú đã nêu ở EXP-004). Đọc cột này với chú thích đó.

## Điều kiện đo

- Model trả lời `gemini-3.5-flash-lite`; embedding `gemini-embedding-001` (3072 chiều);
  k=5; 145 mẩu ~350 từ; corpus 23 file tại `CORPUS_PATH`; đề v2 72 câu đóng băng
  2026-08-23.
- Code đo tại `5488e95` (nhánh `exp/006-vector-baseline`); không đụng service, không
  Docker. Một lượt đo; biên nhiễu riêng của vector chưa đo — đọc bằng biên graphrag
  (`bench/noise.json`, v2); với chênh +76,3 trên biên ±5,3, kết luận không nhạy.
- Lượt chạy đầu (trước vá timeout) treo 6h38m và bị kill — không có file kết quả nào
  của lượt đó; lượt ghi ở trên là lượt chạy sạch duy nhất.

**Học được:** → [[goi-mang-phai-co-tran-thoi-gian]] · bổ sung vào
[[tran-long-context-truoc-khi-xay-retrieval]]: vector-thuần với tới 92% trần, phần
thiếu dồn đúng vào câu xuyên tài liệu.
