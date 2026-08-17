# EXP-002 — entity-id-exact-match

**Ngày:** 2026-08-17 · **Mức:** A · **Nhánh:** `exp/002-entity-id-exact-match`

**Giả thuyết:** cạnh bị bỏ im lặng lúc lưu là cạnh có `source_id`/`target_id` không khớp
chính xác từng ký tự id của bất kỳ node nào trong cùng lượt nạp; phần lớn số đó chỉ khác
biến thể hoa/thường/khoảng trắng, nên chuẩn hoá id ở tầng mapper sẽ hạ tỉ lệ cạnh mất
xuống dưới một nửa mà không làm tăng số thực thể bị gộp sai.

**Thay đổi:** không có. Giả thuyết bị bác bỏ ở bước đo, trước khi sửa code chính.

## Giả thuyết đầu tiên đã sai trước cả khi đo

Bản đầu của thí nghiệm này định phân giải đầu mút theo hợp các node của cùng tài liệu.
Đọc đường ghi thì thấy đó là **no-op**: `nodes.py:58-96` gom node và cạnh của *cả lượt
nạp* vào một `KnowledgeGraphEntity`, rồi `neo4j_repository.py:98` ghi **hết node trước,
cạnh sau**. Đầu mút khai báo ở chunk bất kỳ đã `MATCH` được rồi.

Kéo theo: `orphan_pct` của `bench_chunk_model.py --sweep` không đo cái nó tưởng. Nó đối
chiếu theo *từng chunk* (thổi phồng phần mất) và so bằng `norm()` đã hạ chữ thường
(giấu đúng biến thể hoa/thường là nguyên nhân thật). Hai sai lệch ngược hướng nhau nên
cả dấu lẫn độ lớn đều không dùng được. Đây là lý do phải thêm chế độ đo mới thay vì
dùng lại con số sẵn có như §8.3 spec ingest-01 chỉ định.

## Cách đo

`bench_chunk_model.py --extract` gọi LLM một lần trên toàn corpus bằng đúng
`LocalMarkdownLoader` + `GeminiChunkExtractor` của production, lưu cache JSON giữ id
**thô**. `--resolve` chấm các chiến lược phân giải trên cache với 0 lượt gọi. Nhờ tách
hai pha, cặp trước–sau nằm trên **cùng một tập cạnh** thay vì hai lượt trích lẫn cả
nhiễu của model.

- Corpus: `CORPUS_PATH` — 23 file, 115 chunk, vân tay `dac3af119225bca7`
- Băm: trần 6000, sàn 1500, chồng 200 (đúng `settings`)
- Model: `google_genai:gemini-3.5-flash-lite`, 0 chunk lỗi, 387s
- Cache: `services/ingest-service/bench_out/EXP-002-extract-flash-lite.json`

## Kết quả — 492 cạnh, 527 id thô

| Chỉ số | `exact` (HEAD) | `canonical` | Δ | Đọc |
|---|---|---|---|---|
| cạnh rơi im lặng (I3) | **0** | **0** | 0 | ❌ không có gì để cải thiện |
| tỉ lệ rơi | 0,0% | 0,0% | 0,0 | ❌ |
| cứu được nhờ chuẩn hoá | — | 0 cạnh | — | ❌ |

| Chỉ số khách quan | Số đo |
|---|---|
| nhóm id trùng khoá danh tính (I1) | **17 nhóm**, gộp bớt 17/527 id thô (3,2%) |
| trong đó gộp đúng / gộp sai (kiểm tay cả 17) | **17 / 0** |
| `blocked_code_identifier` | 0 |
| `plural_candidates` | 7 cặp |
| loại quan hệ / ngoài từ vựng đóng (I2) | 14 / **0** |

**Phán quyết:** giả thuyết SAI. Không sửa code chính.

Biên cải thiện của việc chuẩn hoá id *ở phía cạnh* bằng đúng không, vì hai cơ chế đã có
cộng lại là thừa đủ: nguyên tắc 4 của prompt buộc mọi đầu mút phải nằm trong danh sách
nodes của cùng chunk, **và** tập đối chiếu là node của cả lượt nạp. Chỉ cần một trong
hai đúng là cạnh không rơi — nên sửa mapper cũng không cứu được cạnh nào.

## Cái phép đo tìm ra thay vào đó

17 nhóm phân mảnh danh tính là **có thật** và chưa được xử lý:

```
dbt/Dbt   NumPy/Numpy   PyTest/Pytest   TF-IDF/TfIdf   SnowFlake/Snowflake
Isort/isort   Flake8/flake8   HyperOpt/Hyperopt   SciBert/Scibert
Model Deployment/ModelDeployment   GPT 4/GPT-4   Monitoring-Ml/Monitoring-ml
.pre-commit-config.yaml/Pre-commit-config.yaml   ...
```

Chúng không làm *rơi* cạnh — chúng *cắt đôi thực thể*, mỗi biến thể giữ một phần số
cạnh. Đúng hại mà spec ingest-01 §1 mô tả qua ca `MLflow`/`MLFlow`. Nghĩa là I1 đáng
làm, nhưng lý do đáng làm **không phải** I3, và đo bằng chỉ số cạnh-rơi thì sẽ kết luận
nhầm là không cần làm.

Con số cũng cập nhật chỗ spec ghi "chưa kiểm chứng": §1 nói 38 nhóm / 80 node, nhưng đó
là graph do code ba phiên bản trước ghi ra. Trên HEAD, cùng corpus, còn **17 nhóm / 34
node** — phần siết prompt ở `c6ffdb4` đã lấy được quá nửa. `blocked_code_identifier = 0`
nghĩa là luật giữ `_` cho định danh mã nguồn chưa phải dùng tới lần nào trên corpus này.

## Chưa đo được: `gemini-3.6-flash`

Định chạy lượt thứ hai bằng chính model ingest của production để tách "trôi danh tính do
model" khỏi "do tầng lưu trữ". Không chạy được: free tier cho **20 lượt/ngày** cho model
đó (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`, `quotaValue: 20`). Lượt trích
hỏng từ chunk 21, 39 chunk lỗi trước khi bị dừng tay.

Nên mọi con số ở trên nói về `flash-lite`, và **chưa biết** `gemini-3.6-flash` có ít
nhóm phân mảnh hơn không. Cần nói rõ vì `c6ffdb4` đo được flash-lite kém hơn ở recall
cặp (0,77–0,92 so với 1,00), nên nó cũng có thể trôi danh tính nhiều hơn.

Hệ quả rộng hơn, phải sửa vào spec: ngân sách §8.2 (3 lượt × 115 = 345 lượt gọi) **không
khả thi** với `gemini-3.6-flash` trên free tier — một lượt cũng không.

## Chưa làm vì bị chặn

Mức B không chạy được: `bench/results/` rỗng nên chưa có mốc, và Docker daemon tắt. Theo
bước 2 của thủ tục thì không được sửa code chính. Không có thay đổi nào cần mức B ở thí
nghiệm này (giả thuyết đã chết ở mức A), nhưng cái chặn vẫn còn nguyên cho thí nghiệm
sau.

Bốn file `descriptions` gộp đang nằm ở `stash@{0}`, tách ra để mốc không bị nhiễm. Nó
mang sẵn một vi phạm I7 đã biết — `[-5..]` vứt mô tả cũ mà không đếm — nên đừng khôi
phục nguyên trạng.

**Học được:** → [[do-sai-cho-thi-sua-nham-cho]] · [[cache-thung-xac-nhan-gia-thuyet]]
