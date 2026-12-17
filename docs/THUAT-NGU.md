# Từ điển thuật ngữ

Giải thích các từ tiếng Anh dùng trong `docs/` (nhất là `docs/design/` và `docs/GRAPHRAG.md`). Mỗi mục cố gắng kèm một ví
dụ **có thật trong repo này** thay vì định nghĩa chung chung.

---

## 1. Kiến trúc

**Conformance** — *sự tuân thủ*. "Clean-arch conformance" nghĩa là "code có tuân theo
đúng bộ quy chuẩn clean architecture không". Bản audit đi tìm chỗ **không** tuân thủ.

**Clean Architecture** — cách tổ chức code thành các lớp (layer) đồng tâm, với **một quy
tắc duy nhất: lớp bên trong không được biết gì về lớp bên ngoài**. Mục đích: đổi database
hay đổi framework không phải viết lại nghiệp vụ.

**Layer** — *tầng/lớp*. Dự án này có 5 tầng:

| Tầng | Tên | Chứa gì | Ví dụ trong repo |
|---|---|---|---|
| 1 | Domain | Lõi nghiệp vụ, Python thuần | `NodeEntity`, `CypherQuery` |
| 2 | Application | Use Case — điều phối | `IngestDocumentsUseCase` |
| 3 | Infrastructure | Kết nối DB, file | `Neo4jGraphRepository` |
| 4 | Presentation | HTTP, API | `http_kg_controller.py` |
| 5 | AI | LLM, LangGraph | `GeminiChunkExtractor` |

**Entity** — *thực thể*. Một cục dữ liệu có ý nghĩa nghiệp vụ. VD `NodeEntity` (một node
trong đồ thị), `IngestionResult` (kết quả một lượt nạp).

**Value Object** — *đối tượng giá trị*. Giống entity nhưng **định danh bằng nội dung**,
không bằng id, và thường **bất biến**. VD `CypherQuery`: hai câu Cypher cùng nội dung thì
là một; và nó tự kiểm tra tính hợp lệ ngay khi tạo, nên không tồn tại instance sai.

**Interface** — *giao diện/hợp đồng*. Khai báo "phải có những method nào" mà không nói
làm thế nào. Tên bắt đầu bằng `I`. VD `IGraphRepository` nói "phải có `save_graph`";
`Neo4jGraphRepository` là bản cài đặt cụ thể. Nhờ đó Use Case chỉ biết interface, đổi
Neo4j sang thứ khác không phải sửa Use Case.

**Implementation (impl)** — *bản cài đặt*. Class thật sự làm việc, đứng sau một interface.

**Use Case** — *ca sử dụng*. Một hành động nghiệp vụ hoàn chỉnh mà hệ thống làm được.
VD "nạp tài liệu", "hỏi đáp trên đồ thị". Trong code là một class có đúng một method
`execute()`.

**Command** — *lệnh*. Cục dữ liệu đầu vào của Use Case. VD
`IngestDocumentsCommand(source_path="...")`. Dùng nó thay vì truyền nhiều tham số rời để
hợp đồng rõ ràng.

**Orchestration / Orchestrator** — *điều phối / bộ điều phối*. Thành phần gọi lần lượt
các bước để hoàn thành một nghiệp vụ. Vấn đề gốc của bản audit: việc điều phối nằm ở tầng
AI thay vì tầng Application.

**Thin Orchestrator** — *bộ điều phối mỏng*. Use Case chỉ được gọi method của các thành
phần được tiêm vào, không tự viết logic phức tạp.

**Pass-through** — *chuyển tiếp suông*. Một lớp chỉ gọi thẳng xuống lớp dưới rồi trả về,
không làm gì thêm — tức là **thừa**. Đây chính là chỗ bạn thấy "use case kì kì".

**Boundary layer** — *lớp biên*. Lớp mỏng nhưng có vai: sở hữu hợp đồng vào/ra và là cửa
duy nhất bên ngoài được gọi.

**Repository** — *kho chứa*. Thành phần lo việc đọc/ghi dữ liệu, giấu đi chi tiết database.

**Mapper** — *bộ chuyển đổi*. Chuyển qua lại giữa entity của domain và định dạng của
database. VD `Neo4jGraphMapper` biến `NodeEntity` thành câu lệnh Cypher.

**Presenter** — *bộ trình bày*. Định nghĩa hình dạng dữ liệu vào/ra qua HTTP.

**Controller** — *bộ điều khiển*. Nhận HTTP request, gọi Use Case, trả HTTP response.

**DI — Dependency Injection** — *tiêm phụ thuộc*. Thay vì class tự tạo thứ nó cần, ai đó
đưa vào từ bên ngoài. Nhờ vậy test thay được bằng đồ giả.

