# Kiến trúc ingest — bản tổng

> Tài liệu này chốt những quyết định **xuyên suốt cả ba spec** triển khai. Spec nào mâu
> thuẫn với tài liệu này là spec sai, không phải tài liệu này sai.
>
> Ba spec: [làm sạch](2026-08-12-ingest-graph-invariants-design.md) →
> [hai kho](2026-08-12-chunk-store-provenance-design.md) →
> [gộp trùng](2026-08-12-entity-resolution-design.md).
>
> Nền lý thuyết: [GRAPHRAG.md](../../GRAPHRAG.md). Nguồn phương pháp 8 bước:
> [graph_knowledge_demo.html](../../graph_knowledge_demo.html).

## 1. Đích đến

Pipeline ingest đầy đủ, theo 8 bước của tài liệu nguồn, đã cắt phần không dùng:

| | Bước | Trạng thái cuối | Thuộc spec |
|---|---|---|---|
| 01 | Bóc tách tài liệu | chỉ `.md`; **không** thêm Docling | — |
| 02 | Cắt mẩu riêng cho trích xuất | đo bằng token, tách khỏi mẩu tìm kiếm | 1, 2 |
| 03 | LLM rút bộ ba + **gleaning** | có, kèm số đo quyết định bật/tắt | 1 |
| 04 | **Giải đại từ** | một câu trong prompt | 1 |
| 05 | **Gộp trùng** | `canonical_key` + tầng 2/3/4 | 1, 3 |
| 06 | Thống nhất tên quan hệ | từ vựng đóng 15 tên, có cưỡng chế | 1 |
| 07 | **Gắn xuất xứ** | tới mức **đoạn văn**, qua `chunk_id` | 2 |
| 08 | Nhóm cụm + tóm tắt | **không làm** | — |

Hai bước bị loại và lý do:

- **01 Docling** — corpus hiện tại toàn `.md`. Thêm khi thật sự có PDF/Word.
- **08 Tóm tắt cụm** — tài liệu nguồn tự khuyên bỏ qua cho tới khi đo được người dùng
  hay hỏi câu tổng quan. Chi phí ~1 lượt gọi LLM mỗi thực thể (~640 lượt).

## 2. Năm quyết định ràng buộc mọi spec

### QĐ-1. `key` là danh tính, `id` chỉ để hiển thị

```cypher
MERGE (n:Entity {key: $key})   -- ràng buộc UNIQUE, do canonical_key sinh ra
SET   n.id = $display          -- dạng đẹp cho người đọc và cho prompt
```

Không spec nào được dùng `id` làm khoá. Ràng buộc UNIQUE nằm trên `key`.

Vì sao: `id` do LLM sinh và không ổn định giữa các chunk. Đo tại repo: 38 nhóm / 80
node chỉ khác nhau hoa/thường và dấu nối.

### QĐ-2. Graph không lưu chữ; `chunk_id` là con trỏ

Kho graph lưu **cấu trúc và con trỏ**. Nguyên văn nằm ở kho vector, tra bằng
`chunk_id`. Đi trên graph trả về **danh sách mã đoạn**, không phải văn bản; cầm mã đó
sang kho vector mới lấy chữ.

Hệ quả bắt buộc: đây là con trỏ, **không phải ràng buộc khoá ngoại**. Xoá dữ liệu ở kho
vector mà quên dọn graph sẽ cho con trỏ trỏ vào hư không. Phải có phép đếm định kỳ.

### QĐ-3. Mọi phép gộp phải tách ngược được

Node sinh ra từ việc gộp phải mang:

```json
{"merged_from": ["ent_x9", "ent_y3"], "merge_scores": [0.92, 0.84],
 "merge_method": ["auto", "llm_adjudicated"]}
```

Không có ba trường này thì gộp là một chiều, và một lần gộp nhầm là hỏng vĩnh viễn.
**Đây là điều kiện tiên quyết để cho phép LLM tham gia quyết định danh tính** — không
có nó thì phán đoán không được phép chạm vào graph.

### QĐ-4. LLM đề xuất, hệ thống đảm bảo

Mọi thứ LLM trả về là *đề xuất*. Giữa đề xuất và database luôn có một tầng hợp đồng
xác định. LLM được phép **phán đoán** ở đúng hai chỗ, và cả hai đều bị chặn hai đầu:

| Chỗ | Ràng buộc đầu vào | Ràng buộc đầu ra |
|---|---|---|
| Trích xuất (bước 03) | prompt + structured output | Normalize lọc, mọi thứ bị loại đều được đếm |
| Phân xử gộp (tầng 4) | chỉ dải điểm 0,85–0,95 | ghi `merge_method`, tách ngược được |

### QĐ-5. Không gì bị loại bỏ trong im lặng

Mọi chốt chặn phải đếm phần nó loại đi, và con số phải lên tới HTTP response. Bất biến
này (I7 của spec 1) áp cho cả ba spec.

Đây không phải nguyên tắc trang trí. Nó đã bắt được một lỗi thật trong lúc soạn: mệnh
đề `(coalesce(n.descriptions, []) + $d)[-5..]` âm thầm vứt mô tả cũ, và node `Python`
bậc 41 đang mất ở quy mô lớn mà không ai biết.

## 3. Thứ tự và lý do

```
Spec 1 (làm sạch)  ──►  Spec 2 (hai kho)  ──►  Spec 3 (gộp trùng)
      │                       │                       │
  không cần hạ tầng mới   thêm Qdrant           cần vector từ spec 2
  không cần vector        đụng chat-service      cần graph đã sạch từ spec 1
```

