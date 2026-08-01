# Đưa hai service về đúng chuẩn `ai-clean-arch` (giữ LangGraph làm orchestrator)

> **Chưa quen thuật ngữ?** Xem [từ điển thuật ngữ](../THUAT-NGU.md) — giải thích các từ tiếng Anh dùng trong tài liệu này, kèm ví dụ có thật trong repo.

Ngày: 2026-08-01
Trạng thái: chờ review

## 1. Bối cảnh

Audit toàn bộ `services/ingest-service` và `services/chat-service` đối chiếu skill `ai-clean-arch` phát hiện 18 điểm không tuân thủ, trong đó 4 điểm là bug thật (không chỉ lệch style).

Nguyên nhân gốc: **orchestration nghiệp vụ nằm ở Layer 5 (AI) thay vì Layer 2 (Application).**

- `ai/providers/langgraph_ingestion_service.py` điều phối toàn bộ luồng loader → extractor → repo.
- `ai/providers/langgraph_chat_service.py` điều phối toàn bộ luồng chat, quản checkpointer, xử lý lỗi.
- Hệ quả: `IngestDocumentsUseCase.execute` và `ChatGraphUseCase.execute` là pass-through một dòng. Xoá cả hai đi hệ thống vẫn chạy y nguyên.

Skill quy định `ai/providers/` là *"chỉ I/O thuần"* và Layer 2 là nơi điều phối. Code làm ngược lại.

## 2. Quyết định kiến trúc trung tâm

**LangGraph giữ vai orchestrator. Layer 2 là boundary layer.**

Bốn phương án đã được cân nhắc:

| Phương án | Layer 2 điều phối? | LangGraph còn vai? | Findings sửa được |
|---|---|---|---|
| Xoá UseCase rỗng, để service làm tất | Không có Layer 2 | Toàn bộ | Không sửa "Layer 2 rỗng", còn xoá luôn Layer 2 |
| UseCase điều phối, LangGraph chỉ giữ vòng self-repair | Có | Còn 3 node + 1 retry loop | Toàn bộ |
| **LG-1: LangGraph điều phối, làm sạch mọi thứ khác** | Không (boundary) | Toàn bộ | **cả 18** |
| Đặt graph vào `application/workflows/` | Không | Toàn bộ | Bị loại: `application/workflows/` không có trong cây thư mục skill quy định, và khiến Layer 2 phải import `langgraph` |

**Chọn LG-1.** Lý do:

1. Người dùng nêu yêu cầu rõ ràng: giữ LangGraph. User instruction đứng trên skill.
2. Phương án "UseCase điều phối" khiến LangGraph gần như vô dụng — phần còn lại là một graph 3 node với một vòng retry, thứ mà `for attempt in range(3)` làm được. Giữ một dependency nặng để chạy một vòng lặp là dùng nửa vời.
3. LG-1 sửa **cả 18 findings** ở mục 3. Điểm duy nhất còn lại là **nguyên nhân gốc ở mục 1** — "Layer 2 không điều phối" — vốn không nằm trong danh sách findings vì nó là bất đồng triết lý giữa hai framework orchestration (LangGraph và Clean Architecture Layer 2), không phải một lỗi cục bộ. Nó được giải quyết bằng cách định nghĩa lại vai của Layer 2 ở mục 2.1, chứ không phải bằng cách sửa code.

Riêng #12 (thiếu UseCase test) được thoả theo dạng **dịch chuyển**: UseCase test vẫn có nhưng mỏng (contract test), còn test nghiệp vụ thật nằm ở tầng nodes + graph với mock interface. Xem mục 8.

### 2.1 Vai của Layer 2 dưới LG-1

UseCase **mỏng nhưng không rỗng**. Trách nhiệm cụ thể:

- Sở hữu `Command` — hợp đồng đầu vào có kiểu.
- Sở hữu contract đầu ra có kiểu (`IngestionResult`, `List[ChatMessage]`, `AsyncIterator[ChatEvent]`).
- Là **cửa duy nhất** Presentation được phép gọi. Controller không bao giờ chạm `ai/` hay `infrastructure/`.
- Log business event.

Đây là lệch chuẩn skill có chủ ý, ghi lại ở đây để người đọc sau không tưởng là sơ suất.

### 2.2 Nguyên tắc phân tầng áp dụng xuyên suốt

