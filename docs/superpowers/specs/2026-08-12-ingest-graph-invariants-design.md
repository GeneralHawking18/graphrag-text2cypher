# Ingest sạch theo bất biến — thiết kế

> Mọi con số trong tài liệu này đều đo trên chính repo này, tại thời điểm 2026-08-12,
> trên graph 878 node / 912 quan hệ đang nằm trong Neo4j và trên corpus 23 file
> Markdown (395 KB). Chỗ nào chưa kiểm chứng thì ghi rõ "chưa kiểm chứng".
>
> Bối cảnh nền: [GRAPHRAG.md](../../GRAPHRAG.md). Thuật ngữ: [THUAT-NGU.md](../THUAT-NGU.md).

## 1. Vấn đề

Graph sinh ra từ pipeline ingest hiện tại bẩn theo những cách đo được. Đo trên graph
đang có trong Neo4j:

| Triệu chứng | Số đo |
|---|---|
| Nhóm `id` gần trùng (khác hoa/thường, `-`, `_`, `.`) | **38 nhóm / 80 node** |
| Cặp `id` khác nhau chỉ ở số nhiều | **29 cặp** |
| Số loại quan hệ | **177** (từ vựng đóng trong prompt chỉ có 15 tên) |
| Node cô lập, không nối với ai | **138 / 878 = 15,7%** |
| Trung bình số nhãn mỗi node | 2,17; có 20 node từ 4 nhãn trở lên |

Hậu quả cụ thể, lấy từ dữ liệu thật: graph có hai node `MLflow` và `MLFlow`. Node
`MLFlow` giữ đúng ba quan hệ `Microsoft USES MLFlow`, `Facebook USES MLFlow`,
`Databricks USES MLFlow`. Câu hỏi *"những công ty nào dùng MLflow?"* sinh Cypher khớp
`id = "MLflow"` và **trả về không có công ty nào** — mất trọn ba sự thật, không báo lỗi.

### Graph đang đo là dữ liệu cũ

Graph trong Neo4j do code **ba phiên bản trước** ghi ra, không phải code HEAD:

- 878/878 node có `description` dạng chuỗi đơn, 0 node có `descriptions` dạng mảng →
  nạp trước bản `_list_merge`.
- 177 loại quan hệ → nạp trước khi `prompts.py` đóng từ vựng còn 15 tên.

