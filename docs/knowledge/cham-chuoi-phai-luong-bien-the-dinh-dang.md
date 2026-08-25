# Chấm bằng so khớp chuỗi phải lường biến thể định dạng

Câu P02 hỏi bộ từ vựng tokenizer có bao nhiêu mục. Đề nhận `31090` hoặc `31.090`.
EXP-006 model trả lời **"có 31,090 mục"** — đúng, nhưng viết số kiểu dấu phẩy — và bị
chấm trượt. EXP-007 cùng câu hỏi, model viết "31090" — đạt. Cùng một hệ, cùng dữ kiện,
pass/fail xoay theo cách LLM định dạng số hôm đó.

Chấm tất định bằng so khớp chuỗi vẫn là lựa chọn đúng (tái lập được, không tốn lượt
gọi), nhưng nó có một hợp đồng ngầm: **người soạn đề phải liệt kê đủ biến thể mà một
câu trả lời đúng có thể mang**. Số là chỗ dễ quên nhất — `31090` / `31.090` / `31,090`
/ "31 090" đều là một con số.

Cái giá của false negative không phải là mất một điểm — là **chẩn đoán nhầm tầng**:
EXP-006 xếp P02 vào nhóm "trượt do truy xuất" trong khi mẩu chứa đáp án đứng hạng 1
ngay từ đầu; suýt nữa công sửa tầng truy xuất được chi cho lỗi của khâu chấm. Cùng họ
với [[do-sai-cho-thi-sua-nham-cho]]: trước khi đổ lỗi cho tầng nào, mở file kết quả
đọc **câu trả lời thật** của từng câu trượt — một phút đọc loại được cả một giả thuyết.

**Áp dụng:** khi soạn/soát đề (v3 trở đi), rà mọi `expect_*` chứa con số và thêm đủ
biến thể dấu ngàn; khi phân tích câu trượt, việc đầu tiên là đọc `answer` trong file
kết quả, không phải nhìn nhãn nhóm.

**Từ:** [EXP-007](../experiments/EXP-007-k-sweep.md)