> Layer 5 (AI) **được phép** biết LangChain/LangGraph — đó là lý do nó tồn tại.
> Layer 5 **không được phép** biết DB client.

Nên `llm: BaseChatModel` trong node là hợp lệ (`BaseChatModel` là abstract base của LangChain, và Layer 5 vốn thuộc về LangChain). Còn `qa_graph: Neo4jGraph` thì không — đó là client hạ tầng.

### 2.3 Quyết định trước đây được giữ nguyên

`docs/superpowers/specs/2026-07-30-chatbot-microservices-design.md:73` chốt: *"Mongo là nguồn lưu trữ duy nhất cho nội dung hội thoại, qua LangGraph checkpointer chính thức."*

LG-1 **giữ nguyên** quyết định này. `MongoDBSaver` và toàn bộ khối workaround ở `langgraph_chat_service.py:38-63` (`asyncio.to_thread`, double-checked locking, `__enter__()` thủ công) không thay đổi — không đẹp, nhưng đúng và đã có comment giải thích đầy đủ. Không migration, không đổi collection, không mất lịch sử hội thoại.

Ghi chú: phương án "UseCase điều phối" sẽ đảo lại quyết định trên (thay checkpointer bằng `IConversationMemory` tường minh, vì checkpointer chỉ từng được dùng như message store — không có `interrupt`, `aupdate_state`, `checkpoint_id`, time-travel hay resume-mid-graph trong `services/chat-service/src`). Vì không chọn phương án đó, việc này không xảy ra.

## 3. Danh sách findings

| # | Mức | Vị trí | Vấn đề |
|---|---|---|---|
| 1 | Cao | `chat .../application/use_cases/chat_graph.py:12-24` | Hai UseCase bị nhồi vào một class: `execute()` + `get_history()`. `get_history(thread_id: str)` không có Command |
| 2 | Cao | `application/use_cases/chat_graph.py` vs `ai/agents/langgraph/chat_graph.py` | Hai file khác layer trùng tên |
| 3 | Cao | `ingest .../interfaces/ingestion_service.py:8`, `chat .../interfaces/graph_qa_service.py:10`, `ingest_documents.py:19` | `dict` thô làm hợp đồng xuyên layer; UseCase index `result['nodes_count']` |
| 4 | Cao | `ingest .../langgraph/nodes.py:16`, `chat .../langgraph/chat_graph.py:18`, `langgraph_chat_service.py:27`, `chat .../di_container.py:20-25` | Concrete type ở chỗ skill bắt buộc interface: `GeminiGraphExtractor`, `Neo4jGraph` |
| 5 | **Bug** | `ingest .../ai/providers/llm_extractor.py:56-58` | Nuốt mọi exception, trả graph rỗng → ingest báo `status: "saved"`, `nodes_count: 0`. Thất bại im lặng |
| 6 | **Bug** | `ingest .../langgraph/nodes.py:35` | `getattr(repo, "graph", True) is None` — node dò thuộc tính nội tại của impl; sentinel `True` khiến check luôn pass với impl khác |
| 7 | **Bug** | `scripts/run_pilot_ingestion.py:20`, `scripts/run_batch_ingestion.py:13` | `IngestDocumentsUseCase()` thiếu tham số bắt buộc → `TypeError` (đã verify chạy thật). Hardcode `~/workspaces/study/mlops/...`. `import sys` dư |
| 8 | **Bug** | `ingest .../repositories/neo4j_repository.py:26,57` | `raise RuntimeError` thay vì typed domain exception; `__init__:19-21` swallow lỗi kết nối, I/O trong constructor |
| 9 | Trung | `core/config.py:11` (cả hai service) | `NEO4J_PASSWORD: str = "password123"` — credential trong source, và default làm mất validation lúc boot |
| 10 | Thấp | `ingest .../core/config.py:12` | `MONGODB_URI` dead config — không dùng ở đâu, ingest không có dependency Mongo |
| 11 | Trung | `chat .../langgraph/chat_nodes.py:83-91` | `_assert_read_only` là business rule bảo mật nhưng là hàm rời ở Layer 5 — ai quên gọi thì rule mất hiệu lực |
| 12 | Trung | `tests/` cả hai service | Không có UseCase test (mock interfaces) và domain test ở bất kỳ đâu. Không có `tests/features/knowledge_graph/application/` |
| 13 | Thấp | `chat .../domain/exceptions.py:9`, `ingest .../domain/exceptions.py:3` | Exception chết do copy-paste: `DocumentIngestionError` (chat), `GraphQueryError` (ingest) |
| 14 | Thấp | `chat .../presenters/http_kg_presenter.py`, `http_kg_controller.py:32` | Thiếu response schema; `get_chat_history` trả dict thô |
| 15 | Thấp | `ingest .../interfaces/graph_repository.py:14` | `execute_query` không ai gọi — method dư trên interface (vi phạm ISP) |
| 16 | Thấp | Nhiều file | Docstring Google-style tiếng Việt thiếu `Args`/`Returns`/`Raises`; `graph_entity.py` thiếu `Attributes` |
| 17 | Trung | `chat .../tests/.../ai/providers/test_langgraph_chat_service.py:17-19,48-50` | Integration test (dựng Neo4j + Mongo thật) đặt ở thư mục unit test, thiếu `@pytest.mark.integration` → `uv run pytest` trên máy sạch fail vì lý do không liên quan code |
| 18 | **Bug** | `chat .../langgraph/chat_nodes.py:56` | `graph.refresh_schema()` là I/O đồng bộ gọi trong async node → **chặn event loop** mỗi lượt chat, block cả request khác |

