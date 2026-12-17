# `docker compose up` không phải là code HEAD

Giao thức đo của spec ingest-01 §8.1 nói mốc phải là "code HEAD hiện tại + DB rỗng +
toàn bộ corpus". Hai vế sau có lệnh cụ thể; vế đầu thì không, vì ai cũng ngầm hiểu là
`docker compose up -d` sẽ chạy code trong repo.

Nó không chạy. `up` chỉ build khi image chưa tồn tại. Image đã có thì nó dùng lại, bao
nhiêu tuổi cũng dùng. Đo thật trên máy này lúc chuẩn bị mốc: `ingest-service` build
05/08, `chat-service` build 03/08 — tức cũ 13 và 15 ngày, và cả hai đều **trước** commit
`b552324` vốn đã siết từ vựng quan hệ, thêm sàn kích thước chunk và vá schema 21.300
token. Mốc suýt được đo trên đúng những khuyết tật mà commit đó đã sửa xong từ lâu, rồi
mọi cải tiến sau đó sẽ được ghi công oan.

Không có gì báo. Container `Started`, healthcheck xanh, API trả lời bình thường. Thứ duy
nhất lộ ra là một con số lệch: lượt nạp báo **480 chunk** trong khi phép đo cục bộ trên
cùng 23 file cho 115. Bắt được là nhờ tình cờ có số đối chiếu — không có nó thì 480 chỉ
là một con số vô hại trôi qua trong log.

Đó mới là điểm đáng nhớ: cái cứu tình huống này không phải sự cẩn thận, mà là **đã có
sẵn một con số cùng đại lượng đo bằng đường khác**. Hai đường đo độc lập cho cùng một
đại lượng là cách rẻ nhất để bắt loại lỗi mà bản thân hệ không tự báo được.

**Áp dụng:** thêm `docker compose build` vào giao thức đo trước mỗi lượt mốc, và sau khi
container lên thì xác minh **một hằng số quan sát được** của code mới thật sự đang chạy —
`grep` một tham số trong container, hoặc đối chiếu một con số như số chunk với phép đo
cục bộ. "Container đã Started" không chứng minh gì về phiên bản code bên trong.

**Từ:** [EXP-003](../experiments/EXP-003-moc-he-thong.md)