Vì vậy các số ở trên dùng để **mô tả hình dạng vấn đề**, không dùng làm mốc so sánh.
Mốc so sánh được định nghĩa ở [mục 8](#8-giao-thức-đo).

## 2. Phạm vi

`GRAPHRAG.md` §1 phân biệt hai họ GraphRAG. Repo thuộc **họ 1 (Text-to-Cypher)**, và
spec này **giữ nguyên** lựa chọn đó.

**Trong phạm vi:** làm cho pipeline ingest bảo đảm một tập bất biến về chất lượng graph.

**Ngoài phạm vi, và vì sao:**

| Hạng mục | Lý do loại |
|---|---|
| Lưu `:Chunk` văn bản gốc, embedding, tra cứu vector | Thuộc họ 2. Là *thêm năng lực* (recall, dẫn nguồn tới mức đoạn), không phải *làm sạch*. Người dùng đã chọn phạm vi làm sạch. |
| Phát hiện cộng đồng + báo cáo cộng đồng (bước ⑤ Microsoft) | Thuộc họ 2. |
| Nén mô tả bằng LLM (bước ④ Microsoft) | Quyết định có số, xem [mục 6.6](#66-quyết-định-về-bước--nén-mô-tả). |
| Gộp nhãn chồng nhau (`Logging` mang 4 nhãn) | Đo lại: schema đưa cho LLM hiện ~700 token, đã không còn bùng nổ từ khi có `Neo4jSchemaProvider`. Hại còn lại nhỏ, xem [mục 7.3](#73-nhãn-dán-chồng). |

## 3. Nguyên tắc nền

> **LLM đề xuất. Hệ thống đảm bảo.**

Mọi thứ LLM trả về là *đề xuất*. Giữa đề xuất và database có một tầng hợp đồng xác
định, và không có ngoại lệ nào — kể cả những chỗ hôm nay chưa hỏng.

Hệ quả trực tiếp: thiết kế này tổ chức theo **bất biến**, không theo triệu chứng. Ba
lỗi ở mục 1 không phải ba con bug độc lập; chúng là ba bất biến đang bị vi phạm. Cách
tiếp cận theo bất biến bắt được cả lỗi **chưa gặp** — và nó đã chứng minh điều đó ngay
trong lúc soạn spec này:

> `_MAX_DESCRIPTIONS = 5` với mệnh đề `(coalesce(n.descriptions, []) + $description)[-5..]`
> **âm thầm vứt bỏ** các mô tả cũ, không đếm ở đâu cả. Node `Python` có bậc 41, tức
> đang mất mô tả ở quy mô lớn mà không ai biết. Đây là code vốn được coi là đã đúng,
> và chỉ lộ ra khi đối chiếu với bất biến I7.

## 4. Bảy bất biến

| | Bất biến | Chốt chặn |
|---|---|---|
| **I1** | Mỗi thực thể có đúng một danh tính trong graph | `canonical_key` → ràng buộc UNIQUE trên `Entity.key` |
| **I2** | Mọi quan hệ thuộc từ vựng đóng 15 tên | `Literal[...]` trên Pydantic + bảng ánh xạ đồng nghĩa |
| **I3** | Mọi quan hệ có đủ hai đầu mút tồn tại | Lọc ở giai đoạn Normalize |
| **I4** | Mọi node và quan hệ truy được về file nguồn | `source_files` gộp thành mảng, lấy từ metadata chunk |
| **I5** | Mô tả được gộp thành mảng, không ghi đè | `_list_merge` |
| **I6** | Nạp lại cùng corpus là **hội tụ** | `MERGE` trên `key` |
| **I7** | **Không có gì bị loại bỏ trong im lặng** | Mọi chốt chặn đều đếm và báo cáo |

I7 là bất biến bao trùm và hiện bị vi phạm nhiều nhất: quan hệ hụt đầu mút rơi im lặng,
mô tả thứ 6 trở đi bị cắt im lặng, quan hệ ngoài từ vựng lọt vào im lặng.

### 4.1. Cách kiểm chứng — hai loại khác nhau

Không phải bất biến nào cũng kiểm được bằng cách nhìn vào graph đã xong. Phân biệt rõ
hai loại là điều làm thiết kế này trung thực:

**Kiểm được bằng truy vấn trên graph sau khi nạp:**

| | Truy vấn kiểm tra |
|---|---|
| I1 | Gom mọi `n.id` theo `canonical_key`; không nhóm nào có quá một node, trừ nhóm bị chặn vì định danh mã nguồn ([mục 6.1](#61-danh-tính-id-i1)) — số nhóm bị chặn phải khớp `blocked_code_identifier` |
| I2 | `CALL db.relationshipTypes()` — tập trả về là con của 15 tên |
| I5 | Mọi `n.descriptions` có kiểu danh sách, không phải chuỗi |
| I6 | Nạp lần hai cùng corpus; **không khoá nào tồn tại thành hai node**, và `merged_by_canonical` của lượt hai bằng 0 với các thực thể đã có |

**Chỉ có bằng chứng qua bộ đếm, không kiểm được hậu nghiệm:**

| | Vì sao |
|---|---|
| I3 | Neo4j **không thể** chứa một quan hệ hụt đầu mút, nên truy vấn kiểm luôn trả 0 một cách rỗng nghĩa. Dấu vết duy nhất là bộ đếm `dropped_edges`. |
| I4 | `source_file` luôn đến từ metadata của chunk, nên phép kiểm "có rỗng không" luôn qua một cách tầm thường. |
| I7 | Bản chất là "cái đã bị bỏ đi", nên chỉ tồn tại dưới dạng con số. |

### 4.2. I6 nói chính xác điều gì

**Hội tụ**, không phải "giống hệt". `MERGE` trên `key` bảo đảm nạp lại cùng corpus
không sinh thêm node trùng. Nó **không** bảo đảm prompt của lượt nạp thứ hai giống lượt
đầu, vì sổ tay tên ([mục 6.3](#63-sổ-tay-tên-name-gazetteer)) đã khác đi. Đây là hai
lời hứa khác nhau và spec này chỉ hứa lời hứa thứ nhất.

Vì vậy phép kiểm I6 **không được** là "số node không đổi" — đó là phép kiểm cho lời hứa
"giống hệt". Prompt lượt hai khác đi thì LLM hoàn toàn có thể trích thêm một thực thể
mới hợp lệ, và phép kiểm đó sẽ báo hỏng trong khi pipeline chạy đúng như thiết kế. Phép
kiểm đúng là phép kiểm về *danh tính*: không khoá nào tồn tại thành hai node.

## 5. Kiến trúc

Pipeline hiện tại có 3 giai đoạn (`load_and_split` → `extract_knowledge` →
`save_to_neo4j`). Thiết kế này tách thành 6, mỗi giai đoạn có một hợp đồng rõ:

```
Load ──► Extract ──► Normalize ──► Resolve ──► Persist ──► Report
 │         │            │            │           │          │
 │         │            │            │           │          └ đối chiếu I1–I7, trả số đo
 │         │            │            │           └ Cypher, idempotent trên `key`
 │         │            │            └ TOÀN CỤC, một lượt trên cả tập node của lượt nạp
 │         │            └ THUẦN TUÝ, theo từng chunk, không phụ thuộc thứ tự
 │         └ LLM — chỉ ở đây và không đâu khác
 └ đọc file, cắt, gộp — không đổi so với hiện tại
```

| Giai đoạn | Vào | Ra | Tính chất |
|---|---|---|---|
| Load | đường dẫn | `List[DocumentChunk]` | I/O, không đổi |
| Extract | một chunk (+ sổ tay tên) | `KnowledgeGraphEntity` thô | LLM, không tất định |
| Normalize | một `KnowledgeGraphEntity` thô | entity đã chuẩn + `NormalizationStats` | **thuần tuý**, không I/O, không LLM |
| Resolve | toàn bộ node của lượt nạp | tập node đã gộp + `ResolutionStats` | thuần tuý, **cần tầm nhìn toàn cục** |
| Persist | entity đã chuẩn | — | Cypher, idempotent |
| Report | mọi `*Stats` + graph | `IngestionResult` | truy vấn kiểm bất biến |

### 5.1. Ranh giới Normalize / Resolve là điểm mấu chốt

Đây là chỗ dễ sai nhất, và bản thiết kế nháp đầu tiên của chính spec này đã sai ở đúng
chỗ này: nó đặt quy tắc gộp số nhiều vào Normalize với điều kiện *"chỉ cắt hậu tố `s`
khi phần gốc đã có mặt"*. Điều đó sai hai lần:

1. **Phụ thuộc thứ tự.** `Jobs` đến ở chunk 3, `Job` đến ở chunk 50 → lúc xử lý chunk 3
   phần gốc chưa tồn tại nên hai khoá khác nhau. Đảo thứ tự file thì kết quả đổi. Quy
   tắc được tuyên bố là xác định, mà không phải.
2. **Không chặn được đúng ca lấy làm ví dụ.** Cả `WARNING` và `Warnings` đều có trong
   878 id, nên điều kiện "gốc đã có mặt" chính là thứ khiến chúng bị gộp, chứ không phải
   thứ ngăn.

Nguyên tắc tách:

| | **Normalize** | **Resolve** |
|---|---|---|
| Chạy khi nào | mỗi chunk, ngay sau Extract | một lần, sau khi trích xong toàn bộ |
| Thấy được gì | chỉ chunk đó | toàn bộ tập node của lượt nạp |
| Làm gì | hạ hoa/thường, bỏ `-` `_` `.`; chặn định danh mã nguồn; ép từ vựng quan hệ; loại quan hệ hụt đầu mút | áp file bí danh; bầu dạng hiển thị; **xuất** ứng viên số nhiều (không gộp) |
| Tính chất | thuần tuý, đúng với một chuỗi đứng một mình | toàn cục, nên **cũng** không phụ thuộc thứ tự |

**Quy tắc phân loại:** phép nào cần biết về các chunk khác thì thuộc Resolve. Normalize
chỉ giữ những phép cho ra cùng kết quả khi chuỗi đứng riêng lẻ.

## 6. Thành phần

### 6.1. Danh tính `id` (I1)

Hàm thuần tuý `canonical_key(raw: str) -> str`, chạy ở Normalize:

```
hạ chữ thường → loại bỏ khoảng trắng, '-', '_', '.'
```

```
canonical_key("MLflow") == canonical_key("MLFlow") == canonical_key("ML Flow") == "mlflow"
canonical_key("dbt")    == canonical_key("DBT")    == "dbt"
```

Đo trên 878 id hiện có: quy tắc này gộp **38 nhóm / 80 node**. Kiểm tay toàn bộ 38 nhóm
bằng `description` của từng node: **37 nhóm gộp đúng, 1 nhóm gộp sai**:

```
Model Registry   "Hệ thống đăng ký mô hình"                    (Tool)
MODEL_REGISTRY   "Biến cấu hình lưu trữ vị trí registry..."    (Concept)
```

Một cái là hệ thống, một cái là biến cấu hình trỏ tới nó. Đây là **định danh trong mã
nguồn**, không phải một cách viết khác của cùng tên gọi.

**Chốt chặn — là quy tắc *sinh khoá*, không phải quy tắc *so sánh*:** `canonical_key`
**giữ lại** dấu `_` khi chuỗi toàn chữ hoa và có chứa `_`.

```
canonical_key("MODEL_REGISTRY") == "model_registry"
canonical_key("Model Registry") == "modelregistry"     -> hai khoá khác nhau, không bao giờ va nhau
```

Phải làm theo dạng sinh khoá vì Normalize chạy **theo từng chunk**. Một quy tắc dạng
"không gộp khi *một bên* là định danh mã nguồn còn *bên kia* thì không" đòi hỏi nhìn
thấy cả hai dạng cùng lúc — mà nếu `MODEL_REGISTRY` nằm ở chunk 3 và `Model Registry` ở
chunk 40 thì Normalize tại chunk 3 không thể biết. Đó đúng là lỗi phụ thuộc thứ tự đã
mô tả ở [mục 5.1](#51-ranh-giới-normalize--resolve-là-điểm-mấu-chốt).

Kiểm trên cả 38 nhóm: quy tắc tách **đúng 1 nhóm** — chính nhóm sai — và không tách oan
nhóm nào. `DBT`/`dbt` và `STOPWORDS`/`Stopwords` không có `_` nên vẫn gộp bình thường.

**Cưỡng chế ở Normalize, đo ở Resolve.** Bộ đếm `blocked_code_identifier` cần tầm nhìn
toàn cục (phải thấy cả hai dạng mới biết một nhóm đã bị tách), nên nó tính ở Resolve.

Trong Neo4j, node mang **hai** trường phân vai rõ ràng:

```cypher
MERGE (n:Entity {key: $key})   -- danh tính, ràng buộc UNIQUE
SET   n.id = $display          -- dạng hiển thị, cho người đọc và cho LLM
```

**Bầu dạng hiển thị** (ở Resolve, cần tầm nhìn toàn cục): chọn bản **xuất hiện ở nhiều
chunk nhất**; hoà thì chọn bản ngắn hơn; vẫn hoà thì chọn bản đứng trước theo thứ tự từ
điển. Xác định và không phụ thuộc thứ tự nạp.

**Không** dùng "nhiều chữ hoa nhất" — quy tắc đó hỏng ngay trên ví dụ chủ đạo của tài
liệu này: `MLflow` có 2 chữ hoa còn `MLFlow` (lỗi gõ) có 3, nên nó bầu lỗi gõ thắng.
Tần suất chọn đúng vì cùng lý do con người chọn đúng — cách viết đúng là cách viết phổ
biến. Đo trên `source_files` của dữ liệu hiện có: `MLflow` 6 file / `MLFlow` 1 file,
`NumPy` 6 / `Numpy` 2.

**Giới hạn đã biết:** khi mọi dạng có tần suất bằng nhau thì tie-break hình thức không
cứu được. Ca thật: `dbt` / `Dbt` / `DBT` đều xuất hiện ở 1 file, và thứ tự từ điển bầu
`DBT` trong khi tên đúng của dự án là `dbt`.

Chấp nhận được, vì khác hẳn về bản chất với gộp node: dạng hiển thị **không phải danh
tính** (`key` mới là), nên chọn sai chỉ làm xấu chỗ hiển thị và **sửa lại được bất cứ
lúc nào** bằng cách đặt `n.id`. File bí danh
([mục 6.2](#62-số-nhiều--đề-xuất-không-tự-động-gộp-i1-ở-resolve)) cho phép ghi đè dạng
hiển thị của một khoá, dùng đúng cho những ca như `dbt`.

**Thay đổi ràng buộc:** `_ensure_entity_id_unique` trong `Neo4jGraphRepository` hiện tạo
UNIQUE trên `Entity.id`. Chuyển sang `Entity.key`. Vì DB được xoá sạch trước khi nạp
lại (xem [mục 8](#8-giao-thức-đo)), không cần viết migration.

### 6.2. Số nhiều — đề xuất, KHÔNG tự động gộp (I1, ở Resolve)

Ứng viên: hai khoá `k` và `k + "s"` cùng có mặt trong tập node của lượt nạp.

Đo trên 878 id: **29 cặp**. Bản nháp đầu của spec này định gộp tự động, kèm danh sách
loại trừ cho tên mức log. **Kiểm tay cả 29 cặp bằng `description` của chúng đã bác bỏ
phương án đó.**

Ba ca gộp sai rõ ràng:

```
Unittest   "Thư viện chuẩn trong Python..."          ✗  Unit Tests  "Kiểm thử trên từng thành phần..."
WARNING    "Log level for warnings..."               ✗  Warnings    "Python warning control library"
Model      "Mô hình được tinh chỉnh siêu tham số"    ✗  Models      "Main directory for models"
```

Ba ca mờ: `Tag`/`Tags`, `Transformer`/`Transformers`,
`Slicing_function`/`Slicing Functions`. 23 cặp còn lại đúng là số nhiều.

**Tỉ lệ sai ≥ 3/29 ≈ 10%, lên tới ~20% nếu tính ca mờ.**

Danh sách loại trừ tên mức log không cứu được: `Unittest`/`Unit Tests` và `Model`/`Models`
không liên quan gì tới log. Chốt "toàn chữ hoa" cũng không dùng được — đối chiếu chính
danh sách này thì `LLM`/`LLMs`, `CNN`/`CNNs`, `RNN`/`RNNs` đều bị chặn oan; viết tắt
toàn hoa cộng `s` là mẫu **phổ biến và hợp lệ**.

**Quyết định: không gộp số nhiều tự động.** Gộp node là phép **không lần ngược được** —
sai một lần là mất vĩnh viễn ranh giới giữa hai thực thể. 10% sai là quá cao cho một
phép như vậy chạy tự động.

**Thay bằng vòng có người duyệt:**

1. Resolve **xuất danh sách ứng viên** ra `plural_candidates` trong báo cáo, kèm `id`,
   `description` và số bậc của mỗi bên — đủ để phán mà không phải mở Neo4j.
2. Người vận hành duyệt, ghi cặp đã xác nhận vào một file bí danh
   (`config/entity_aliases.yaml`, dạng `khoá gộp → khoá đích`).
3. Lượt nạp sau đọc file đó và áp dụng **tất định**. File nằm trong git, nên mỗi lần gộp
   đều có tác giả, thời điểm và lý do.

Cách này giữ nguyên nguyên tắc nền ([mục 3](#3-nguyên-tắc-nền)): phần **tính được**
(biến thể hình thức) thì hệ thống tự làm; phần **cần phán đoán** (ngữ nghĩa) thì đưa ra
cho người quyết, chứ không giao cho heuristic sai 10% hay cho LLM.

### 6.3. Sổ tay tên (name gazetteer)

**Vấn đề gốc:** mỗi chunk là một lượt gọi LLM độc lập, không nhớ `id` nào đã được chọn
ở chunk trước. Nên nó *không thể* nhất quán, bất kể prompt viết thế nào. Chuẩn hoá bằng
`canonical_key` chữa phần biến thể hình thức; sổ tay chữa phần nguyên nhân.

**Cơ chế:** giữ một `dict[key -> id hiển thị]`. Trước mỗi chunk, lọc lấy những tên **có
xuất hiện dưới dạng chuỗi con trong chính chunk đó** (so khớp không phân biệt hoa
thường), rồi thêm vào prompt:

```
Các thực thể đã có trong đồ thị. Nếu đoạn văn nói về cùng một thứ, hãy dùng ĐÚNG tên này:
  MLflow, Ray, PyTorch
```

Bộ lọc theo chunk giữ danh sách rất ngắn — thường dưới 10 tên — nên không làm loãng
prompt. **Không thêm lượt gọi LLM nào**, chỉ thêm ít token đầu vào.

**Phạm vi sổ tay — chốt rõ:** sổ tay được **nạp mồi từ DB** lúc bắt đầu mỗi lượt nạp,
rồi tích luỹ tiếp trong lượt.

Lý do: nếu để rỗng mỗi lượt thì nạp thêm một file mới sau này sẽ không thấy các thực thể
đang có — tức tái tạo lại đúng chứng "không nhớ gì" mà thiết kế đang chữa, chỉ dời sang
ngữ cảnh nạp bổ sung.

Cái giá: lượt nạp thứ hai thấy prompt khác lượt đầu. Danh tính vẫn hội tụ nhờ `key`
(I6), nhưng kết quả không giống hệt từng chữ. Xem [mục 4.2](#42-i6-nói-chính-xác-điều-gì).

**Vị trí trạng thái:** `GeminiChunkExtractor` phải giữ tính không trạng thái để test
được. Sổ tay là **tham số truyền vào `extract()`**, do node `extract_knowledge` sở hữu
và cập nhật. Interface `IChunkExtractor.extract` đổi chữ ký tương ứng.

### 6.4. Ép từ vựng quan hệ (I2)

Ba thay đổi:

1. `PydanticEdge.relation` đổi từ `str` sang `Literal[...]` với đúng 15 tên. Đây là điểm
   cưỡng chế duy nhất mà provider có thể ép ở tầng giải mã.
2. **Xoá cửa thoát trong `prompts.py`.** Câu *"Chỉ khi không có tên nào diễn đạt nổi thì
   mới đặt tên mới dạng IN_HOA_SNAKE_CASE"* là lý do trực tiếp sinh ra 177 loại.
3. **Bảng ánh xạ đồng nghĩa** ở tầng Normalize, làm lưới an toàn khi provider không ép
   được enum. Dựng từ chính 177 tên đã đo:

   ```
   INCLUDES, CONTAINS, HAS_COLUMN                    → PROVIDES
   USED_WITH, INTEGRATED_WITH, COMPATIBLE_WITH       → INTEGRATES_WITH
   BELONGS_TO, IMPLEMENTS                            → PART_OF
   USED_IN, APPLIES_TO, APPLIED_TO                   → USED_FOR
   MEASURED_BY, EVALUATED_BY, CALCULATES             → MEASURES
   ```

   Bảng đầy đủ được dựng lúc triển khai, bằng cách duyệt hết **177 tên đã đo** và ánh xạ
   từng tên về một trong 15 tên đích. Tên nào không ánh xạ được thì xử lý theo đoạn dưới.
   Con số 177 là hữu hạn và đã biết, nên đây là công việc đóng, không phải quy tắc mở.

   Tên không có trong bảng và không thuộc 15 tên: ánh xạ về `RELATED_TO`? **Không** —
   `RELATED_TO` không nằm trong 15 tên và là quan hệ vô nghĩa. Loại quan hệ đó và đếm
   vào `dropped_relations`.

**Nghĩa vụ bắt buộc đi kèm (I7):** đếm số quan hệ bị ánh xạ lại. Không có con số này
thì không phân biệt được *"15 loại vì từ vựng vừa đủ"* với *"15 loại vì mọi thứ bị nhồi
ép vào"* — tức biến bẩn **nhìn thấy được** thành bẩn **vô hình**. Đó sẽ là một bước lùi,
không phải tiến.

### 6.5. Quan hệ hụt đầu mút (I3)

Ở Normalize, quan hệ nào có `source_id` hoặc `target_id` không nằm trong `nodes` của
cùng chunk thì **loại và đếm**. Không tạo node giả — node giả không có `type`, không có
mô tả, và làm bẩn theo cách khác.

Vì `node_statements` luôn chạy trước `edge_statements` trong cùng `save_graph`, sau bước
này Neo4j không còn ca `MATCH` hụt nào.

**Con số là sản phẩm chính.** Nó là thứ duy nhất cho biết trong 138 node cô lập, bao
nhiêu là do quan hệ bị rơi và bao nhiêu là do LLM khai thực thể rồi không nối nó với gì.
Hiện tại không cách nào biết được, vì `save_graph` log `"Đã MERGE N edges"` kể cả khi
không quan hệ nào vào được.

### 6.6. Quyết định về bước ④ (nén mô tả)

Pipeline Microsoft có bước LLM nén mảng `descriptions` thành **một** mô tả cho mỗi thực
thể (`GRAPHRAG.md` §2 ④). Repo không có bước này, và `_MAX_DESCRIPTIONS = 5` đang đóng
thay một cách thô bạo.

**Quyết định: không làm bước ④ trong spec này.** Chi phí ~1 lượt gọi LLM mỗi thực thể
≈ 640 lượt, chồng lên 115 lượt trích xuất vốn đã mất ~25 phút — tăng khoảng 6 lần thời
gian nạp, cho một cải thiện chưa đo được.

**Thay bằng chốt rẻ hơn nhưng thoả I7:**

- Trần đổi từ "5 phần tử" sang **tổng số ký tự** (2.000). Năm mô tả ngắn khác hẳn năm
  mô tả dài; đếm phần tử là sai đơn vị.
- Phần bị cắt được **đếm vào `n.descriptions_dropped`** trên chính node đó.

Nhờ vậy sau này biết chính xác node nào đang mất mô tả và mất bao nhiêu — tức có dữ liệu
để quyết định bước ④ có đáng làm không, thay vì đoán. Đây là nâng cấp tự nhiên tiếp theo.

## 7. Phương án đã cân nhắc và loại

### 7.1. Agentic entity resolution (LLM dùng tool tự tra graph và tự quyết `id`)

Ý tưởng: cho LLM một tool đọc graph để tự tìm thực thể đã tồn tại, và tự quyết dùng tên
nào — thay cho quy tắc xác định.

**Trực giác đằng sau nó đúng:** extractor không có trí nhớ xuyên chunk, nên phải cho nó
thấy cái đã tồn tại. Đó chính xác là vấn đề. Nhưng **sổ tay tên đã là cái tool đọc đó,
với round-trip trả trước** — cùng cơ chế (LLM thấy tên đã có và tái dùng), không thêm
lượt gọi, và vẫn xác định.

**Loại, vì bốn lý do có số:**

1. **Mặt bằng phán đoán quá rủi ro.** Đo trên 878 id: sau khi `canonical_key` gộp xong,
   còn **468 cặp** chia sẻ token và bao hàm nhau. Đại đa số là **thực thể khác nhau
   thật**: `AB Tests`↔`Unit Tests`, `Anyscale`↔`Anyscale CLI`, `Amazon RedShift`↔`Amazon S3`,
   `API`↔`OpenAI API`. Agent phải phán đúng 468 lần để không gộp nhầm. Gộp nhầm
   `Anyscale` với `Anyscale CLI` là mất vĩnh viễn ranh giới giữa hai thực thể và không
   lần ngược được.

   Vùng mà agent *có thể* thắng quy tắc là 29 cặp số nhiều — nhưng kiểm tay chính vùng
   đó ([mục 6.2](#62-số-nhiều--đề-xuất-không-tự-động-gộp-i1-ở-resolve)) cho thấy ít nhất
   10% trong đó là thực thể khác nhau (`Unittest` vs `Unit Tests`, `Model` vs `Models`).
   Tức đây đúng là vùng **cần phán đoán** — và spec này chọn giao nó cho **người**, với
   quyết định được ghi vào git, chứ không cho một agent không lần ngược được.
2. **Nút thắt là hạn mức request/phút, không phải năng lực model** (`GRAPHRAG.md` §5).
   115 chunk × ~10 thực thể ≈ hơn 1.000 lượt gọi thêm, chồng lên lượt nạp đã 25 phút.
3. **Phá I6.** `MERGE` trên `key` cộng `_list_merge` được thiết kế để nạp lại cùng corpus
   là vô hại. Nếu danh tính đến từ phán đoán LLM, lượt nạp thứ hai có thể cho `key` khác.
4. **Tool tra cứu phải tìm gần đúng mới hoạt động.** Gần đúng theo `canonical_key` thì
   Normalize đã gộp rồi — tool tốn một vòng gọi để biết điều pipeline vốn đã bảo đảm.
   Gần đúng theo embedding thì thuộc phạm vi họ 2 đã bị loại.

**Ranh giới nếu sau này thêm:** tool **đọc** không phá bất biến nào và là hướng mở rộng
hợp lệ. Tool **ghi** phá I1, I6, I7 cùng lúc và không được phép. Khoảng trống thật mà
tool đọc lấp được có hình dạng `K8s`↔`Kubernetes` — nằm trong vùng 468 cặp nói trên, nên
lợi ích chưa đo được còn rủi ro thì đã đo.

### 7.2. Lượt gộp thực thể sau khi nạp

Nạp xong rồi chạy một pha riêng gom `id` gần nhau và hỏi LLM có phải cùng một thứ không.
Loại vì: thêm hẳn một pha và nhiều lượt gọi LLM, không tất định, và chữa triệu chứng sau
khi đã bẩn thay vì chặn từ nguồn. Cùng mặt bằng rủi ro 468 cặp như 7.1.

### 7.3. Nhãn dán chồng

`SET n:\`{label}\`` là **thêm** nhãn chứ không thay thế, nên `Logging` mang cùng lúc
`Concept + Framework + Library + Entity` — bốn chunk của cùng một file xếp loại nó bốn kiểu.

Hậu quả từng rất nặng: `Neo4jGraph.schema` liệt kê mọi tổ hợp `(:Label)-[:REL]->(:Label)`
nên bùng nổ thành 21.300 token và 36 giây mỗi lượt chat. **Nhưng chuyện đó đã được sửa** —
`Neo4jSchemaProvider` hiện trả về ba danh sách phẳng. Đo lại hôm nay: 25 nhãn + 177 loại
quan hệ + 3 thuộc tính ≈ 2.500 ký tự ≈ **700 token**. Multi-label chỉ làm danh sách nhãn
dài thêm vài tên, không nhân với gì cả.

Hại còn lại: truy vấn lọc theo nhãn cho kết quả nhoè — `MATCH (n:Library)` và
`MATCH (n:Concept)` cùng trả về `Logging`. Nhưng prompt sinh Cypher hiện đã yêu cầu khớp
thực thể bằng `id` **không kèm nhãn**, nên nhãn hầu như không tham gia truy vấn.

**Loại khỏi phạm vi.** Lợi ích nhỏ, và mọi phương án sửa (bầu nhãn thắng, chuyển nhãn
thành thuộc tính mảng) đều chạm vào chat-service.

## 8. Giao thức đo

### 8.1. Mốc so sánh

Mốc **phải** là: **code HEAD hiện tại + DB rỗng + toàn bộ 23 file corpus**, chạy trước
khi sửa bất cứ gì.

Không dùng graph 878 node đang có làm mốc — nó do code ba phiên bản trước ghi ra
([mục 1](#graph-đang-đo-là-dữ-liệu-cũ)), nên so với nó sẽ ghi công cho những sửa đổi đã
làm xong từ trước.

Xoá bằng `MATCH (n) DETACH DELETE n`. Đã được người dùng cho phép tường minh.

### 8.2. Ngân sách

| Lượt chạy | Mục đích | Thời gian |
|---|---|---|
| 1 | Mốc: code HEAD, DB rỗng, 23 file | ~25 phút, ~115 lượt gọi LLM (ước tính từ `CHUNK_SIZE=6000`, `CHUNK_MIN_SIZE=1500` trên 395 KB; số chunk thật lấy từ log lượt 1) |
| 2 | Sau khi sửa | ~25 phút |
| 3 | Kiểm I6 (nạp lại lần hai, số node/quan hệ không đổi) | ~25 phút |

Tổng ~75 phút và ~345 lượt gọi. Lượt 3 là chi phí thật của việc kiểm chứng I6 và phải
được tính vào, không được bỏ quên.

### 8.3. Chỉ số

Dùng lại `bench_chunk_model.py` sẵn có — nó đã tính tỉ lệ cạnh mồ côi, tỉ lệ quan hệ
ngoài từ vựng, và số `id` gần trùng, **không cần ground truth soạn tay**. Không viết
code đo mới.

| Chỉ số | Mốc | Mục tiêu |
|---|---|---|
| Nhóm `id` trùng theo `canonical_key` | đo ở lượt 1 | **0**, trừ nhóm bị chặn vì định danh mã nguồn (có đếm) |
| Cặp `id` khác nhau ở số nhiều | đo ở lượt 1 | **liệt kê đủ** trong `plural_candidates`; **không** yêu cầu về 0 — xem [mục 6.2](#62-số-nhiều--đề-xuất-không-tự-động-gộp-i1-ở-resolve) |
| Số loại quan hệ | đo ở lượt 1 | **≤ 15** |
| Quan hệ hụt đầu mút vào được DB | đo ở lượt 1 | **0**, và có bộ đếm |
| Node cô lập | đo ở lượt 1 | giảm, và phần còn lại **giải thích được** bằng `dropped_edges` |
| Bảy truy vấn kiểm bất biến | — | 0 vi phạm |

## 9. Báo cáo ra ngoài

`IngestionResult` và HTTP response thêm các trường:

```json
{
  "source_path": "/app/corpus",
  "nodes_count": 640,
  "edges_count": 780,
  "failed_chunks": 0,

  "merged_by_canonical": 79,
  "blocked_code_identifier": 1,
  "merged_by_alias_file": 0,
  "remapped_relations": 47,
  "dropped_relations": 3,
  "dropped_edges": 12,
  "descriptions_dropped": 15,

  "plural_candidates": [
    {"a": "LLM",      "a_desc": "Large Language Model...", "a_degree": 7,
     "b": "LLMs",     "b_desc": "Kích thước mô hình lớn",  "b_degree": 2},
    {"a": "Unittest", "a_desc": "Thư viện chuẩn Python...", "a_degree": 4,
     "b": "Unit Tests","b_desc": "Kiểm thử từng thành phần...", "b_degree": 9}
  ],

  "invariants_ok": true,
  "invariant_violations": []
}
```

`plural_candidates` là **đề xuất chờ người duyệt**, không phải việc đã làm — kèm đủ mô
tả và số bậc để phán mà không phải mở Neo4j
([mục 6.2](#62-số-nhiều--đề-xuất-không-tự-động-gộp-i1-ở-resolve)).

`blocked_code_identifier` đếm số nhóm bị chặn vì một bên là định danh mã nguồn
([mục 6.1](#61-danh-tính-id-i1)) — có con số này thì quy tắc chặn không trở thành một
chỗ mất mát im lặng khác, đúng tinh thần I7.

## 10. Rủi ro

| Rủi ro | Mức | Giảm thiểu |
|---|---|---|
| `Literal[15]` khiến quan hệ không vừa bị ép sai nghĩa | Trung bình | Bộ đếm `remapped_relations` cho biết mức độ; nếu quá cao thì từ vựng cần mở rộng, và con số nói ra điều đó |
| Số nhiều không được gộp → `Job` và `Jobs` vẫn là hai node cho tới khi có người duyệt | Trung bình | Chấp nhận có ý thức: 23/29 cặp lẽ ra gộp được vẫn tách cho tới lượt duyệt đầu tiên. Đổi lại không có ca gộp sai nào không lần ngược được. `plural_candidates` làm việc duyệt mất vài phút |
| `canonical_key` gộp nhầm hai thực thể khác nhau | Thấp | Kiểm tay toàn bộ 38 nhóm: 1 ca sai (`Model Registry`/`MODEL_REGISTRY`), đã chặn bằng quy tắc định danh mã nguồn, và quy tắc đó không chặn oan nhóm nào trong 38 |
| File bí danh bị sửa sai làm gộp nhầm | Thấp | Nằm trong git, có lịch sử và tác giả; hoàn tác bằng cách sửa file rồi nạp lại vào DB rỗng |
| Đổi chữ ký `IChunkExtractor.extract` lan sang test | Thấp | Sổ tay có giá trị mặc định rỗng; test cũ vẫn chạy |
| Nạp mồi sổ tay từ DB làm lượt nạp phụ thuộc trạng thái DB | Trung bình | Nêu rõ ở I6: hứa hội tụ, không hứa giống hệt |

## 11. Nguồn

- Pipeline chuẩn và hai họ GraphRAG: [`docs/GRAPHRAG.md`](../../GRAPHRAG.md)
- Số đo trên graph hiện tại: truy vấn Cypher trực tiếp trên Neo4j container, 2026-08-12
- Số đo về `id` gần trùng (38 nhóm, 29 cặp số nhiều, 468 cặp bao hàm): phân tích 878 `id`
  xuất từ DB, 2026-08-12
