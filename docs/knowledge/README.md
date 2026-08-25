# Bài học

Kiến thức rút ra từ các thí nghiệm, tách riêng vì vòng đời khác: một thí nghiệm thất bại
vẫn để lại bài học đúng, và một bài học thường được nhiều thí nghiệm sau tham chiếu tới.

Mỗi bài học một file, viết văn xuôi ngắn có lý do — người đọc chính là người dùng sau vài
tháng, ngang với Claude. Kết bằng dòng **Áp dụng:** nói rõ lần sau làm gì khác đi, và
dòng **Từ:** trỏ về thí nghiệm sinh ra nó.

- [Đo sai chỗ thì sửa nhầm chỗ](do-sai-cho-thi-sua-nham-cho.md) — chỉ số có sẵn đo đầu ra
  của tầng trích xuất, còn cạnh rơi hay không thì tầng ghi quyết định.
- [Dữ liệu đo bị thủng thì nó xác nhận giả thuyết của bạn](cache-thung-xac-nhan-gia-thuyet.md)
  — lô hỏng làm phép đo sai **có hướng**, và hướng đó luôn là hướng bạn muốn tin.
- [`docker compose up` không phải là code HEAD](image-cu-khong-bao-loi.md) — image cũ
  chạy im lặng; hai đường đo độc lập là thứ bắt được nó.
- [Điểm tuyệt đối nghĩa là thước hết đo](diem-tuyet-doi-la-thuoc-het-do.md) — hệ đạt
  100% thì bench hết khả năng phân biệt; việc tiếp theo là làm thước dài hơn, không
  phải đo tiếp.
- [Chấm bằng so khớp chuỗi phải lường biến thể định dạng](cham-chuoi-phai-luong-bien-the-dinh-dang.md)
  — "31,090" bị chấm trượt làm EXP-006 chẩn đoán nhầm tầng; đọc câu trả lời thật trước
  khi đổ lỗi cho tầng nào.
