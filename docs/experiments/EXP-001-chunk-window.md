# EXP-001 — chunk-window

**Ngày:** 2026-08-16 (ghi ngược) · **Mức:** A · **Nhánh:** `fix/cypher-generation-quality`

**Giả thuyết:** cửa sổ chunk hiện tại cắt mất quan hệ ở chỗ nối giữa hai chunk; cửa sổ
lớn hơn sẽ giảm phần mất đó.

**Cách đo:** `services/ingest-service/bench_chunk_model.py` — trích trên một file, so
với mốc "một cửa sổ chứa cả tài liệu" (theo định nghĩa thì mốc này không thể mất quan hệ
vì biên). Ba chỉ số khách quan không cần mốc: tỉ lệ cạnh mồ côi, tỉ lệ quan hệ ngoài từ
vựng đóng, số id gần trùng.

**Trạng thái:** chưa có số nào được ghi lại. Thí nghiệm chạy trước khi có thủ tục này;
kết quả in ra terminal rồi mất — đây chính là vấn đề mà thủ tục
[cải tiến có đo](../../.claude/skills/measured-improvement/SKILL.md) sinh ra để chặn.

**Việc tiếp theo:** chạy lại `bench_chunk_model.py`, điền bảng trước–sau vào đây. Nếu
kết quả dẫn tới đổi `chunk_size` trong code chính thì phải xác nhận bằng mức B trước khi
commit.

**Ghi chú:** bản nháp rút gọn `sweep_tmp.py` đã xoá (2026-08-21) — chế độ `--sweep` của
`bench_chunk_model.py` thay thế nó hoàn toàn.
