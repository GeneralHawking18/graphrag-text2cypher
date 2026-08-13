# Spec 1 — Ingest sạch theo bất biến

> **Spec 1 trong 3.** Quyết định xuyên suốt nằm ở
> [bản kiến trúc tổng](2026-08-12-graph-ingest-architecture.md) — tài liệu này phải tuân
> theo nó. Hai spec sau: [hai kho](2026-08-12-chunk-store-provenance-design.md),
> [gộp trùng](2026-08-12-entity-resolution-design.md).
>
> Mọi con số trong tài liệu này đều đo trên chính repo này, tại thời điểm 2026-08-12,
> trên graph 878 node / 912 quan hệ đang nằm trong Neo4j và trên corpus 23 file
> Markdown (395 KB). Chỗ nào chưa kiểm chứng thì ghi rõ "chưa kiểm chứng".
>
> Bối cảnh nền: [GRAPHRAG.md](../../GRAPHRAG.md). Thuật ngữ: [THUAT-NGU.md](../THUAT-NGU.md).
> Nguồn phương pháp 8 bước: [graph_knowledge_demo.html](../../graph_knowledge_demo.html).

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

**Trong phạm vi:** làm cho pipeline ingest bảo đảm một tập bất biến về chất lượng graph,
cộng hai bước rẻ của phương pháp 8 bước mà repo đang thiếu hẳn — **giải đại từ** (bước
04) và **gleaning** (bước 03).

Tiêu chí chọn: mọi thứ trong spec này **không cần hạ tầng mới và không cần vector**. Nhờ
vậy nó chạy được ngay, và kết quả đo của nó là đầu vào cho hai spec sau.

**Để dành cho spec sau:**

| Hạng mục | Chuyển sang | Vì sao không làm ở đây |
|---|---|---|
| Lưu `:Chunk`, Qdrant, embedding, xuất xứ tới mức đoạn (bước 07) | [spec 2](2026-08-12-chunk-store-provenance-design.md) | Cần hạ tầng mới và chạm `chat-service`. Gắn con trỏ vào graph còn vỡ danh tính chỉ nhân rộng cái vỡ |
| Gộp trùng tầng 2/3/4 (bước 05) | [spec 3](2026-08-12-entity-resolution-design.md) | Tầng 1–2 chấm điểm bằng vector, chưa tồn tại trước spec 2 |

**Ngoài phạm vi hẳn, và vì sao:**

