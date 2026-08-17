# Dữ liệu đo bị thủng thì nó xác nhận giả thuyết của bạn

Lượt trích bằng `gemini-3.6-flash` hỏng 39/115 chunk vì hết hạn mức free tier. Cache đó
suýt được đem đi chấm, và nếu chấm thì nó sẽ in ra một bảng số gọn gàng nói rằng **có**
cạnh rơi im lặng — đúng cái EXP-002 đang muốn chứng minh.

Cơ chế đáng nhớ hơn ca cụ thể. Chunk hỏng không chỉ mất phần dữ liệu của nó; nó rút luôn
phần **khai báo node** của nó khỏi tập đối chiếu. Cạnh hoàn toàn lành ở một chunk khác,
trỏ tới một node vốn được khai báo trong chunk đã hỏng, bỗng thành cạnh mồ côi. Số lỗ
càng nhiều thì "bằng chứng" càng mạnh:

```
đủ dữ liệu:  nodes=[Ray, Kubernetes]  edge Ray->Kubernetes   -> 0 cạnh rơi
thiếu 1 chunk: nodes=[Ray]            edge Ray->Kubernetes   -> 1 cạnh rơi
```

Cùng một cạnh, kết luận lật ngược. Và nó lật về đúng phía mình đang muốn tin — phía khó
nghi ngờ nhất. Một phép đo hỏng ngẫu nhiên thì gây nhiễu và dễ thấy; phép đo hỏng **có
hướng** thì trông y hệt một khám phá.

Cùng loại lỗi mà bất biến I7 của spec ingest-01 sinh ra để chặn ("không có gì bị loại bỏ
trong im lặng"), chỉ khác là lần này nó nằm trong chính dụng cụ đo chứ không nằm trong
hệ được đo. Không có lý do gì để nghĩ code đo miễn nhiễm với những khuyết tật mà nó đi
tìm — nó thường ít test hơn, ít người đọc hơn, và không ai kiểm chứng đầu ra của nó.

**Áp dụng:** mọi phép đo lấy dữ liệu theo lô phải ghi số lô hỏng, và bước chấm điểm phải
**từ chối chạy** khi số đó khác 0 thay vì chỉ cảnh báo — một dòng cảnh báo trong terminal
không sống sót nổi tới lúc con số vào sổ. Kèm theo là cầu dao dừng sớm khi lô hỏng liên
tiếp: hết hạn mức thì mọi lô còn lại đều hỏng, chạy tiếp chỉ để sinh thêm rác.

**Từ:** [EXP-002](../experiments/EXP-002-entity-id-exact-match.md)
