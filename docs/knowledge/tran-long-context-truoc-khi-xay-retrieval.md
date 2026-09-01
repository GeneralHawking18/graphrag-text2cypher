# Đo trần long-context trước khi xây bất kỳ tầng truy xuất nào

Điểm của một hệ retrieval đứng một mình không chẩn đoán được gì: graphrag 15,8% có thể
do tài liệu thiếu, model yếu, đề khó, hay khâu truy xuất vứt mất thông tin — bốn bệnh
bốn thuốc khác nhau. Với corpus nhỏ hơn cửa sổ context, có một phép đo rẻ tách bạch
chúng: nhét nguyên văn cả corpus vào prompt và chạy đúng bộ đề đó.

Trên corpus mlops (~100k token, 23 file), phép đo này ra 100,0% answer_recall
(71/71 câu chấm được, 0% bịa) trong khi graphrag đạt 15,8% — tức tài liệu chứa đủ đáp
án cho mọi câu, model đọc được hết, và toàn bộ khoảng cách là thiệt hại của khâu
truy xuất. Không còn chỗ đổ lỗi cho dữ liệu hay model.

Hai lỗi vận chuyển gặp khi đo, lần sau khỏi vấp: gemini trả `content` dạng list block
(phải bóc `text`, không lưu repr), và lượt gọi ~100k token dính trần token-mỗi-phút
liên tục (429 phải chờ-thử-lại, không phải "câu hỏng" — lượt đầu mất 23/72 câu vì
thiếu retry).

**Áp dụng:** Trước khi xây hoặc sửa một tầng truy xuất, đo trần long-context trên cùng
bộ đề (nếu corpus ≤ context); mọi phương án sau đó chấm bằng "% của trần" và mọi
khoảng cách dưới trần quy cho khâu truy xuất, không đoán mò chỗ khác. Hệ nào đạt thấp
hơn trần nhiều mà đắt hơn nhét-cả-kho thì phải tự biện minh.

**Bổ sung (EXP-006):** vector RAG top-5 thô nhất đã với tới 92% của trần này, và phần
thiếu dồn đúng vào câu xuyên tài liệu (62,5%) — trần không chỉ chấm điểm, nó chỉ chỗ
cho kiến trúc kế tiếp nhắm vào.

**Từ:** [EXP-005](../experiments/EXP-005-long-context.md) · [EXP-006](../experiments/EXP-006-vector-baseline.md)