### 3.1 Những điểm KHÔNG tính là vi phạm

Ghi lại để không ai mất thời gian sửa:

- `src/` ở root repo: `git ls-files src` trả về rỗng — chỉ còn `__pycache__` chưa tracked. Là việc dọn máy local, không phải vấn đề kiến trúc.
- Duplicate `core/config.py` / `core/logging.py` giữa hai service: **đúng** với microservices có `pyproject.toml` và venv riêng. Quy tắc `shared/` của skill nói về tái dùng cross-feature trong một project.
- `services/chat-ui` dùng `os.environ.get` thay vì pydantic-settings: là thin Chainlit UI, ngoài phạm vi skill (skill nhắm FastAPI feature backend).
- Entity chỉ chứa dữ liệu (`NodeEntity`, `EdgeEntity`, `DocumentChunk`): hợp lý cho DTO đồ thị.

## 4. Naming và ranh giới trừu tượng

Phân biệt áp dụng khi đặt tên interface:

| Thành phần | Bản chất | Xuất hiện ở đâu |
|---|---|---|
| `Graph` | **Domain concept** — feature là `knowledge_graph`, entity là `NodeEntity`/`EdgeEntity` | Được có trong tên interface |
| `Cypher` | Ngôn ngữ query của Neo4j — chi tiết hạ tầng | Chỉ trong `CypherQuery` (xem lý do dưới), không trong domain event |
| `Neo4j` | Vendor | Chỉ trong tên impl: `Neo4jSchemaProvider`, `Neo4jReadOnlyQueryService`, `Neo4jGraphRepository` |
| `LangGraph` | Framework | Chỉ trong tên impl: `LangGraphChatService`, `LangGraphIngestionService` |

Quyết định cụ thể:

- **`IGraphSchemaProvider` giữ chữ "Graph".** Bỏ đi thành `ISchemaProvider` thì mất nghĩa ("schema của cái gì?") mà không mua được khả năng thay thế nào — `Neo4j` đã bị giới hạn ở impl.
- **`IGraphQAService` → `IGraphQuestionAnswerer`.** "QA" là viết tắt mơ hồ (Question Answering hay Quality Assurance). Đổi tên không ảnh hưởng cấu trúc.
- **`CitationEvent` không mang type `CypherQuery`.** Dùng `query: str` — domain event không nói tên ngôn ngữ query. Đây là chỗ rò rỉ thật, nghiêm trọng hơn tên interface.
- **`CypherQuery` vẫn ở domain.** Nó mang business rule bảo mật (chặn câu lệnh ghi), và rule đó bản chất được diễn đạt bằng từ khoá Cypher. Làm nó chung chung là xoá đúng phần validation vốn là lý do nó tồn tại.
- **KHÔNG** trừu tượng hoá `IReadOnlyGraphQuery` thành `IKnowledgeRetriever.retrieve(question) -> RetrievalResult`. Đó là thiết kế lại toàn bộ luồng, và là speculative generality cho một lần thay hạ tầng chưa được lên kế hoạch. YAGNI.

## 5. Thiết kế — chat-service

### 5.1 `CypherQuery` value object (sửa #11)

