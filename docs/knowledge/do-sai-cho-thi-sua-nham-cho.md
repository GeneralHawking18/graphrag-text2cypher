# Đo sai chỗ thì sửa nhầm chỗ

Chỉ số có sẵn dễ tin hơn nó đáng được tin. `bench_chunk_model.py` đã tính sẵn
`orphan_pct` — tỉ lệ cạnh trỏ tới thực thể không khai báo — và cái tên đó nghe đúng hệt
thứ cần biết: bao nhiêu cạnh bị mất lúc lưu. Cả một thí nghiệm suýt dựng lên trên nó.

Nhưng chỉ số ấy đo trên **đầu ra của tầng trích xuất**, còn cạnh rơi hay không là chuyện
quyết định ở **tầng ghi**. Hai chỗ đó không giống nhau, và ở repo này chúng lệch nhau
theo hai hướng ngược chiều cùng lúc:

- `orphan_pct` đối chiếu đầu mút với node khai báo trong *cùng chunk*. Nhưng đường ghi
  gom node của cả lượt nạp rồi ghi hết node trước, cạnh sau — đầu mút ở chunk khác vẫn
  khớp được. Nó **thổi phồng** phần mất.
- `orphan_pct` so bằng chuỗi đã hạ chữ thường. Nhưng mapper khớp bằng chuỗi **thô**. Nó
  **giấu** đúng biến thể hoa/thường là nguyên nhân thật.

Sai một hướng thì con số còn dùng được như chặn trên hoặc chặn dưới. Sai hai hướng ngược
nhau thì cả dấu lẫn độ lớn đều vô nghĩa, mà bảng in ra vẫn gọn gàng như thường.

Cái chữa không đắt: trước khi tin một chỉ số về "X có xảy ra không", đọc **đoạn code
thực sự quyết định X**, chứ không đọc đoạn sinh ra dữ liệu đầu vào cho nó. Ở đây là
`_EDGE_MERGE` và thứ tự ghi trong `save_graph` — mười phút đọc, và nó bác bỏ giả thuyết
trước khi tốn một lượt gọi LLM nào.

Hệ quả thứ hai, ít rõ hơn: khi phép đo cuối cùng cũng đúng, nó tìm ra một vấn đề **khác**
vấn đề ban đầu. Cạnh rơi: 0. Nhưng thực thể bị cắt đôi vì id khác hoa/thường: 17 nhóm.
Cùng một nguyên nhân gốc (id không được chuẩn hoá), biểu hiện ở chỗ khác hẳn, và nếu cứ
đo bằng chỉ số cạnh-rơi thì kết luận sẽ là "không có vấn đề gì".

**Áp dụng:** trước khi nhận một chỉ số có sẵn làm bằng chứng, đọc đoạn code quyết định
điều mà chỉ số ấy khẳng định, và kiểm hai câu — nó so **cùng phạm vi dữ liệu** mà
production so không, và nó so **cùng phép so sánh** (thô hay đã chuẩn hoá) mà production
dùng không. Lệch một trong hai thì sửa chỉ số trước, đừng sửa hệ.

**Từ:** [EXP-002](../experiments/EXP-002-entity-id-exact-match.md)