**DI Container** — *thùng chứa phụ thuộc*. Nơi khai báo "cái gì tạo ra cái gì". File
`di_container.py`.

**Singleton** — tạo **một lần** dùng cả đời process. Dùng cho kết nối DB.
**Factory** — tạo **mới mỗi lần** gọi. Dùng cho Use Case.

**Feature-based** — *tổ chức theo tính năng*. Gom code theo nghiệp vụ (`features/knowledge_graph/`)
thay vì theo loại kỹ thuật (`controllers/`, `models/`).

**Microservices** — chia hệ thống thành nhiều service chạy độc lập. Ở đây:
`ingest-service`, `chat-service`, `chat-ui`.

---

## 2. Quy trình làm việc

**Spec (specification)** — *đặc tả*. Tài liệu mô tả **làm gì và vì sao**, chưa phải code.

**Plan** — *kế hoạch triển khai*. Chia việc thành từng task với các bước cụ thể.

**Brief** — *bản tóm việc*. Phần text của một task, cắt riêng ra để giao cho người thực hiện.

**Ledger** — *sổ ghi*. File ghi lại đã làm tới đâu, để nếu mất ngữ cảnh vẫn biết chỗ tiếp.

**Subagent** — *tác tử con*. Một phiên AI riêng được giao đúng một task, không biết lịch
sử hội thoại này.

**Implementer** — subagent viết code. **Reviewer** — subagent soi lại.

**Review** — *rà soát*. Đọc lại code đã viết để tìm lỗi.

**Finding** — *phát hiện*. Một vấn đề reviewer tìm ra. Phân mức:

| Mức | Nghĩa | Xử lý |
|---|---|---|
| **Critical** | Sai chức năng hoặc thủng bảo mật | Phải sửa ngay |
| **Important** | Nên sửa trước khi merge | Vào vòng sửa |
| **Minor** | Nhỏ, để sau | Ghi sổ, xem lại ở cuối |

**Fix round** — *vòng sửa*. Một lượt: giao lỗi → sửa → soi lại.

**Re-review (scoped)** — *soi lại có giới hạn*. Chỉ kiểm đúng những lỗi đã nêu, không đi
lan man sang chỗ khác.

**Blocked** — *bị chặn*. Không đi tiếp được, cần người quyết.

**Escalate** — *đẩy lên*. Báo cho người có quyền quyết.

**Scope** — *phạm vi*. **Scope creep** — phạm vi phình ra ngoài dự định.

**YAGNI** — *"You Aren't Gonna Need It"* — đừng xây thứ chưa cần.

**ISP** — *Interface Segregation Principle*. Interface đừng chứa method không ai dùng.

**DRY** — *"Don't Repeat Yourself"* — đừng lặp code.

**Boilerplate** — *code khuôn mẫu*. Code dài dòng bắt buộc phải viết nhưng không mang giá
trị. VD 130 dòng LangGraph để gọi 3 hàm tuần tự.

**Regression / hồi quy** — thứ đang chạy tốt bị hỏng vì một thay đổi mới.

**Hotfix** — bản vá gấp, làm ngay không chờ quy trình đầy đủ.

**Trade-off** — *đánh đổi*. Được cái này thì mất cái kia.

---

## 3. Kiểm thử

**Test suite** — *bộ test*. Toàn bộ test của một project.

**Unit test** — test một mảnh nhỏ, không cần database.
**Integration test** — test có kết nối thật (Neo4j, MongoDB).
**End-to-end (E2E)** — test cả luồng từ đầu tới cuối.

**Mock / Fake / Stub** — *đồ giả*. Vật thay thế cho thành phần thật khi test.
VD `FakeRepo` giả làm `Neo4jGraphRepository` để test không cần database.

**Marker** — *nhãn*. Gắn nhãn cho test để lọc. `@pytest.mark.integration` = test này cần
database thật, `pytest -m "not integration"` sẽ bỏ qua.

**Collection error** — pytest không **nạp** được file test (thường do sai import). Một lỗi
loại này làm **cả bộ test** đỏ, không chỉ một file.

**TDD** — *Test-Driven Development*. Viết test trước, thấy nó **fail**, rồi mới viết code
cho nó pass. Bước "thấy fail" quan trọng: nó chứng minh test thật sự kiểm cái gì đó.

**Red / Green** — đỏ = test fail, xanh = test pass.

**Coverage** — *độ phủ*. Bao nhiêu phần code được test chạm tới.

**Tautological test** — *test lặp thừa*. Test không kiểm gì thật, VD tạo một object rồi
assert đúng những giá trị vừa truyền vào.

**Smoke test** — test nhanh xem "có chạy được không", chưa đi sâu.

---

## 4. Bảo mật

**Payload** — *tải trọng*. Chuỗi dữ liệu dùng để thử tấn công.