```python
# domain/entities/cypher_query.py   [MỚI]
FORBIDDEN_KEYWORDS = ("CREATE", "MERGE", "DELETE", "SET", "REMOVE", "DROP")
FORBIDDEN_PATTERNS = (
    (r"\bAPOC\.REFACTOR\.", "APOC.REFACTOR"),
    (r"\bAPOC\.PERIODIC\.", "APOC.PERIODIC"),
    (r"\bLOAD\s+CSV\b", "LOAD CSV"),
)


@dataclass(frozen=True)
class CypherQuery:
    """Câu Cypher chỉ-đọc. Không thể khởi tạo một câu lệnh ghi.

    Attributes:
        text (str): Nội dung câu lệnh Cypher.

    Raises:
        GraphQueryError: Nếu chứa từ khoá ghi, APOC write procedure, hoặc LOAD CSV.
    """
    text: str

    def __post_init__(self) -> None:
        """Validate ngay khi khởi tạo — không tồn tại instance không hợp lệ."""
        upper = self.text.upper()
        for kw in FORBIDDEN_KEYWORDS:
            if re.search(rf"\b{kw}\b", upper):
                raise GraphQueryError(f"Câu Cypher chứa từ khoá ghi bị cấm: {kw}")
        for pattern, label in FORBIDDEN_PATTERNS:
            if re.search(pattern, upper):
                raise GraphQueryError(f"Câu Cypher chứa từ khoá ghi bị cấm: {label}")
```

Hiện tại `_assert_read_only` là hàm rời ở Layer 5 — ai quên gọi thì rule mất hiệu lực. Thành value object thì **không tồn tại instance nào không hợp lệ**. Đây cũng đúng anti-pattern table của skill (*"Entity không có hành vi nào" → "Tích hợp validation/state logic vào Entity"*).

Giữ nguyên bộ `FORBIDDEN_KEYWORDS` / `FORBIDDEN_PATTERNS` hiện có, kèm comment giải thích lý do có `FORBIDDEN_PATTERNS` riêng (APOC procedure có dấu chấm, `LOAD CSV` là hai từ nên không dùng chung khuôn `\b{kw}\b`).

### 5.2 `IGraphSchemaProvider` (sửa #4, #18)

```python
# domain/interfaces/graph_schema_provider.py   [MỚI]
class IGraphSchemaProvider(abc.ABC):
    """Cung cấp schema đồ thị để đưa vào prompt sinh Cypher."""

    @abc.abstractmethod
    async def get_schema(self) -> str:
        """Lấy schema đồ thị hiện tại.

        Returns:
            str: Mô tả schema dạng text.
        """
        ...
```

```python
# infrastructure/repositories/neo4j_schema_provider.py   [MỚI]
class Neo4jSchemaProvider(IGraphSchemaProvider):
    """Bọc langchain_neo4j.Neo4jGraph — client hạ tầng không lọt ra AI layer."""

    def __init__(self) -> None:
        self._graph = Neo4jGraph(
            url=settings.NEO4J_URI,
            username=settings.NEO4J_USERNAME,
            password=settings.NEO4J_PASSWORD,
        )

    async def get_schema(self) -> str:
        """Refresh và trả schema. `refresh_schema()` là I/O đồng bộ nên phải
        đẩy ra thread pool — gọi trực tiếp trong coroutine sẽ chặn event loop."""
        await asyncio.to_thread(self._graph.refresh_schema)
        return self._graph.schema
```

Điều này sửa luôn #18: `chat_nodes.py:56` hiện gọi `graph.refresh_schema()` đồng bộ trong async node, chặn event loop mỗi lượt chat. Đúng loại lỗi mà `langgraph_chat_service.py:38-63` đã cẩn thận xử lý cho Mongo nhưng bỏ sót ở đây.

### 5.3 Typed events thay `dict` thô (sửa #3)

```python
# domain/entities/chat_event.py   [MỚI]
@dataclass
class TokenEvent:
    """Một mảnh câu trả lời đang được stream."""
    content: str


@dataclass
class CitationEvent:
    """Nguồn trích dẫn: câu truy vấn đã chạy và kết quả thô."""
    query: str
    rows: List[Dict[str, Any]]


@dataclass
class DoneEvent:
    """Kết thúc lượt trả lời."""


@dataclass
class ErrorEvent:
    """Lỗi xảy ra trong lượt trả lời."""
    message: str


ChatEvent = TokenEvent | CitationEvent | DoneEvent | ErrorEvent
```

