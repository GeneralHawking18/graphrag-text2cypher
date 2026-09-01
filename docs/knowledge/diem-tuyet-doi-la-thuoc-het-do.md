# Điểm tuyệt đối nghĩa là thước hết đo, không phải hệ hết lỗi

Vector k=10 đạt 100% mọi cột trên đề v2 — recall, cross_doc, grounded, từ chối, bẫy.
Phản xạ đầu tiên là ăn mừng; kết luận đúng là **cái thước vừa ngắn hơn cái hệ**. Một
bench mà hệ đang có đạt điểm tuyệt đối thì từ thời điểm đó mù: không so được hai kiến
trúc (mọi ứng viên tử tế đều 100%), không thấy được cải tiến tiếp theo đóng góp gì, và
tệ nhất là không bắt được hồi quy nhỏ — mọi thứ trông "vẫn 100%" cho tới khi vỡ to.

Vì sao đề v2 dễ đến vậy lại đo được, không phải đoán: kho chỉ 145 mẩu nên top-10 đã là
7% cả kho — cosine gần như không thể trượt; và đề soạn từ chính tài liệu nên câu hỏi
trùng từ vựng cao với đoạn chứa đáp án. Cả hai điều kiện này kho tài liệu thật đều
không có: kho thật lớn hơn nhiều lần (top-10 < 1% kho) và người dùng thật không hỏi
bằng từ của tài liệu.

Muốn làm thước dài hơn thì làm khó **đúng kiểu kho thật sẽ khó**, không phải soạn câu
đánh đố: (1) corpus lớn hơn ~10× — độ khó truy xuất tăng tự nhiên mà không sửa câu nào;
(2) câu kiểu cosine mù — từ vựng câu hỏi không trùng đáp án (như P01 hỏi "phiên bản
nào" mà đáp án là dòng `pip install`), xuyên 3+ file, câu tổng hợp "liệt kê tất cả".

**Áp dụng:** trước khi mở thí nghiệm retrieval mới, nhìn điểm của hệ đương nhiệm trên
bench: nếu đã ≥ trần hoặc chạm 100%, việc đầu tiên là làm bench khó hơn — mọi phép đo
trên thước bão hòa đều vô nghĩa bất kể thay đổi hay ho đến đâu.

**Từ:** [EXP-007](../experiments/EXP-007-k-sweep.md)