| Hạng mục | Lý do loại |
|---|---|
| Bóc tách PDF/Word bằng Docling (bước 01) | Corpus hiện toàn `.md`. Thêm khi thật sự có PDF |
| Phát hiện cộng đồng + tóm tắt cụm (bước 08) | Tài liệu nguồn tự khuyên bỏ qua cho tới khi đo được nhu cầu câu hỏi tổng quan |
| Nén mô tả bằng LLM (bước ④ Microsoft) | Quyết định có số, xem [mục 6.6](#66-quyết-định-về-bước--nén-mô-tả) |
| Gộp nhãn chồng nhau (`Logging` mang 4 nhãn) | Đo lại: schema đưa cho LLM hiện ~700 token, đã không còn bùng nổ từ khi có `Neo4jSchemaProvider`. Hại còn lại nhỏ, xem [mục 7.3](#73-nhãn-dán-chồng) |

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
chuẩn hoá Unicode NFC → hạ chữ thường → loại bỏ khoảng trắng, '-', '_', '.'
```

**Bước NFC đứng trước và không được bỏ.** Chữ `ế` lưu được theo hai cách — dựng sẵn
(một code point) hoặc tổ hợp (`e` + dấu mũ + dấu sắc). Hai chuỗi nhìn **giống hệt nhau
trên màn hình**, nhưng máy coi là khác nhau, nên `MERGE (n:Entity {key: ...})` sẽ tạo hai
node và **mọi phép so khớp thất bại trong im lặng**. Corpus là tiếng Việt và `id` có chứa
tiếng Việt, nên đây là rủi ro thật chứ không phải lý thuyết.

Một dòng `unicodedata.normalize("NFC", s)`, nhưng bỏ quên thì hỏng cả hệ mà không báo lỗi
— đúng loại lỗi mà bất biến I7 sinh ra để chặn.

> **Chưa kiểm chứng:** con số 38 nhóm dưới đây được đo **trước khi** thêm bước NFC. Nếu
> corpus có `id` ở dạng tổ hợp thì 38 là **đếm thiếu**. Phải đo lại ở lượt nạp mốc
> ([mục 8](#8-giao-thức-đo)) và cập nhật mọi chỗ dẫn con số này — spec này, spec 3, và
> §4 của bản kiến trúc tổng.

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

**Quyết định: không gộp số nhiều tự động *trong spec này*.** Ở phạm vi spec 1, gộp node
là phép **không lần ngược được** — chưa có `merged_from` / `merge_method`, nên sai một
lần là mất vĩnh viễn ranh giới giữa hai thực thể. 10% sai là quá cao cho một phép như vậy
chạy tự động.

Điều kiện này đổi ở [spec 3](2026-08-12-entity-resolution-design.md): khi ba trường ghi
vết gộp tồn tại (QĐ-3), gộp trở nên tách ngược được, và cùng 29 cặp này được đưa qua tầng
4 để LLM phân xử với ngữ cảnh đầy đủ. Nói cách khác, đây là quyết định **theo giai đoạn**
chứ không phải phán quyết vĩnh viễn về phép gộp số nhiều.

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

**Quyết định: dùng phương án B (lọc theo chunk), và đây là quyết định *mặc định có điều
kiện*, không phải kết luận từ số đo.**

Có hai phương án cùng cơ chế, khác nhau ở chỗ đưa bao nhiêu tên vào prompt:

| | **B — lọc theo chunk** | **C — toàn bộ danh sách** |
|---|---|---|
| Đưa vào prompt | chỉ tên xuất hiện trong chunk (~10 tên) | mọi tên trong graph (878 ≈ 3.065 token) |
| Lượt gọi thêm | 0 | 0 |
| Bắt được biến thể không khớp chuỗi (`K8s` ↔ `Kubernetes`) | ❌ | ✅ |
| Khi graph lớn lên | ổn định dưới ~10 tên | 10.000 thực thể → ~35K token **mỗi chunk**, hết dùng được |

Chọn B làm mặc định vì nó **suy giảm êm theo quy mô**, còn C có trần cứng.

**Quy tắc quyết định, chốt trước để khỏi hợp lý hoá sau:** chuyển sang C nếu thí nghiệm
ba nhánh ([mục 7.2](#72-tool-cho-llm-tự-tra-graph-trong-lúc-trích-xuất)) cho thấy C giảm
số biến thể tên mới **≥ 30%** so với B mà **không** làm tăng số thực thể nằm ngoài văn
bản. Và dù chọn C thì vẫn tự động lùi về B khi danh sách vượt **5.000 token**.

Thí nghiệm đó **chưa kết luận được** — hai lượt chạy đầu có nhiễu lớn hơn khoảng cách
giữa các nhánh, lượt mở rộng bị treo vì hạn mức. Cho tới khi có số, triển khai theo B.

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

### 6.7. Giải đại từ (bước 04 của phương pháp 8 bước)

Repo hiện **không có** bước này. Hậu quả, lấy đúng ví dụ của tài liệu nguồn:

```
"Chị Lan phụ trách Khối Vận hành. Bà đã ký quyết định 45."
   -> LLM sinh ra thực thể tên "Bà", tách rời khỏi "Chị Lan"
```

Corpus là tiếng Việt nên đây là lỗi thật, không phải rủi ro lý thuyết. Tiếng Việt còn
nhiều dạng quy chiếu hơn tiếng Anh: *"đơn vị này"*, *"công cụ trên"*, *"nó"*, *"cả hai"*.

**Cách chữa: thêm một nguyên tắc vào `EXTRACTOR_SYSTEM_PROMPT`.** Không thêm thành phần,
không thêm lượt gọi, không thêm thư viện:

> Đại từ và cụm quy chiếu (*bà ấy, nó, đơn vị này, công cụ trên, cả hai*) **không bao giờ
> được làm `id` của node**. Phải thay bằng tên thật mà chúng trỏ tới trong cùng đoạn văn.
> Nếu không xác định được trỏ tới ai, **bỏ qua** thực thể đó thay vì đặt tên theo đại từ.

**Chốt chặn ở Normalize**, vì prompt là lời dặn chứ không phải bảo đảm: đối chiếu `id`
với một danh sách đại từ tiếng Việt và tiếng Anh; trúng thì loại và đếm vào
`dropped_pronoun_nodes`. Danh sách nhỏ và đóng (`nó`, `bà`, `ông`, `họ`, `cả hai`,
`đơn vị này`, `it`, `they`, `this`, `these`...), nên đây là phép so khớp xác định chứ
không phải heuristic mở.

### 6.8. Gleaning (bước 03 của phương pháp 8 bước)

Sau lượt trích xuất đầu, hỏi lại **cùng chunk** một lượt nữa, kèm kết quả lượt đầu:
*"còn thực thể hoặc quan hệ nào trong đoạn văn mà danh sách dưới đây bỏ sót không?"*.
Kết quả hai lượt được hợp nhất trước khi vào Normalize.

**Chi phí: gấp đôi số lượt gọi.** ~115 → ~230 lượt, ~25 phút → ~50 phút. Với nút thắt là
hạn mức request/phút, đây là thay đổi đắt nhất trong cả spec.

**Vì vậy nó phải bật kèm số đo, không bật theo niềm tin.** Thêm cờ `GLEANING_ENABLED`
(mặc định **tắt**), và đo bằng `bench_gazetteer.py` đã có sẵn:

| Chỉ số | Ý nghĩa |
|---|---|
| Số thực thể lượt hai thêm được | lợi ích trực tiếp |
| Số quan hệ lượt hai thêm được | lợi ích trực tiếp |
| `ngoai_van_ban` của lượt hai | tác hại: lượt hai có bịa thêm không |
| Thời gian mỗi chunk | chi phí |

**Ngưỡng quyết định, chốt trước khi đo để khỏi hợp lý hoá sau:** giữ gleaning nếu lượt
hai thêm được **≥ 15%** số quan hệ mà **không** làm `ngoai_van_ban` tăng. Dưới ngưỡng đó
thì tắt, và ghi con số vào spec làm bằng chứng.

## 7. Phương án đã cân nhắc và loại

### 7.1. LLM phán đoán danh tính — **được nhận**, nhưng ở spec 3, không ở đây

Bản nháp đầu của spec này loại hẳn mọi hình thức để LLM tham gia quyết định danh tính.
Lập luận trụ cột khi đó là *"gộp sai là mất vĩnh viễn, không lần ngược được"*.

**Lập luận đó đã bị bác bỏ.** Phương pháp 8 bước cho ba trường `merged_from`,
`merge_scores`, `merge_method` — có chúng thì gộp **tách ngược được**, và toàn bộ phép
tính rủi ro đổi. Đây trở thành QĐ-3 của [bản kiến trúc tổng](2026-08-12-graph-ingest-architecture.md).

Lập luận thứ hai — *"468 cặp bao hàm nhau là 468 dịp gộp sai"* — cũng yếu đi: tín hiệu
**giống hàng xóm** là thứ tách chúng ra, đúng như ví dụ `ABC` vs `Ngân hàng ABC` của tài
liệu nguồn (nghĩa 0,93 nhưng hàng xóm 0,15 → tổng 0,69 → không gộp). `Anyscale` vs
`Anyscale CLI` cùng dạng cấu trúc.

**Vậy vì sao vẫn không làm ở spec này:**

1. Tầng 2 chấm điểm bằng **vector nghĩa**, chưa tồn tại trước spec 2.
2. Đo tại repo cho thấy công thức gốc **không dùng được nguyên trạng** trên graph thưa —
   xem §5 của bản kiến trúc tổng. Trọng số phải chấm lại, và việc đó cần vector.
3. `canonical_key` xử đúng **37/38 nhóm với 0 lượt gọi LLM**. Làm phần rẻ trước, rồi mới
   biết phần đắt còn phải xử bao nhiêu.

**Ranh giới vẫn giữ:** LLM được phán đoán ở **tầng 4** — dải điểm 0,85–0,95, vài phần
trăm số cặp, có ngữ cảnh, có `merge_method`, tách ngược được. Không phải một agent tự do
ghi thẳng vào graph. Đó là QĐ-4.

Cho tới khi spec 3 chạy, các cặp số nhiều được **xuất ra `plural_candidates`** cho người
duyệt và ghi vào `entity_aliases.yaml`
([mục 6.2](#62-số-nhiều--đề-xuất-không-tự-động-gộp-i1-ở-resolve)). File đó không phải
giải pháp tạm bị vứt đi: nó là **dạng thủ công của đầu ra tầng 4**, và vẫn được đọc sau
khi tầng 4 chạy — quyết định của người luôn thắng quyết định của máy.

### 7.2. Tool cho LLM tự tra graph trong lúc trích xuất

Ý tưởng: cho LLM một tool đọc graph để tự tìm thực thể đã tồn tại trong lúc trích xuất.

**Trực giác đúng** — extractor không có trí nhớ xuyên chunk, nên phải cho nó thấy cái đã
tồn tại. Nhưng **sổ tay tên đã là cái tool đọc đó, với round-trip trả trước**: cùng cơ
chế, không thêm lượt gọi.

Biến thể "nhồi toàn bộ danh sách vào prompt" (phương án C: 878 tên ≈ 3.065 token/chunk,
0 lượt gọi thêm) **không bị bác bỏ** — nó vượt qua được lập luận chi phí, vì nút thắt là
request/phút chứ không phải token.

**Trạng thái: câu hỏi mở.** Thí nghiệm ba nhánh A / B / C đã chạy hai lượt trên một tài
liệu:

| | nodes | biến thể tên mới | ngoài văn bản | tên bơm vào |
|---|---|---|---|---|
| A không sổ tay | 28 → 26 | 3 → 2 | 0 → 1 | 0 |
| B lọc theo chunk | 41 → 37 | 6 → 3 | 0 → 0 | 120 |
| C toàn bộ | 39 → 32 | 3 → 3 | 5 → 1 | 2.634 |

Biên độ dao động giữa hai lượt **lớn hơn** khoảng cách giữa các nhánh, nên chưa nhánh nào
thắng. Lượt mở rộng ba tài liệu bị treo vì hạn mức và đã bị dừng.

Một điều đã rõ và đáng ghi: **`mo_coi = 0` và `ngoai_tu_vung = 0` ở cả ba nhánh.** Nhồi
878 tên **không** phá cấu trúc đầu ra — chế độ hỏng đáng lo nhất (LLM khai bừa quan hệ
với thực thể trong danh sách) không xuất hiện ở quy mô này.

Quyết định tạm và quy tắc chuyển nhánh nằm ở
[mục 6.3](#63-sổ-tay-tên-name-gazetteer): triển khai theo B, chuyển sang C nếu C giảm
biến thể tên mới ≥ 30% mà không tăng số thực thể ngoài văn bản, và luôn lùi về B khi danh
sách vượt 5.000 token.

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
  "dropped_pronoun_nodes": 4,
  "gleaning_enabled": false,
  "gleaning_added_nodes": 0,
  "gleaning_added_edges": 0,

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