```python
# domain/entities/chat_message.py   [MỚI]
@dataclass
class ChatMessage:
    """Một tin nhắn trong lịch sử hội thoại.

    Attributes:
        role (str): "human" hoặc "ai".
        content (str): Nội dung dạng chuỗi phẳng.
    """
    role: str
    content: str
```

```python
# domain/interfaces/graph_question_answerer.py   [ĐỔI TÊN từ graph_qa_service.py]
class IGraphQuestionAnswerer(abc.ABC):
    """Dịch vụ hỏi đáp streaming, có nhớ hội thoại, trên Knowledge Graph."""

    @abc.abstractmethod
    def stream_answer(self, thread_id: str, question: str) -> AsyncIterator[ChatEvent]:
        ...

    @abc.abstractmethod
    async def get_history(self, thread_id: str) -> List[ChatMessage]:
        ...
```

Việc serialize `ChatEvent` → JSON cho SSE chuyển về controller. Domain hết biết đến hình dạng wire.

### 5.4 Nodes chỉ chạm interface (sửa #4)

```python
async def generate_cypher_node(
    state: ChatGraphState,
    llm: BaseChatModel,
    schema_provider: IGraphSchemaProvider,
) -> Dict[str, Any]:
    """Node 2: Sinh câu Cypher từ câu hỏi độc lập, dựa trên schema hiện tại."""
    schema = await schema_provider.get_schema()
    ...
    return {"cypher_query": CypherQuery(text=_extract_cypher(result.text))}
```

- `_assert_read_only` bị xoá — validation đã nằm trong `CypherQuery.__post_init__`.
- `_extract_cypher` **giữ lại**: parse output LLM là đúng việc của Layer 5.
- `execute_cypher_node` nhận state đã mang `CypherQuery` đã validate, chỉ gọi `read_only_service.run_read_query(cypher.text)`.
- `ChatGraphState.cypher_query` đổi type từ `str` sang `CypherQuery`.

### 5.5 Service bỏ `Neo4jGraph` khỏi signature (sửa #4)

```python
class LangGraphChatService(IGraphQuestionAnswerer):
    def __init__(
        self,
        llm: BaseChatModel,
        schema_provider: IGraphSchemaProvider,      # thay qa_graph: Neo4jGraph
        read_only_service: IReadOnlyGraphQuery,
    ) -> None: ...
```

`stream_answer` trả `AsyncIterator[ChatEvent]` — map từ output LangGraph sang typed event tại đây.

`MongoDBSaver` và khối `_ensure_agent` (`:38-63`) **giữ nguyên** cùng toàn bộ comment giải thích.

### 5.6 Tách hai UseCase (sửa #1, #2)

```
application/use_cases/ask_graph_question.py   [MỚI]
application/use_cases/get_chat_history.py     [MỚI]
application/use_cases/chat_graph.py           [XOÁ — hết trùng tên với ai/.../chat_graph.py]
```

```python
@dataclass
class AskGraphQuestionCommand:
    """Input payload cho UseCase hỏi đáp.

    Attributes:
        thread_id (str): Định danh phiên hội thoại.
        question (str): Câu hỏi tự nhiên.
    """
    thread_id: str
    question: str


@dataclass
class AskGraphQuestionUseCase:
    """Boundary giữa HTTP và dịch vụ hỏi đáp đồ thị.

    Attributes:
        question_answerer (IGraphQuestionAnswerer): Dịch vụ trả lời streaming.
    """
    question_answerer: IGraphQuestionAnswerer

    async def execute(self, command: AskGraphQuestionCommand) -> AsyncIterator[ChatEvent]:
        """Chuyển tiếp luồng event từ dịch vụ trả lời.

        Args:
            command (AskGraphQuestionCommand): Payload từ controller.

        Yields:
            ChatEvent: token / citation / done / error.
        """
        logger.info(f"[AskGraphQuestion] thread={command.thread_id}")
        async for event in self.question_answerer.stream_answer(
            command.thread_id, command.question
        ):
            yield event


@dataclass
class GetChatHistoryCommand:
    """Input payload cho UseCase lấy lịch sử."""
    thread_id: str


@dataclass
class GetChatHistoryUseCase:
    """Boundary lấy lại lịch sử hội thoại đã lưu."""
    question_answerer: IGraphQuestionAnswerer

    async def execute(self, command: GetChatHistoryCommand) -> List[ChatMessage]:
        """Trả toàn bộ lịch sử theo thread_id."""
        return await self.question_answerer.get_history(command.thread_id)
```