**Adversarial** — *đối kháng*. Thử nghiệm theo kiểu kẻ tấn công, cố tình tìm cách phá.

**Exploit** — *khai thác*. Lợi dụng lỗ hổng thành công thật.

**Bypass** — *vượt qua*. Lách được bộ lọc.

**Injection** — *chèn lệnh*. Nhét lệnh của mình vào chỗ đáng ra chỉ là dữ liệu.
VD `node.type` do LLM sinh bị nội suy thẳng vào câu Cypher.

**Prompt injection** — người dùng viết câu hỏi khiến LLM làm việc khác ý người thiết kế.
Nguy hiểm ở đây vì **LLM là thứ sinh ra câu Cypher**.

**SSRF** — *Server-Side Request Forgery*, "giả mạo request từ phía server". Bắt server
gọi mạng hộ mình. Nguy hiểm vì server **nằm bên trong** hạ tầng nên với tới được thứ mà
kẻ tấn công từ ngoài không với tới được.

**Metadata endpoint** — `169.254.169.254`. Địa chỉ đặc biệt trên AWS/GCP, **chỉ trả lời
cho request phát ra từ bên trong**, và thường chứa **credential** của máy chủ. Đây là
mục tiêu số một của SSRF.

**IAM credential** — thông tin đăng nhập của máy chủ với dịch vụ cloud. Lấy được là
chiếm được quyền của máy chủ đó.

**Blocklist / Blacklist** — *danh sách cấm*. Liệt kê thứ **không** được phép. Điểm yếu:
luôn thiếu sót, vì phải đoán trước mọi cách tấn công.

**Allowlist / Whitelist** — *danh sách cho phép*. Chỉ những thứ trong danh sách mới được
chạy, còn lại cấm hết. **An toàn hơn blocklist** vì thiếu sót nghiêng về phía an toàn.

**Fail-closed** — *hỏng thì đóng*. Khi không chắc thì **từ chối**. Ngược lại là
fail-open (không chắc thì cho qua) — nguy hiểm.

**Fail-loud** — *hỏng thì kêu to*. Có lỗi thì báo ngay và rõ, thay vì âm thầm chạy tiếp
với dữ liệu sai.

**Silent failure** — *thất bại im lặng*. Lỗi xảy ra nhưng hệ thống báo thành công. Đây
là bug #5 của bản audit.

**Defence-in-depth** — *phòng thủ nhiều lớp*. Nhiều lớp bảo vệ chồng nhau, một lớp thủng
thì còn lớp khác.

**Trust boundary** — *biên tin cậy*. Ranh giới giữa "dữ liệu tin được" và "dữ liệu không
tin được". Câu hỏi cốt lõi của spec B: biên đó nằm ở đâu.

**Sanitize** — *làm sạch*. Lọc bỏ ký tự nguy hiểm khỏi dữ liệu trước khi dùng.

**Parser** — *bộ phân tích cú pháp*. Phần của Neo4j đọc chuỗi Cypher và hiểu nó thành
lệnh. Lý do regex thua: regex nhìn **văn bản**, parser hiểu **cú pháp** — cùng một lệnh
viết được nhiều kiểu văn bản.

**RBAC** — *Role-Based Access Control*, phân quyền theo vai. Neo4j Community không có,
nên không tạo được user chỉ-đọc riêng.

---

## 5. Python và bất đồng bộ

**Async / await** — *bất đồng bộ*. Cách viết code để trong lúc chờ (mạng, DB) thì làm
việc khác thay vì đứng im.

**Event loop** — *vòng lặp sự kiện*. Bộ điều phối chạy các tác vụ async. **Block the
event loop** = một tác vụ đồng bộ chiếm chỗ khiến **mọi request khác đứng hình**. Đây là
bug #18 và #20.

**Thread pool** — *bể luồng*. `asyncio.to_thread(...)` đẩy việc đồng bộ ra đây để không
chặn event loop.

**Race condition** — *tranh chấp*. Hai luồng cùng chạy một đoạn và giẫm lên nhau.
**Lock** — *khoá*, để chỉ một luồng vào một lúc.

**Lazy init** — *khởi tạo trễ*. Chỉ tạo khi dùng lần đầu, không tạo lúc khởi động.

**Dataclass** — cách khai báo class chỉ chứa dữ liệu, ngắn gọn. **Frozen** = không sửa
được sau khi tạo.

**Type hint** — *chú thích kiểu*. `name: str`. Python **không ép buộc** lúc chạy — chỉ để
người đọc và công cụ kiểm tra.

**Docstring** — chuỗi mô tả đặt ngay dưới def/class. **Google style** = định dạng có
`Args:` / `Returns:` / `Raises:`.