**Vì sao spec 1 trước spec 2.** Spec 2 gắn `chunk_id` vào mọi node và quan hệ. Gắn con
trỏ vào một graph còn 28 nhóm danh tính vỡ chỉ nhân rộng cái vỡ: cùng một thực thể tồn
tại hai node, mỗi node giữ một nửa số con trỏ.

**Vì sao spec 3 sau spec 2.** Tầng 1 (khoanh vùng) và tầng 2 (chấm điểm) đều chạy trên
vector của thực thể. Không có kho vector thì hai tầng đó không tồn tại.

**Vì sao spec 3 sau spec 1, không phải thay thế spec 1.** Đo tại repo: `canonical_key`
xử đúng 37/38 nhóm với **0 lượt gọi LLM**. Gộp trùng 4 tầng là để xử phần `canonical_key`
*không* bắt được — số nhiều, viết tắt, đồng nghĩa. Hai thứ bổ sung nhau, không cạnh tranh.

## 4. Số đo nền, đo tại repo 2026-08-12

Graph 878 node / 912 quan hệ, corpus 23 file Markdown (395 KB).

| Phép đo | Giá trị | Ngưỡng đáng lo (tài liệu nguồn) |
|---|---|---|
| Nút không nối với ai | 138 / 878 = **15,7%** | > 20% — ✅ dưới |
| Tỷ lệ nút trùng nhau | ~**15,7%** | > 10% — ❌ **vượt** |
| Bậc trung bình | 2,5 (p99 = 15,6; max 41) | không có siêu nút — ✅ |
| Số loại quan hệ | **177** | từ vựng đóng chỉ có 15 tên |
| Nhóm `id` trùng theo `canonical_key` | 38 nhóm / 80 node | |
| Cặp `id` khác nhau ở số nhiều | 29 cặp, ≥10% trong đó là thực thể khác nhau | |
| Cặp chia sẻ token, bao hàm nhau | 468, đa số là thực thể khác nhau thật | |

Kết luận: **danh tính là lỗi thật, node cô lập thì không.** Đây là lý do cả ba spec dồn
sức vào danh tính chứ không vào việc tăng số quan hệ.

## 5. Một phép đo đã bác bỏ công thức gốc

Tài liệu nguồn cho công thức tầng 2:

```
0.35 × mặt chữ  +  0.45 × nghĩa  +  0.20 × hàng xóm
```

Chấm thử trên repo, **bỏ số hạng nghĩa** (chưa có vector), chuẩn hoá lại hai số hạng còn
lại, đối chiếu với 72 cặp *nên gộp* và 473 cặp *không nên gộp*:

| | cặp nên gộp | cặp không nên gộp |
|---|---|---|
| Hàng xóm giao = 0 | **81%** | 91% |
| Cả hai đầu bậc ≥ 3 | 9% | 13% |
| Đạt ngưỡng tự gộp ≥ 0,95 | **0** | 0 |

Và các cặp bị chấm **cao nhất** lại toàn là cặp không nên gộp:

```
0,93  lex=0,89  ctx=1,00   'Docker'    <-> 'Docker Compose'
0,93  lex=0,88  ctx=1,00   'Setup.cfg' <-> 'Setup.py'
0,90  lex=0,85  ctx=1,00   'Semi-Structured Data' <-> 'Structured Data'
```

**Trên graph thưa, Jaccard hàng xóm là nhiễu chứ không phải tín hiệu.** Hai node bậc 1
cùng nối tới một node thứ ba cho Jaccard = 1,00 — trùng hợp, không phải bằng chứng.
Tài liệu nguồn ghi đúng điểm mù này: *"yếu khi nút còn mới, chưa có mấy quan hệ"*, nhưng
ví dụ minh hoạ của nó dùng thực thể có láng giềng phong phú.

Hệ quả cho spec 3: **trọng số phải được chấm lại trên chính bộ nhãn này sau khi có
vector**, không bê nguyên `0.35/0.45/0.20`.

## 6. Câu hỏi còn để ngỏ

| Câu hỏi | Trạng thái | Ai trả lời |
|---|---|---|
| Bơm danh sách thực thể vào prompt trích xuất giúp hay hại? | **chưa kết luận** — thí nghiệm 3 nhánh A/B/C bị treo vì hạn mức, hai lượt chạy đầu có nhiễu lớn hơn khoảng cách giữa các nhánh | spec 1 |
| Gleaning có đáng gấp đôi số lượt gọi không? | chưa đo | spec 1 |
| Trọng số tầng 2 đúng cho graph này là gì? | chưa đo, cần vector | spec 3 |
| Bao nhiêu cặp còn lại sau `canonical_key`? | chưa đo, cần lượt nạp sạch | spec 1 → spec 3 |

Bốn câu này **không được đoán** trong spec. Spec nào cần chúng thì ghi rõ là giả định và
nêu cách đo.

## 7. Ngân sách

| Việc | Lượt gọi LLM | Thời gian |
|---|---|---|
| Một lượt nạp đầy đủ, 23 file | ~115 | ~25 phút |
| Thêm gleaning | ×2 → ~230 | ~50 phút |
| Sinh embedding chunk + thực thể (spec 2) | ~115 + ~640 embedding | rẻ, embedding nhanh hơn sinh nhiều lần |
| Phân xử tầng 4 (spec 3) | ~30–50, **một lần** | vài phút |
| Kiểm bất biến I6 (nạp lần hai) | +1 lượt nạp | +25–50 phút |

Nút thắt là **hạn mức request/phút**, không phải token — xem `GRAPHRAG.md` §5. Mọi thiết
kế thêm *lượt gọi* đều đắt; thêm *token* thì gần như miễn phí.