DI container thêm hai provider `Factory` riêng thay cho `chat_use_case` cũ.

### 5.7 Presenter và controller (sửa #14)

```python
# presentation/presenters/http_kg_presenter.py
class ChatRequest(BaseModel): ...            # giữ

class ChatMessageResponse(BaseModel):        # MỚI
    role: str
    content: str

class ChatHistoryResponse(BaseModel):        # MỚI
    thread_id: str
    messages: List[ChatMessageResponse]
```

Controller chịu trách nhiệm map `ChatEvent` → JSON cho SSE (`{"type": "token", "content": ...}` giữ nguyên hình dạng wire hiện tại để `chat-ui` không phải sửa) và `List[ChatMessage]` → `ChatHistoryResponse`.

Hợp đồng wire với `services/chat-ui` **không đổi** — `app.py` không cần sửa gì.

## 6. Thiết kế — ingest-service

### 6.1 `IChunkExtractor` (sửa #4)

```python
# domain/interfaces/chunk_extractor.py   [MỚI]
class IChunkExtractor(abc.ABC):
    """Bóc tách đồ thị từ một đoạn văn bản."""

    @abc.abstractmethod
    async def extract(self, chunk: DocumentChunk) -> KnowledgeGraphEntity:
        """Bóc tách node và edge từ MỘT chunk.

        Args:
            chunk (DocumentChunk): Đoạn văn bản cần xử lý.

        Raises:
            GraphExtractionError: Khi LLM thất bại.

        Returns:
            KnowledgeGraphEntity: Node và edge tìm được.
        """
        ...
```

`ai/providers/llm_extractor.py` → `ai/providers/gemini_chunk_extractor.py`, implement `IChunkExtractor`. `nodes.py:16` hết type hint concrete.

### 6.2 Bug #5 — hết thất bại im lặng

`GeminiChunkExtractor.extract` **raise `GraphExtractionError`** thay vì `return KnowledgeGraphEntity(nodes=[], edges=[])`.

Node `extract_knowledge_node` bắt lỗi **theo từng chunk**, log, và đếm:

- Một phần chunk lỗi → `failed_chunks` tăng, tiếp tục các chunk còn lại.
- **Mọi** chunk đều lỗi → node raise `GraphExtractionError`.

Lý do không raise ngay chunk đầu: batch 100 file mà một chunk flaky thì mất cả lượt. Lý do không im lặng: đó chính là bug hiện tại.

`failed_chunks` nổi lên tới `IngestResponse` để người gọi luôn thấy.

### 6.3 State — bỏ reducer vô dụng

```python
class GraphExtractionState(TypedDict):
    source_path: str
    chunks: List[DocumentChunk]
    extracted_nodes: List[NodeEntity]      # bỏ Annotated[..., operator.add]
    extracted_edges: List[EdgeEntity]      # bỏ Annotated[..., operator.add]
    failed_chunks: int                     # MỚI
    status: str
```

`operator.add` reducer chỉ có nghĩa khi nhiều node ghi song song vào cùng một key. Pipeline hiện tại tuyến tính (`START → load_and_split → extract_knowledge → save_to_neo4j → END`) nên reducer đang vô dụng — đổi thành `List` thường cho khớp thực tế.

### 6.4 Bug #6, #8 — bỏ probe nội tại, typed exception

```python
if getattr(repo, "graph", True) is None:    # XOÁ khỏi save_to_neo4j_node
```

Thay bằng: `Neo4jGraphRepository.__init__` chỉ lưu tham số cấu hình, **không** dựng `Neo4jGraph` và **không** bắt exception. `Neo4jGraph` được dựng ở lần gọi `save_graph` đầu tiên và cache lại (lazy init); nếu dựng thất bại thì raise `GraphRepositoryNotConnectedError` (thay `RuntimeError`) và không cache. Node để exception propagate, service map thành `DocumentIngestionError`.

Cách này bỏ được I/O trong constructor mà vẫn giữ được hành vi hiện tại là container khởi động được khi Neo4j chưa sẵn sàng — chỉ khác ở chỗ lỗi nổ ra đúng lúc và đúng loại, thay vì bị nuốt rồi lộ ra dưới dạng `.graph is None` ở nơi khác.