**Exception** — *ngoại lệ*, lỗi được ném ra. **Typed domain exception** = loại lỗi tự
định nghĩa theo nghiệp vụ (`GraphExtractionError`) thay vì lỗi chung chung
(`ValueError`) — để nơi bắt biết chính xác chuyện gì xảy ra.

**Swallow an exception** — *nuốt lỗi*. Bắt lỗi rồi im lặng bỏ qua.

**Propagate** — *lan lên*. Để lỗi tự nổi lên cho lớp trên xử lý.

**Wrap** — *bọc*. Bắt lỗi rồi ném lại dưới dạng lỗi khác.

**Guard** — *chốt chặn*. Câu `if` kiểm tra điều kiện trước khi làm tiếp.

**Sentinel** — *giá trị canh*. Giá trị đặc biệt mang ý nghĩa riêng. Bug #6: dùng `True`
làm sentinel khiến phép kiểm tra **luôn đúng** với mọi implementation khác.

**Edge case** — *trường hợp biên*. Tình huống hiếm dễ bị bỏ sót (danh sách rỗng, số 0...).

**False positive** — *báo nhầm*. Chặn oan thứ vô hại. VD luật chặn `call` làm hỏng cả
node có nhãn `Call`.

---

## 6. Neo4j và LangGraph

**Graph database** — database lưu dữ liệu dạng **node** (nút) và **edge/relationship**
(quan hệ), thay vì bảng.

**Cypher** — ngôn ngữ truy vấn của Neo4j, vai trò như SQL với database quan hệ.

**Schema** — *lược đồ*. Mô tả graph có những loại node và quan hệ nào. Cần đưa vào prompt
để LLM biết mà sinh Cypher đúng.

**MERGE** — lệnh Cypher "có thì lấy, chưa có thì tạo" — tránh trùng lặp.

**Procedure vs Function** (Neo4j) — khác biệt quan trọng về bảo mật:
- **Procedure** gọi bằng `CALL apoc.load.json(...)`
- **Function** gọi thẳng: `RETURN apoc.text.join(...)` — **không cần `CALL`**

Luật chỉ chặn `CALL` sẽ bỏ lọt toàn bộ function. Đây là đường vượt cuối cùng ở spec B.

**APOC** — bộ thư viện mở rộng cho Neo4j. Rất mạnh, và chính vì mạnh nên nguy hiểm: nó có
procedure gọi mạng (`apoc.load.*`), ghi file (`apoc.export.*`), và **chạy chuỗi như
Cypher** (`apoc.cypher.runFirstColumnSingle`).

**Read transaction / access mode** — chạy câu lệnh ở chế độ chỉ-đọc, Neo4j tự từ chối
lệnh ghi. Điểm yếu: chỉ chặn lệnh **sửa graph**, không chặn gọi mạng hay ghi file.

**Text-to-Cypher** — cho LLM chuyển câu hỏi tiếng người thành Cypher.

**LangGraph** — thư viện dựng luồng xử lý AI dạng đồ thị các bước (node) nối bằng cạnh.

**Node** (LangGraph) — một bước trong luồng. Đừng nhầm với node của graph database.

**State** — dữ liệu truyền giữa các bước.

**Reducer** — quy tắc gộp khi **nhiều bước cùng ghi vào một ô state**. Nếu luồng chạy
tuần tự thì reducer vô dụng — đó là finding trong Task 4.

**Fan-out** — chia việc ra chạy **song song** rồi gộp lại.

**Checkpointer** — bộ lưu trạng thái, để hội thoại nhớ được lượt trước.

**Streaming / SSE** — trả lời **từng chữ một** thay vì đợi xong mới trả. SSE
(Server-Sent Events) là cách đẩy dữ liệu dần từ server xuống trình duyệt.

**Chunk** — *mẩu*. Tài liệu dài bị cắt thành các mẩu nhỏ để LLM xử lý được.

**Embedding / Vector store / RAG** — cách tìm kiếm theo ngữ nghĩa bằng vector. Dự án này
**không** dùng, chỉ nhắc tới khi bàn phương án thay thế.

---

## 7. Git

**Branch** — *nhánh*. Bản làm việc song song, không ảnh hưởng bản chính.
**Commit** — một lần lưu thay đổi, kèm mô tả.
**Diff** — phần khác biệt giữa hai phiên bản.
**Merge** — nhập nhánh vào bản chính.
**Merge base** — commit mà nhánh tách ra từ đó.
**Revert** — quay lại trạng thái trước.
**Staged** — đã đánh dấu để đưa vào commit tới.
**Untracked** — file git chưa quản lý. Thư mục `src/` ở gốc repo từng thuộc loại này —
nhìn như code thật nhưng git không biết nó tồn tại.
**Gitignore** — danh sách file cố tình không đưa vào git (`.env`, `__pycache__`).
