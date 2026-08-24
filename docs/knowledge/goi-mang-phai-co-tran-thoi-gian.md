# Mọi lời gọi mạng trong bộ đo phải có trần thời gian

Một lượt đo EXP-006 treo **6 giờ 38 phút với 1,2 giây CPU** — đúng một request
embedding không bao giờ trả lời, và client google sẵn sàng chờ vô hạn. Không có
timeout thì một request hỏng biến thành một buổi đo mất trắng, và người ngoài nhìn
vào không phân biệt được "đang chạy chậm" với "đã chết": process vẫn sống, không log,
không lỗi.

Retry khi 429 (trần theo phút) và timeout khi treo là hai bệnh khác nhau, cần cả hai:
429 là "chờ một chút rồi thử lại" (đã học ở EXP-005), treo là "cắt và tính câu đó là
lỗi vận chuyển" — runner đã biết cách xử phần còn lại (câu lẻ cho qua, hàng loạt thì
chặn ghi).

**Áp dụng:** Viết adapter/bộ đo mới thì bọc mọi lời gọi mạng bằng `asyncio.wait_for`
(hoặc timeout của client) NGAY TỪ ĐẦU, kể cả đường embedding chạy trong thread; đừng
đợi nó treo một lần mới thêm. Kiểm nhanh một process nghi treo: so `etime` với
`cputime` — sống lâu mà CPU gần 0 là đang chờ I/O vô hạn, không phải đang làm việc.

**Từ:** [EXP-006](../experiments/EXP-006-vector-baseline.md)