Node hết dò thuộc tính `.graph` — chỉ giao tiếp qua `IGraphRepository`.

### 6.5 Typed result thay `dict` (sửa #3)

```python
# domain/entities/ingestion_result.py   [MỚI]
@dataclass
class IngestionResult:
    """Kết quả một lượt nạp tài liệu.

    Attributes:
        source_path (str): Đường dẫn đã xử lý.
        nodes_count (int): Số node đã nạp.
        edges_count (int): Số edge đã nạp.
        failed_chunks (int): Số chunk bóc tách thất bại.
    """
    source_path: str
    nodes_count: int
    edges_count: int
    failed_chunks: int
```

`IIngestionService.process_document(...) -> IngestionResult`. UseCase hết `result['nodes_count']`; controller hết bới dict.

`LangGraphIngestionService.process_document` bỏ `except Exception` bao trùm (`:39`) — chỉ bắt `GraphExtractionError` và `GraphRepositoryNotConnectedError`, wrap thành `DocumentIngestionError`. Lỗi ngoài dự kiến để propagate thành 500 thật, không bị che.

### 6.6 UseCase

```python
@dataclass
class IngestDocumentsUseCase:
    """Boundary giữa HTTP và dịch vụ nạp tài liệu.

    Attributes:
        ingestion_service (IIngestionService): Dịch vụ nạp và bóc tách.
    """
    ingestion_service: IIngestionService

    async def execute(self, command: IngestDocumentsCommand) -> IngestionResult:
        """Chuyển tiếp yêu cầu nạp tài liệu.

        Args:
            command (IngestDocumentsCommand): Payload từ controller.

        Raises:
            DocumentIngestionError: Khi nạp hoặc bóc tách thất bại.

        Returns:
            IngestionResult: Số lượng node/edge đã nạp và số chunk lỗi.
        """
        logger.info(f"[IngestDocuments] Bắt đầu: {command.source_path}")
        return await self.ingestion_service.process_document(command.source_path)
```

Vẫn mỏng — đó là bản chất LG-1, đã ghi rõ ở mục 2.1. Nhưng trả typed object và sở hữu Command.

### 6.7 Mapper (sửa #12)

```
infrastructure/mappers/neo4j_graph_mapper.py   [MỚI]
```

Tách việc dựng Cypher params khỏi `Neo4jGraphRepository.save_graph` (hiện inline ở `:29-49`). Repository chỉ còn lo giao tiếp DB.

## 7. Dọn chung

| # | Việc |
|---|---|
| 7 | Hai script chết: lấy UseCase từ `KGContainer` thay vì khởi tạo trực tiếp; đường dẫn qua tham số CLI thay vì hardcode `~/workspaces/study/mlops/...`; bỏ `import sys` dư ở `run_batch_ingestion.py` |
| 9 | `NEO4J_PASSWORD: str` bỏ default `"password123"` (cả hai service) → app fail loud khi thiếu env. **Đây là breaking change cho local dev**: `.env.example` và `docker-compose.yml` **bắt buộc** cập nhật kèm, và `.env` trên máy dev phải có `NEO4J_PASSWORD` trước khi merge — nếu không, `uv run` sẽ fail ngay lúc boot thay vì lúc query |
| 10 | Bỏ `MONGODB_URI` khỏi `ingest-service/src/core/config.py` |
| 13 | Bỏ `DocumentIngestionError` khỏi chat-service; bỏ `GraphQueryError` khỏi ingest-service |
| 15 | Bỏ `IGraphRepository.execute_query` và impl tương ứng |
| 16 | Bổ sung docstring Google-style tiếng Việt đủ `Args`/`Returns`/`Raises` cho mọi file được chạm tới; `graph_entity.py` thêm `Attributes` |
| — | Domain exception mới: `GraphExtractionError`, `GraphRepositoryNotConnectedError` (ingest-service) |
| — | `rm -rf src/ __pycache__/` ở root repo (chỉ còn `.pyc` chưa tracked) |

## 8. Chiến lược kiểm thử

**Điểm quan trọng: test hiện tại KHÔNG dùng được làm lưới an toàn.** `test_langgraph_chat_service.py:17-19,48-50` dựng `Neo4jGraph` và `Neo4jReadOnlyQueryService` thật, và service mở kết nối Mongo thật trong `_ensure_agent`. Không chạy được trên máy sạch. Nên không được dùng "test vẫn pass" làm bằng chứng refactor đúng.

Lưới an toàn thật là các test dưới đây, **viết trong cùng change, không phải sau**:

| Loại | Nội dung | Mock | Marker |
|---|---|---|---|
| **Domain** | `test_cypher_query.py` — chặn `CREATE`/`MERGE`/`DELETE`/`SET`/`REMOVE`/`DROP`, `APOC.REFACTOR`/`APOC.PERIODIC`, `LOAD CSV`; nhận câu đọc hợp lệ. `test_graph_entity.py` | Không | — |
| **Nghiệp vụ (nodes + graph)** | Luồng chat 4 node và luồng ingest 3 node với mock `IGraphSchemaProvider`, `IReadOnlyGraphQuery`, `IChunkExtractor`, `IGraphRepository` + fake LLM. **Đây là nơi test nghiệp vụ thật dưới LG-1** | Tất cả interface | — |
| **UseCase** | Mock `IGraphQuestionAnswerer` / `IIngestionService` — contract test cho 3 UseCase | Tất cả interface | — |
| **Integration** | `Neo4jSchemaProvider`, `Neo4jReadOnlyQueryService`, `Neo4jGraphRepository`, `LangGraphChatService` + Mongo thật | Không | `@pytest.mark.integration` |

Đổi thêm:

- `test_langgraph_chat_service.py` được đánh `@pytest.mark.integration` và chuyển sang thư mục integration (sửa #17).
- Thêm `markers = ["integration: cần Neo4j và Mongo thật"]` vào `[tool.pytest.ini_options]` của cả hai `pyproject.toml`.
- Cấu trúc `tests/` mirror `src/`, bổ sung `tests/features/knowledge_graph/application/use_cases/` và `tests/features/knowledge_graph/domain/` (hiện không tồn tại ở cả hai service).

Naming theo skill: file `test_<tên_file_src>.py`, function `test_<what>_when_<condition>_should_<result>`, fixture là danh từ rõ nghĩa.

## 9. Thứ tự thực hiện

Làm **ingest-service trước** — service nhỏ hơn, không có streaming và không có persistence phức tạp. Validate pattern (interface hoá node dependency, typed result, typed exception, test 4 tầng) trên đó trước khi chạm chat-service.

1. **ingest-service**: `IChunkExtractor` + `IngestionResult` + domain exception mới → sửa nodes/service/repository/mapper → config (#9, #10) → dead exception (#13), `execute_query` (#15) → scripts (#7) → test 4 tầng.
2. **chat-service**: `CypherQuery` + `ChatEvent` + `ChatMessage` + `IGraphSchemaProvider`/`Neo4jSchemaProvider` → đổi tên `IGraphQAService` → sửa nodes/service/DI → tách 2 UseCase (#1, #2) → presenter/controller (#14) → test 4 tầng + đánh dấu integration (#17).
3. **Dọn chung**: docstring (#16), `rm -rf src/ __pycache__/`.

Mỗi bước phải để repo ở trạng thái test xanh trước khi sang bước sau. **"Test xanh" ở đây nghĩa là `uv run pytest -m "not integration"`** — không phải toàn bộ test suite. Theo mục 8, các integration test cần Neo4j và Mongo thật nên không chạy được trên máy sạch; đặt chúng vào gate của từng bước sẽ tạo ra một điều kiện không thể đạt. Integration test chạy riêng khi có `docker compose up`.

## 10. Ngoài phạm vi

- Fan-out song song cho ingest (LangGraph `Send`) — sẽ làm ingest nhanh hơn đáng kể, nhưng là feature mới, không thuộc lần dọn conformance này.
- Self-repair loop sinh lại Cypher khi Neo4j từ chối — feature mới.
- Thay `MongoDBSaver` bằng `IConversationMemory` tường minh — đã bị loại ở mục 2.
- Trừu tượng hoá `IReadOnlyGraphQuery` để đổi hạ tầng lưu trữ — đã bị loại ở mục 4 (YAGNI).
- Đưa `services/chat-ui` vào chuẩn clean architecture — ngoài phạm vi skill.
- Scale ngang nhiều instance — giữ nguyên ghi chú ở spec `2026-07-30`.
