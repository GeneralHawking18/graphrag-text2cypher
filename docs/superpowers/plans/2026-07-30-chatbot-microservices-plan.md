# Chatbot GraphRAG & Microservices Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Hoàn tất chatbot GraphRAG (bộ nhớ hội thoại persistent, streaming, trích dẫn nguồn) và triển khai lại toàn bộ hệ thống theo kiến trúc microservices (`services/ingest-service`, `services/chat-service`, `services/chat-ui`, `neo4j`, `mongodb`) với Chainlit làm giao diện.

**Architecture:** Thay `GraphCypherQAChain` bằng 1 LangGraph state machine tường minh (`condense_question → generate_cypher → execute_cypher → synthesize_answer`) với checkpoint Mongo (`langgraph-checkpoint-mongodb`) cho bộ nhớ đa lượt, stream chỉ token của node cuối, chặn ghi bằng keyword blocklist + Neo4j read-transaction (`RoutingControl.READ`). Sau khi pipeline chạy đúng trong layout hiện tại, tách code sang `services/` (mỗi service tự `pyproject.toml`/Dockerfile, dùng chung code bằng copy nhân bản), rồi dựng Chainlit UI gọi sang `chat-service` qua SSE.

**Tech Stack:** FastAPI, LangGraph 1.2.9, LangChain (`init_chat_model`, Gemini), `langchain-neo4j`, driver `neo4j` (Python), `langgraph-checkpoint-mongodb`, MongoDB, Neo4j 5.20 Community Edition, Chainlit, `dependency-injector`, `uv`, Docker Compose, pytest + pytest-asyncio.

## Global Constraints

- Spec gốc: `docs/superpowers/specs/2026-07-30-chatbot-microservices-design.md` — mọi task bên dưới phải khớp với spec này.
- Neo4j là **Community Edition** (`neo4j:5.20`) — không có RBAC/tài khoản riêng. Chặn ghi bắt buộc bằng 2 lớp: keyword blocklist (ứng dụng) + `RoutingControl.READ` (server-side, đã kiểm chứng thực nghiệm chặn được `CREATE`/`MERGE`/... với lỗi `Neo.ClientError.Statement.AccessMode`).
- Mongo (qua `langgraph-checkpoint-mongodb`, KHÔNG dùng `motor`) là nguồn lưu trữ hội thoại duy nhất. Không bật data layer riêng của Chainlit.
- Chỉ node `synthesize_answer` được stream token ra client (đã kiểm chứng thực nghiệm: `agent.astream(..., stream_mode="messages")` trả về tuple `(chunk, metadata)` với `metadata["langgraph_node"]` đúng tên node, kể cả khi node gọi LLM bằng `.ainvoke` thường, không cần `.astream` tường minh).
- `thread_id` do `chat-ui` sinh và gửi kèm mọi request; là khoá checkpoint Mongo.
- Mỗi service tự build (`ingest-service`, `chat-service`, `chat-ui`) có `pyproject.toml`/Dockerfile riêng; dùng chung code (`core/config.py`, `core/logging.py`, domain entities/exceptions) bằng **copy nhân bản**, không dùng `uv` workspace.
- Thứ tự bắt buộc: Phase 1 (pipeline trong monolith) → Phase 2 (tách services/) → Phase 3 (Chainlit UI + dọn dẹp). Không gộp Phase 1 và Phase 2 trong cùng 1 task.
- Code hiện tại dùng docstring/log tiếng Việt, `dataclass` cho Command/UseCase, `dependency_injector` cho DI, layering Clean Architecture (`domain/application/infrastructure/ai/presentation`). Giữ nguyên các quy ước này.
- **Phát hiện trong lúc lập plan (chặn mọi việc phía sau):** `src/main.py` hiện **không khởi động được** — lỗi circular import giữa `di_container.py` ↔ `nodes.py` (đã tái hiện bằng `uv run python -c "from src.main import app"` → `ImportError: cannot import name 'KGContainer' from partially initialized module`). Task 1 phải sửa lỗi này trước khi làm bất kỳ việc gì khác.

---

## PHASE 1 — Chat pipeline mới (trong layout monolith hiện tại)

### Task 1: Sửa lỗi circular import + thiết lập hạ tầng test

Nguyên nhân: `di_container.py` import `LangGraphIngestionService` → import `graph.py` → import `nodes.py` → `nodes.py` lại `from ...di_container import KGContainer` để dùng làm default `Provide[...]` — nhưng lúc đó `di_container.py` chưa chạy tới dòng `class KGContainer`, nên import thất bại.

**Cách sửa (đã kiểm chứng chạy được):** bỏ hẳn `@inject`/`Provide[KGContainer...]` khỏi các node function. Node nhận dependency qua tham số hàm thường; `graph.py` bind dependency vào node bằng `functools.partial` tại thời điểm tạo agent; `LangGraphIngestionService` nhận dependency qua constructor (giống cách `IngestDocumentsUseCase`/`ChatGraphUseCase` đã nhận `ingestion_service`/`graph_qa_service` qua constructor — tức đổi sang **constructor injection** thống nhất, bỏ hẳn kiểu `@inject` decorator bên trong tầng `ai/agents`).

**Files:**
- Modify: `pyproject.toml`
- Modify: `src/features/knowledge_graph/ai/agents/langgraph/nodes.py`
- Modify: `src/features/knowledge_graph/ai/agents/langgraph/graph.py`
- Modify: `src/features/knowledge_graph/ai/providers/langgraph_ingestion_service.py`
- Modify: `src/features/knowledge_graph/presentation/di_container.py`
- Create: `tests/__init__.py`
- Create: `tests/test_app_boot.py`

**Interfaces:**
- Produces: `create_knowledge_graph_agent(loader: IDocumentLoader, extractor: GeminiGraphExtractor, repo: IGraphRepository) -> CompiledStateGraph` (Task 2+ và Phase 2 sẽ copy nguyên hàm này sang `services/ingest-service`).
- Produces: `LangGraphIngestionService.__init__(self, document_loader, graph_extractor, graph_repository)`.

- [ ] **Step 1: Thêm pytest vào dependency group dev**

Thêm vào cuối `pyproject.toml`:

```toml

[dependency-groups]
dev = [
    "pytest>=8.3.0",
    "pytest-asyncio>=0.24.0",
]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
```

Chạy: `uv sync --group dev`

- [ ] **Step 2: Viết test xác nhận app boot được (test sẽ FAIL trước khi sửa)**

```python
# tests/test_app_boot.py
def test_app_imports_without_circular_import_error():
    from src.main import app

    assert app is not None
    route_paths = {getattr(r, "path", None) for r in app.router.routes}
    assert "/api/kg/ingest" in route_paths
    assert "/api/kg/chat" in route_paths
```

- [ ] **Step 3: Chạy test, xác nhận FAIL**

Run: `uv run pytest tests/test_app_boot.py -v`
Expected: FAIL với `ImportError: cannot import name 'KGContainer' from partially initialized module ...`

- [ ] **Step 4: Sửa `nodes.py` — bỏ `@inject`/`Provide`, nhận dependency qua tham số**

```python
# src/features/knowledge_graph/ai/agents/langgraph/nodes.py
from typing import Dict, Any
from src.features.knowledge_graph.ai.agents.langgraph.state import GraphExtractionState
from src.features.knowledge_graph.domain.interfaces.document_loader import IDocumentLoader
from src.features.knowledge_graph.domain.interfaces.graph_repository import IGraphRepository
from src.features.knowledge_graph.ai.providers.llm_extractor import GeminiGraphExtractor
from src.features.knowledge_graph.domain.entities.graph_entity import KnowledgeGraphEntity
from src.core.logging import logger

async def load_and_split_node(state: GraphExtractionState, loader: IDocumentLoader) -> Dict[str, Any]:
    """Node 1: Đọc tất cả file Markdown từ source_path và cắt thành các DocumentChunk."""
    source_path = state["source_path"]
    logger.info(f"[LangGraph Node: load_and_split] Bắt đầu đọc dữ liệu từ: {source_path}")
    chunks = await loader.load_and_split(source_path)
    return {"chunks": chunks, "status": "chunked"}

async def extract_knowledge_node(state: GraphExtractionState, extractor: GeminiGraphExtractor) -> Dict[str, Any]:
    """Node 2: Lần lượt trích xuất đồ thị (Nodes/Edges) từ từng DocumentChunk bằng Gemini."""
    chunks = state.get("chunks", [])
    logger.info(f"[LangGraph Node: extract_knowledge] Bắt đầu trích xuất cho {len(chunks)} chunks...")

    all_nodes = []
    all_edges = []
    for i, chunk in enumerate(chunks):
        logger.info(f"[LangGraph] Processing chunk {i+1}/{len(chunks)}...")
        graph_entity = await extractor.extract(chunk.content)
        all_nodes.extend(graph_entity.nodes)
        all_edges.extend(graph_entity.edges)

    logger.info(f"[LangGraph Node: extract_knowledge] Hoàn tất trích xuất: {len(all_nodes)} nodes, {len(all_edges)} edges.")
    return {"extracted_nodes": all_nodes, "extracted_edges": all_edges, "status": "extracted"}

async def save_to_neo4j_node(state: GraphExtractionState, repo: IGraphRepository) -> Dict[str, Any]:
    """Node 3: Lưu toàn bộ Node và Edge đã trích xuất vào Neo4j Graph Database."""
    if getattr(repo, "graph", True) is None:
        logger.warning("[LangGraph Node: save_to_neo4j] Bỏ qua lưu Neo4j do chưa khởi động DB.")
        return {"status": "skipped_neo4j"}

    graph_entity = KnowledgeGraphEntity(
        nodes=state.get("extracted_nodes", []),
        edges=state.get("extracted_edges", [])
    )
    logger.info("[LangGraph Node: save_to_neo4j] Đang lưu đồ thị xuống Neo4j...")
    await repo.save_graph(graph_entity)
    logger.info("[LangGraph Node: save_to_neo4j] Lưu Neo4j thành công!")
    return {"status": "saved"}
```

- [ ] **Step 5: Sửa `graph.py` — bind dependency bằng `functools.partial`**

```python
# src/features/knowledge_graph/ai/agents/langgraph/graph.py
import functools
from langgraph.graph import StateGraph, START, END
from src.features.knowledge_graph.ai.agents.langgraph.state import GraphExtractionState
from src.features.knowledge_graph.ai.agents.langgraph.nodes import (
    load_and_split_node,
    extract_knowledge_node,
    save_to_neo4j_node
)

def create_knowledge_graph_agent(loader, extractor, repo):
    """Tạo và biên dịch (compile) LangGraph Workflow cho Knowledge Graph Extraction."""
    workflow = StateGraph(GraphExtractionState)

    workflow.add_node("load_and_split", functools.partial(load_and_split_node, loader=loader))
    workflow.add_node("extract_knowledge", functools.partial(extract_knowledge_node, extractor=extractor))
    workflow.add_node("save_to_neo4j", functools.partial(save_to_neo4j_node, repo=repo))

    workflow.add_edge(START, "load_and_split")
    workflow.add_edge("load_and_split", "extract_knowledge")
    workflow.add_edge("extract_knowledge", "save_to_neo4j")
    workflow.add_edge("save_to_neo4j", END)

    return workflow.compile()
```

- [ ] **Step 6: Sửa `LangGraphIngestionService` — nhận dependency qua constructor**

```python
# src/features/knowledge_graph/ai/providers/langgraph_ingestion_service.py
from src.features.knowledge_graph.ai.agents.langgraph.graph import create_knowledge_graph_agent
from src.features.knowledge_graph.domain.interfaces.document_loader import IDocumentLoader
from src.features.knowledge_graph.domain.interfaces.graph_repository import IGraphRepository
from src.features.knowledge_graph.domain.interfaces.ingestion_service import IIngestionService
from src.features.knowledge_graph.domain.exceptions import DocumentIngestionError
from src.features.knowledge_graph.ai.providers.llm_extractor import GeminiGraphExtractor
from src.core.logging import logger


class LangGraphIngestionService(IIngestionService):
    """Langgraph adapter cho Ingestion Service."""

    def __init__(
        self,
        document_loader: IDocumentLoader,
        graph_extractor: GeminiGraphExtractor,
        graph_repository: IGraphRepository,
    ) -> None:
        self.agent = create_knowledge_graph_agent(document_loader, graph_extractor, graph_repository)

    async def process_document(self, source_path: str) -> dict:
        """Thực hiện luồng trích xuất bằng agent langgraph."""
        try:
            initial_state = {
                "source_path": source_path,
                "chunks": [],
                "extracted_nodes": [],
                "extracted_edges": [],
                "status": "started"
            }
            final_state = await self.agent.ainvoke(initial_state)
            return {
                "source_path": source_path,
                "nodes_count": len(final_state.get("extracted_nodes", [])),
                "edges_count": len(final_state.get("extracted_edges", [])),
                "status": final_state.get("status", "completed")
            }
        except Exception as e:
            logger.error(f"[LangGraphIngestionService] Lỗi khi xử lý tài liệu: {e}")
            raise DocumentIngestionError(str(e)) from e
```

- [ ] **Step 7: Sửa `di_container.py` — wire constructor injection cho `ingestion_service`**

Trong `KGContainer`, thay:
```python
    ingestion_service = providers.Singleton(LangGraphIngestionService)
```
bằng:
```python
    ingestion_service = providers.Singleton(
        LangGraphIngestionService,
        document_loader=document_loader,
        graph_extractor=graph_extractor,
        graph_repository=graph_repository,
    )
```

- [ ] **Step 8: Chạy lại test, xác nhận PASS**

Run: `uv run pytest tests/test_app_boot.py -v`
Expected: PASS

- [ ] **Step 9: Commit**

```bash
git add pyproject.toml src/features/knowledge_graph/ai/agents/langgraph/nodes.py \
  src/features/knowledge_graph/ai/agents/langgraph/graph.py \
  src/features/knowledge_graph/ai/providers/langgraph_ingestion_service.py \
  src/features/knowledge_graph/presentation/di_container.py \
  tests/__init__.py tests/test_app_boot.py uv.lock
git commit -m "fix: resolve circular import blocking app boot, add pytest infra"
```

---

### Task 2: Thêm MongoDB vào hạ tầng + cấu hình

**Files:**
- Modify: `pyproject.toml`
- Modify: `docker-compose.yml`
- Modify: `src/core/config.py`
- Create: `tests/core/__init__.py`
- Create: `tests/core/test_config.py`

**Interfaces:**
- Produces: `settings.MONGODB_URI: str` (dùng bởi Task 8, `LangGraphChatService`).

- [ ] **Step 1: Viết test cho `MONGODB_URI` mặc định**

```python
# tests/core/test_config.py
from src.core.config import AppSettings

def test_default_mongodb_uri():
    settings = AppSettings(_env_file=None)
    assert settings.MONGODB_URI == "mongodb://localhost:27017"
```

- [ ] **Step 2: Chạy test, xác nhận FAIL**

Run: `uv run pytest tests/core/test_config.py -v`
Expected: FAIL với `AttributeError` hoặc lỗi field không tồn tại.

- [ ] **Step 3: Thêm field vào `AppSettings`**

```python
# src/core/config.py — thêm sau NEO4J_PASSWORD
    MONGODB_URI: str = "mongodb://localhost:27017"
```

- [ ] **Step 4: Chạy lại test, xác nhận PASS**

Run: `uv run pytest tests/core/test_config.py -v`
Expected: PASS

- [ ] **Step 5: Gỡ `motor` khỏi dependencies, thêm `langgraph-checkpoint-mongodb`**

Trong `pyproject.toml`, xoá dòng `"motor>=3.7.1",`, thêm `"langgraph-checkpoint-mongodb>=0.4.0",`.

Run: `uv sync`

- [ ] **Step 6: Thêm service `mongodb` vào `docker-compose.yml`**

```yaml
  mongodb:
    image: mongo:7
    ports:
      - "27017:27017"
    volumes:
      - mongo_data:/data/db
```

Thêm `mongo_data:` vào mục `volumes:` ở cuối file.

- [ ] **Step 7: Khởi động và xác nhận Mongo chạy được**

Run: `docker compose up -d mongodb && docker compose ps mongodb`
Expected: container `knowledge_graph_builder-mongodb-1` ở trạng thái `Up`.

- [ ] **Step 8: Commit**

```bash
git add pyproject.toml docker-compose.yml src/core/config.py tests/core/__init__.py tests/core/test_config.py uv.lock
git commit -m "feat: add MongoDB service and MONGODB_URI setting for chat memory"
```

---

### Task 3: `ChatGraphState` + node `condense_question`

**Files:**
- Create: `src/features/knowledge_graph/ai/agents/langgraph/chat_state.py`
- Create: `src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py`
- Create: `tests/features/__init__.py`, `tests/features/knowledge_graph/__init__.py`, `tests/features/knowledge_graph/ai/__init__.py`, `tests/features/knowledge_graph/ai/agents/__init__.py`, `tests/features/knowledge_graph/ai/agents/langgraph/__init__.py`
- Create: `tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py`

**Interfaces:**
- Produces: `ChatGraphState` (TypedDict, keys: `messages`, `standalone_question`, `cypher_query`, `query_result`) — dùng bởi mọi node và `chat_graph.py` (Task 6).
- Produces: `condense_question_node(state: ChatGraphState, llm: BaseChatModel) -> Dict[str, Any]` trả về `{"standalone_question": str}`.

- [ ] **Step 1: Viết test cho `condense_question_node` (2 case: có lịch sử / không có lịch sử)**

```python
# tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py
from langchain_core.messages import HumanMessage, AIMessage, AIMessageChunk
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from src.features.knowledge_graph.ai.agents.langgraph.chat_nodes import condense_question_node


async def test_condense_question_skips_llm_when_no_history():
    state = {"messages": [HumanMessage(content="Kubeflow là gì?")]}
    result = await condense_question_node(state, llm=None)
    assert result == {"standalone_question": "Kubeflow là gì?"}


async def test_condense_question_rewrites_followup_with_history():
    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content="Kubeflow chạy trên nền tảng nào?"),
    ]))
    state = {
        "messages": [
            HumanMessage(content="Kubeflow là gì?"),
            AIMessage(content="Kubeflow là 1 nền tảng MLOps trên Kubernetes."),
            HumanMessage(content="còn cái đó thì sao?"),
        ]
    }
    result = await condense_question_node(state, llm=llm)
    assert result == {"standalone_question": "Kubeflow chạy trên nền tảng nào?"}
```

- [ ] **Step 2: Tạo các `__init__.py` rỗng cần thiết và chạy test, xác nhận FAIL**

```bash
mkdir -p tests/features/knowledge_graph/ai/agents/langgraph
touch tests/features/__init__.py tests/features/knowledge_graph/__init__.py \
  tests/features/knowledge_graph/ai/__init__.py tests/features/knowledge_graph/ai/agents/__init__.py \
  tests/features/knowledge_graph/ai/agents/langgraph/__init__.py
```

Run: `uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py -v`
Expected: FAIL với `ModuleNotFoundError: No module named '...chat_nodes'`

- [ ] **Step 3: Tạo `chat_state.py`**

```python
# src/features/knowledge_graph/ai/agents/langgraph/chat_state.py
from typing import Annotated, Any, Dict, List
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages


class ChatGraphState(TypedDict):
    """Trạng thái (State) cho luồng hỏi-đáp Text-to-Cypher đa lượt trong LangGraph."""
    messages: Annotated[list, add_messages]
    standalone_question: str
    cypher_query: str
    query_result: List[Dict[str, Any]]
```

- [ ] **Step 4: Tạo `chat_nodes.py` với `condense_question_node`**

```python
# src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py
from typing import Any, Dict
from langchain_core.language_models import BaseChatModel
from langchain_core.prompts import ChatPromptTemplate
from src.core.logging import logger

CONDENSE_SYSTEM_PROMPT = (
    "Bạn viết lại câu hỏi hiện tại của người dùng thành một câu hỏi độc lập, đầy đủ ngữ cảnh, "
    "không phụ thuộc vào lịch sử hội thoại phía trên. Nếu câu hỏi hiện tại đã rõ ràng và không "
    "cần ngữ cảnh, trả về nguyên văn câu hỏi đó. Chỉ trả về câu hỏi, không giải thích thêm."
)


async def condense_question_node(state: Dict[str, Any], llm: BaseChatModel) -> Dict[str, Any]:
    """Node 1: Viết lại câu hỏi hiện tại thành câu hỏi độc lập dựa trên lịch sử hội thoại."""
    messages = state["messages"]
    current_question = messages[-1].content

    if len(messages) <= 1:
        return {"standalone_question": current_question}

    history_text = "\n".join(f"{m.type}: {m.content}" for m in messages[:-1])
    prompt = ChatPromptTemplate.from_messages([
        ("system", CONDENSE_SYSTEM_PROMPT),
        ("human", "Lịch sử hội thoại:\n{history}\n\nCâu hỏi hiện tại: {question}"),
    ])
    chain = prompt | llm
    result = await chain.ainvoke({"history": history_text, "question": current_question})
    logger.info(f"[condense_question] '{current_question}' -> '{result.content}'")
    return {"standalone_question": result.content}
```

- [ ] **Step 5: Chạy lại test, xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py -v`
Expected: PASS (2 test)

- [ ] **Step 6: Commit**

```bash
git add src/features/knowledge_graph/ai/agents/langgraph/chat_state.py \
  src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py \
  tests/features/__init__.py tests/features/knowledge_graph/__init__.py \
  tests/features/knowledge_graph/ai/__init__.py tests/features/knowledge_graph/ai/agents/__init__.py \
  tests/features/knowledge_graph/ai/agents/langgraph/__init__.py \
  tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py
git commit -m "feat: add ChatGraphState and condense_question node"
```

---

### Task 4: Node `generate_cypher`

**Files:**
- Modify: `src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py`
- Modify: `tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py`

**Interfaces:**
- Consumes: `ChatGraphState["standalone_question"]` (từ Task 3).
- Produces: `generate_cypher_node(state, llm, graph) -> Dict[str, Any]` trả về `{"cypher_query": str}`; helper `_extract_cypher(raw: str) -> str`.

- [ ] **Step 1: Viết test cho `_extract_cypher` và `generate_cypher_node`**

```python
# thêm vào tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py
from src.features.knowledge_graph.ai.agents.langgraph.chat_nodes import (
    condense_question_node, generate_cypher_node, _extract_cypher,
)


def test_extract_cypher_strips_markdown_fence():
    raw = "```cypher\nMATCH (n) RETURN n\n```"
    assert _extract_cypher(raw) == "MATCH (n) RETURN n"


def test_extract_cypher_passthrough_when_no_fence():
    assert _extract_cypher("MATCH (n) RETURN n") == "MATCH (n) RETURN n"


class FakeQaGraph:
    schema = "(:Technology)-[:BUILT_ON]->(:Technology)"
    refresh_called = False

    def refresh_schema(self):
        self.refresh_called = True


async def test_generate_cypher_node_uses_schema_and_standalone_question():
    llm = GenericFakeChatModel(messages=iter([AIMessageChunk(content="```cypher\nMATCH (n) RETURN n\n```")]))
    graph = FakeQaGraph()
    state = {"standalone_question": "Kubeflow chạy trên nền tảng nào?"}
    result = await generate_cypher_node(state, llm=llm, graph=graph)
    assert result == {"cypher_query": "MATCH (n) RETURN n"}
    assert graph.refresh_called is True
```

- [ ] **Step 2: Chạy test, xác nhận FAIL**

Run: `uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py -v`
Expected: FAIL với `ImportError: cannot import name 'generate_cypher_node'`

- [ ] **Step 3: Thêm `generate_cypher_node` vào `chat_nodes.py`**

```python
# thêm vào src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py
import re
from langchain_neo4j import Neo4jGraph

CYPHER_SYSTEM_PROMPT = (
    "Bạn là chuyên gia Cypher cho Neo4j. Dựa vào schema đồ thị dưới đây, hãy viết MỘT câu lệnh "
    "Cypher CHỈ ĐỌC (không dùng CREATE, MERGE, DELETE, SET, REMOVE, DROP) để trả lời câu hỏi. "
    "Chỉ trả về câu lệnh Cypher, không giải thích thêm, không bọc trong markdown nếu không cần thiết.\n\n"
    "Schema:\n{schema}"
)


def _extract_cypher(raw: str) -> str:
    match = re.search(r"```(?:cypher)?\s*(.*?)```", raw, re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else raw.strip()


async def generate_cypher_node(state: Dict[str, Any], llm: BaseChatModel, graph: Neo4jGraph) -> Dict[str, Any]:
    """Node 2: Sinh câu lệnh Cypher từ câu hỏi độc lập, dựa trên schema đồ thị hiện tại."""
    graph.refresh_schema()
    prompt = ChatPromptTemplate.from_messages([
        ("system", CYPHER_SYSTEM_PROMPT),
        ("human", "{question}"),
    ])
    chain = prompt | llm
    result = await chain.ainvoke({"schema": graph.schema, "question": state["standalone_question"]})
    cypher = _extract_cypher(result.content)
    logger.info(f"[generate_cypher] {cypher}")
    return {"cypher_query": cypher}
```

- [ ] **Step 4: Chạy lại test, xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py -v`
Expected: PASS (5 test)

- [ ] **Step 5: Commit**

```bash
git add src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py \
  tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py
git commit -m "feat: add generate_cypher node with schema injection"
```

---

### Task 5: `IReadOnlyGraphQuery` + `Neo4jReadOnlyQueryService` + node `execute_cypher`

**Files:**
- Create: `src/features/knowledge_graph/domain/interfaces/read_only_graph_query.py`
- Create: `src/features/knowledge_graph/infrastructure/repositories/neo4j_read_only_query_service.py`
- Modify: `src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py`
- Create: `tests/features/knowledge_graph/infrastructure/__init__.py`, `tests/features/knowledge_graph/infrastructure/repositories/__init__.py`
- Create: `tests/features/knowledge_graph/infrastructure/repositories/test_neo4j_read_only_query_service.py`
- Modify: `tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py`

**Interfaces:**
- Produces: `IReadOnlyGraphQuery.run_read_query(query, parameters=None) -> List[dict]`.
- Produces: `Neo4jReadOnlyQueryService` (implementation, dùng bởi Task 8 DI container và Phase 2 chat-service).
- Produces: `execute_cypher_node(state, read_only_service) -> Dict[str, Any]` trả về `{"query_result": List[dict]}`; raises `GraphQueryError` nếu Cypher chứa từ khoá ghi.

- [ ] **Step 1: Viết test integration cho `Neo4jReadOnlyQueryService` (yêu cầu `docker compose up -d neo4j` đang chạy)**

```python
# tests/features/knowledge_graph/infrastructure/repositories/test_neo4j_read_only_query_service.py
import pytest
from src.features.knowledge_graph.infrastructure.repositories.neo4j_read_only_query_service import (
    Neo4jReadOnlyQueryService,
)
from src.features.knowledge_graph.domain.exceptions import GraphQueryError

# Test này cần Neo4j đang chạy tại settings.NEO4J_URI (docker compose up -d neo4j).

async def test_read_query_succeeds():
    service = Neo4jReadOnlyQueryService()
    try:
        result = await service.run_read_query("RETURN 1 AS value")
        assert result == [{"value": 1}]
    finally:
        await service.close()


async def test_write_query_is_rejected_by_neo4j_server():
    service = Neo4jReadOnlyQueryService()
    try:
        with pytest.raises(GraphQueryError):
            await service.run_read_query("CREATE (n:PlanVerificationNode) RETURN n")
    finally:
        await service.close()
```

- [ ] **Step 2: Tạo `__init__.py` cần thiết, chạy test, xác nhận FAIL**

```bash
mkdir -p tests/features/knowledge_graph/infrastructure/repositories
touch tests/features/knowledge_graph/infrastructure/__init__.py \
  tests/features/knowledge_graph/infrastructure/repositories/__init__.py
```

Run: `docker compose up -d neo4j && uv run pytest tests/features/knowledge_graph/infrastructure/repositories/ -v`
Expected: FAIL với `ModuleNotFoundError`

- [ ] **Step 3: Tạo interface `IReadOnlyGraphQuery`**

```python
# src/features/knowledge_graph/domain/interfaces/read_only_graph_query.py
import abc
from typing import Any, Dict, List, Optional


class IReadOnlyGraphQuery(abc.ABC):
    """Interface cho truy vấn Cypher chỉ-đọc trên Knowledge Graph (dùng bởi chat pipeline)."""

    @abc.abstractmethod
    async def run_read_query(self, query: str, parameters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Thực thi câu Cypher trong read transaction. Raises GraphQueryError nếu là câu lệnh ghi."""
        ...
```

- [ ] **Step 4: Tạo `Neo4jReadOnlyQueryService`**

```python
# src/features/knowledge_graph/infrastructure/repositories/neo4j_read_only_query_service.py
from typing import Any, Dict, List, Optional
from neo4j import AsyncGraphDatabase, RoutingControl
from neo4j.exceptions import ClientError
from src.core.config import settings
from src.core.logging import logger
from src.features.knowledge_graph.domain.interfaces.read_only_graph_query import IReadOnlyGraphQuery
from src.features.knowledge_graph.domain.exceptions import GraphQueryError


class Neo4jReadOnlyQueryService(IReadOnlyGraphQuery):
    """Thực thi Cypher chỉ-đọc bằng driver Neo4j gốc (RoutingControl.READ).

    Neo4j 5.20 Community Edition không có RBAC/tài khoản riêng, nên việc chặn ghi
    dựa vào access mode của transaction — Neo4j server tự từ chối câu lệnh ghi khi
    chạy trong read transaction (Neo.ClientError.Statement.AccessMode), bất kể edition.
    """

    def __init__(self) -> None:
        self._driver = AsyncGraphDatabase.driver(
            settings.NEO4J_URI,
            auth=(settings.NEO4J_USERNAME, settings.NEO4J_PASSWORD),
        )

    async def run_read_query(self, query: str, parameters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        try:
            records, _, _ = await self._driver.execute_query(
                query, parameters_=parameters or {}, routing_=RoutingControl.READ
            )
            return [r.data() for r in records]
        except ClientError as e:
            logger.error(f"[Neo4jReadOnlyQueryService] Neo4j từ chối câu lệnh: {e}")
            raise GraphQueryError(f"Neo4j từ chối câu lệnh: {e}") from e

    async def close(self) -> None:
        await self._driver.close()
```

- [ ] **Step 5: Chạy lại test integration, xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/infrastructure/repositories/ -v`
Expected: PASS (2 test)

- [ ] **Step 6: Viết test cho `execute_cypher_node` (unit, không cần Neo4j thật)**

```python
# thêm vào tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py
import pytest
from src.features.knowledge_graph.ai.agents.langgraph.chat_nodes import execute_cypher_node
from src.features.knowledge_graph.domain.exceptions import GraphQueryError


class FakeReadOnlyService:
    def __init__(self, rows):
        self.rows = rows
        self.received_queries = []

    async def run_read_query(self, query, parameters=None):
        self.received_queries.append(query)
        return self.rows


async def test_execute_cypher_node_passes_through_read_query():
    service = FakeReadOnlyService(rows=[{"n": "Kubeflow"}])
    state = {"cypher_query": "MATCH (n) RETURN n"}
    result = await execute_cypher_node(state, read_only_service=service)
    assert result == {"query_result": [{"n": "Kubeflow"}]}
    assert service.received_queries == ["MATCH (n) RETURN n"]


@pytest.mark.parametrize("keyword", ["CREATE", "MERGE", "DELETE", "SET", "REMOVE", "DROP"])
async def test_execute_cypher_node_blocks_write_keywords_before_calling_service(keyword):
    service = FakeReadOnlyService(rows=[])
    state = {"cypher_query": f"{keyword} (n:Test) RETURN n"}
    with pytest.raises(GraphQueryError):
        await execute_cypher_node(state, read_only_service=service)
    assert service.received_queries == []
```

- [ ] **Step 7: Chạy test, xác nhận FAIL**

Run: `uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py -v`
Expected: FAIL với `ImportError: cannot import name 'execute_cypher_node'`

- [ ] **Step 8: Thêm `execute_cypher_node` vào `chat_nodes.py`**

```python
# thêm vào src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py
from src.features.knowledge_graph.domain.interfaces.read_only_graph_query import IReadOnlyGraphQuery
from src.features.knowledge_graph.domain.exceptions import GraphQueryError

FORBIDDEN_KEYWORDS = ("CREATE", "MERGE", "DELETE", "SET", "REMOVE", "DROP")


def _assert_read_only(cypher: str) -> None:
    upper = cypher.upper()
    for kw in FORBIDDEN_KEYWORDS:
        if re.search(rf"\b{kw}\b", upper):
            raise GraphQueryError(f"Câu Cypher chứa từ khoá ghi bị cấm: {kw}")


async def execute_cypher_node(state: Dict[str, Any], read_only_service: IReadOnlyGraphQuery) -> Dict[str, Any]:
    """Node 3: Thực thi Cypher chỉ-đọc, chặn từ khoá ghi trước khi gọi DB."""
    cypher = state["cypher_query"]
    _assert_read_only(cypher)
    result = await read_only_service.run_read_query(cypher)
    return {"query_result": result}
```

- [ ] **Step 9: Chạy lại toàn bộ test của file, xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py -v`
Expected: PASS (12 test)

- [ ] **Step 10: Commit**

```bash
git add src/features/knowledge_graph/domain/interfaces/read_only_graph_query.py \
  src/features/knowledge_graph/infrastructure/repositories/neo4j_read_only_query_service.py \
  src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py \
  tests/features/knowledge_graph/infrastructure/__init__.py \
  tests/features/knowledge_graph/infrastructure/repositories/__init__.py \
  tests/features/knowledge_graph/infrastructure/repositories/test_neo4j_read_only_query_service.py \
  tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py
git commit -m "feat: add read-only Cypher execution guarded by keyword blocklist + Neo4j read transaction"
```

---

### Task 6: Node `synthesize_answer` + wiring `chat_graph.py`

**Files:**
- Modify: `src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py`
- Create: `src/features/knowledge_graph/ai/agents/langgraph/chat_graph.py`
- Create: `tests/features/knowledge_graph/ai/agents/langgraph/test_chat_graph.py`

**Interfaces:**
- Produces: `synthesize_answer_node(state, llm) -> Dict[str, Any]` trả về `{"messages": [AIMessage(...)]}`.
- Produces: `create_chat_graph_agent(llm, qa_graph, read_only_service, checkpointer=None) -> CompiledStateGraph` — dùng bởi Task 8 (`LangGraphChatService`) và Phase 2 (`chat-service`).

- [ ] **Step 1: Viết test cho `synthesize_answer_node`**

```python
# thêm vào tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py
from src.features.knowledge_graph.ai.agents.langgraph.chat_nodes import synthesize_answer_node
from langchain_core.messages import AIMessage


async def test_synthesize_answer_node_returns_ai_message():
    llm = GenericFakeChatModel(messages=iter([AIMessageChunk(content="Kubeflow chạy trên Kubernetes.")]))
    state = {"standalone_question": "Kubeflow chạy trên gì?", "query_result": [{"platform": "Kubernetes"}]}
    result = await synthesize_answer_node(state, llm=llm)
    assert len(result["messages"]) == 1
    assert isinstance(result["messages"][0], AIMessage)
    assert result["messages"][0].content == "Kubeflow chạy trên Kubernetes."
```

- [ ] **Step 2: Chạy test, xác nhận FAIL**

Run: `uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py::test_synthesize_answer_node_returns_ai_message -v`
Expected: FAIL với `ImportError`

- [ ] **Step 3: Thêm `synthesize_answer_node`**

```python
# thêm vào src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py
import json
from langchain_core.messages import AIMessage

SYNTHESIZE_SYSTEM_PROMPT = (
    "Bạn trả lời câu hỏi của người dùng bằng tiếng Việt, dựa trên kết quả truy vấn Cypher dưới đây. "
    "Nếu kết quả rỗng, trả lời rằng không tìm thấy thông tin phù hợp trong Knowledge Graph."
)


async def synthesize_answer_node(state: Dict[str, Any], llm: BaseChatModel) -> Dict[str, Any]:
    """Node 4: Tổng hợp câu trả lời tự nhiên từ kết quả Cypher. Node DUY NHẤT được stream ra client."""
    prompt = ChatPromptTemplate.from_messages([
        ("system", SYNTHESIZE_SYSTEM_PROMPT),
        ("human", "Câu hỏi: {question}\n\nKết quả truy vấn (JSON): {result}"),
    ])
    chain = prompt | llm
    response = await chain.ainvoke({
        "question": state["standalone_question"],
        "result": json.dumps(state["query_result"], ensure_ascii=False),
    })
    return {"messages": [AIMessage(content=response.content)]}
```

- [ ] **Step 4: Chạy lại test, xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py -v`
Expected: PASS (13 test)

- [ ] **Step 5: Viết test end-to-end cho `chat_graph.py` — xác nhận CHỈ node `synthesize_answer` được stream**

```python
# tests/features/knowledge_graph/ai/agents/langgraph/test_chat_graph.py
from langchain_core.messages import HumanMessage, AIMessageChunk
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from src.features.knowledge_graph.ai.agents.langgraph.chat_graph import create_chat_graph_agent


class FakeReadOnlyService:
    def __init__(self, rows):
        self.rows = rows
        self.received_queries = []

    async def run_read_query(self, query, parameters=None):
        self.received_queries.append(query)
        return self.rows


class FakeQaGraph:
    schema = "(:Technology)-[:BUILT_ON]->(:Technology)"

    def refresh_schema(self):
        pass


async def test_chat_graph_streams_only_synthesize_answer_tokens():
    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content="MATCH (n) RETURN n"),          # generate_cypher
        AIMessageChunk(content="Kubeflow chạy trên Kubernetes."),  # synthesize_answer
    ]))
    read_only_service = FakeReadOnlyService(rows=[{"n": "Kubeflow"}])
    agent = create_chat_graph_agent(llm=llm, qa_graph=FakeQaGraph(), read_only_service=read_only_service)

    node_tokens = {}
    async for chunk, meta in agent.astream(
        {"messages": [HumanMessage(content="Kubeflow chạy trên gì?")]},
        {"configurable": {"thread_id": "test-thread-1"}},
        stream_mode="messages",
    ):
        if chunk.content:
            node_tokens.setdefault(meta.get("langgraph_node"), []).append(chunk.content)

    assert set(node_tokens.keys()) == {"synthesize_answer"}
    assert "".join(node_tokens["synthesize_answer"]) == "Kubeflow chạy trên Kubernetes."
    assert read_only_service.received_queries == ["MATCH (n) RETURN n"]


async def test_chat_graph_persists_memory_across_turns_with_checkpointer():
    from langgraph.checkpoint.memory import MemorySaver

    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content="MATCH (n) RETURN n"),
        AIMessageChunk(content="Kubeflow chạy trên Kubernetes."),
        AIMessageChunk(content="Kubeflow chạy trên nền tảng nào?"),  # condense_question ở lượt 2
        AIMessageChunk(content="MATCH (n) RETURN n"),
        AIMessageChunk(content="Đã trả lời ở trên rồi: Kubernetes."),
    ]))
    read_only_service = FakeReadOnlyService(rows=[{"n": "Kubeflow"}])
    checkpointer = MemorySaver()
    agent = create_chat_graph_agent(
        llm=llm, qa_graph=FakeQaGraph(), read_only_service=read_only_service, checkpointer=checkpointer
    )
    config = {"configurable": {"thread_id": "test-thread-2"}}

    await agent.ainvoke({"messages": [HumanMessage(content="Kubeflow chạy trên gì?")]}, config)
    await agent.ainvoke({"messages": [HumanMessage(content="còn cái đó thì sao?")]}, config)

    state = await agent.aget_state(config)
    assert len(state.values["messages"]) == 4  # 2 human + 2 ai
```

- [ ] **Step 6: Chạy test, xác nhận FAIL (chưa có `chat_graph.py`)**

Run: `uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/test_chat_graph.py -v`
Expected: FAIL với `ModuleNotFoundError`

- [ ] **Step 7: Tạo `chat_graph.py`**

```python
# src/features/knowledge_graph/ai/agents/langgraph/chat_graph.py
import functools
from langgraph.graph import StateGraph, START, END
from langchain_core.language_models import BaseChatModel
from langchain_neo4j import Neo4jGraph
from src.features.knowledge_graph.ai.agents.langgraph.chat_state import ChatGraphState
from src.features.knowledge_graph.ai.agents.langgraph.chat_nodes import (
    condense_question_node,
    generate_cypher_node,
    execute_cypher_node,
    synthesize_answer_node,
)
from src.features.knowledge_graph.domain.interfaces.read_only_graph_query import IReadOnlyGraphQuery


def create_chat_graph_agent(
    llm: BaseChatModel,
    qa_graph: Neo4jGraph,
    read_only_service: IReadOnlyGraphQuery,
    checkpointer=None,
):
    """Tạo và biên dịch LangGraph Workflow cho luồng hỏi-đáp Text-to-Cypher đa lượt."""
    workflow = StateGraph(ChatGraphState)

    workflow.add_node("condense_question", functools.partial(condense_question_node, llm=llm))
    workflow.add_node("generate_cypher", functools.partial(generate_cypher_node, llm=llm, graph=qa_graph))
    workflow.add_node("execute_cypher", functools.partial(execute_cypher_node, read_only_service=read_only_service))
    workflow.add_node("synthesize_answer", functools.partial(synthesize_answer_node, llm=llm))

    workflow.add_edge(START, "condense_question")
    workflow.add_edge("condense_question", "generate_cypher")
    workflow.add_edge("generate_cypher", "execute_cypher")
    workflow.add_edge("execute_cypher", "synthesize_answer")
    workflow.add_edge("synthesize_answer", END)

    return workflow.compile(checkpointer=checkpointer)
```

- [ ] **Step 8: Chạy lại test, xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/test_chat_graph.py -v`
Expected: PASS (2 test)

- [ ] **Step 9: Commit**

```bash
git add src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py \
  src/features/knowledge_graph/ai/agents/langgraph/chat_graph.py \
  tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py \
  tests/features/knowledge_graph/ai/agents/langgraph/test_chat_graph.py
git commit -m "feat: add synthesize_answer node and wire full chat LangGraph pipeline"
```

---

### Task 7: `IGraphQAService` mới (streaming + history) + `LangGraphChatService`

**Files:**
- Modify: `src/features/knowledge_graph/domain/interfaces/graph_qa_service.py`
- Create: `src/features/knowledge_graph/ai/providers/langgraph_chat_service.py`
- Delete: `src/features/knowledge_graph/ai/providers/langchain_graph_qa_service.py`
- Create: `tests/features/knowledge_graph/ai/providers/__init__.py`
- Create: `tests/features/knowledge_graph/ai/providers/test_langgraph_chat_service.py`

**Interfaces:**
- Consumes: `create_chat_graph_agent` (Task 6).
- Produces: `LangGraphChatService.stream_answer(thread_id, question) -> AsyncIterator[Dict]` (yields `{"type": "token"|"citation"|"done"|"error", ...}`); `LangGraphChatService.get_history(thread_id) -> List[Dict]`.

- [ ] **Step 1: Viết test integration (yêu cầu `docker compose up -d neo4j mongodb`)**

```python
# tests/features/knowledge_graph/ai/providers/test_langgraph_chat_service.py
from langchain_core.messages import AIMessageChunk
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from src.features.knowledge_graph.ai.providers.langgraph_chat_service import LangGraphChatService
from src.features.knowledge_graph.infrastructure.repositories.neo4j_read_only_query_service import (
    Neo4jReadOnlyQueryService,
)
from langchain_neo4j import Neo4jGraph
from src.core.config import settings
import uuid


async def test_stream_answer_yields_token_citation_done_and_persists_history():
    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content="RETURN 1 AS value"),
        AIMessageChunk(content="Đây là câu trả lời test."),
    ]))
    qa_graph = Neo4jGraph(url=settings.NEO4J_URI, username=settings.NEO4J_USERNAME, password=settings.NEO4J_PASSWORD)
    read_only_service = Neo4jReadOnlyQueryService()
    service = LangGraphChatService(llm=llm, qa_graph=qa_graph, read_only_service=read_only_service)
    thread_id = f"test-{uuid.uuid4()}"

    events = [event async for event in service.stream_answer(thread_id, "test question")]

    types = [e["type"] for e in events]
    assert types == ["token"] * (len(types) - 2) + ["citation", "done"]
    assert "".join(e["content"] for e in events if e["type"] == "token") == "Đây là câu trả lời test."

    history = await service.get_history(thread_id)
    assert [h["role"] for h in history] == ["human", "ai"]
    assert history[1]["content"] == "Đây là câu trả lời test."

    await read_only_service.close()
```

- [ ] **Step 2: Tạo `__init__.py`, chạy test, xác nhận FAIL**

```bash
touch tests/features/knowledge_graph/ai/providers/__init__.py
```

Run: `docker compose up -d neo4j mongodb && uv run pytest tests/features/knowledge_graph/ai/providers/test_langgraph_chat_service.py -v`
Expected: FAIL với `ModuleNotFoundError`

- [ ] **Step 3: Cập nhật interface `IGraphQAService`**

```python
# src/features/knowledge_graph/domain/interfaces/graph_qa_service.py
"""Interface chuẩn cho dịch vụ hỏi đáp đồ thị (Graph QA Service)."""
import abc
from typing import Any, AsyncIterator, Dict, List


class IGraphQAService(abc.ABC):
    """Quy định chuẩn giao tiếp với dịch vụ QA streaming, có nhớ hội thoại trên Knowledge Graph."""

    @abc.abstractmethod
    def stream_answer(self, thread_id: str, question: str) -> AsyncIterator[Dict[str, Any]]:
        """Trả lời câu hỏi dạng streaming. Mỗi event có "type": "token" | "citation" | "done" | "error"."""
        ...

    @abc.abstractmethod
    async def get_history(self, thread_id: str) -> List[Dict[str, Any]]:
        """Lấy lại toàn bộ lịch sử hội thoại đã lưu theo thread_id."""
        ...
```

- [ ] **Step 4: Xoá `langchain_graph_qa_service.py`, tạo `langgraph_chat_service.py`**

```bash
rm src/features/knowledge_graph/ai/providers/langchain_graph_qa_service.py
```

```python
# src/features/knowledge_graph/ai/providers/langgraph_chat_service.py
from typing import Any, AsyncIterator, Dict, List
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_neo4j import Neo4jGraph
from langgraph.checkpoint.mongodb.aio import AsyncMongoDBSaver
from src.core.config import settings
from src.core.logging import logger
from src.features.knowledge_graph.ai.agents.langgraph.chat_graph import create_chat_graph_agent
from src.features.knowledge_graph.domain.interfaces.graph_qa_service import IGraphQAService
from src.features.knowledge_graph.domain.interfaces.read_only_graph_query import IReadOnlyGraphQuery
from src.features.knowledge_graph.domain.exceptions import GraphQueryError


class LangGraphChatService(IGraphQAService):
    """Chat QA service dùng LangGraph state machine + checkpoint Mongo cho bộ nhớ hội thoại."""

    def __init__(self, llm: BaseChatModel, qa_graph: Neo4jGraph, read_only_service: IReadOnlyGraphQuery) -> None:
        self._llm = llm
        self._qa_graph = qa_graph
        self._read_only_service = read_only_service
        self._checkpointer_cm = AsyncMongoDBSaver.from_conn_string(settings.MONGODB_URI)
        self._checkpointer = None
        self._agent = None

    async def _ensure_agent(self):
        # Mở checkpointer Mongo một lần, sống theo vòng đời của process (không __aexit__ tường minh
        # — chấp nhận được vì service này là singleton sống suốt vòng đời app, giống connection pool).
        if self._agent is None:
            self._checkpointer = await self._checkpointer_cm.__aenter__()
            self._agent = create_chat_graph_agent(
                llm=self._llm,
                qa_graph=self._qa_graph,
                read_only_service=self._read_only_service,
                checkpointer=self._checkpointer,
            )
        return self._agent

    async def stream_answer(self, thread_id: str, question: str) -> AsyncIterator[Dict[str, Any]]:
        agent = await self._ensure_agent()
        config = {"configurable": {"thread_id": thread_id}}
        try:
            async for chunk, meta in agent.astream(
                {"messages": [HumanMessage(content=question)]},
                config,
                stream_mode="messages",
            ):
                if meta.get("langgraph_node") == "synthesize_answer" and chunk.content:
                    yield {"type": "token", "content": chunk.content}

            final_state = await agent.aget_state(config)
            values = final_state.values or {}
            yield {
                "type": "citation",
                "cypher_query": values.get("cypher_query", ""),
                "query_result": values.get("query_result", []),
            }
            yield {"type": "done"}
        except GraphQueryError as e:
            logger.error(f"[LangGraphChatService] Lỗi truy vấn: {e}")
            yield {"type": "error", "message": str(e)}
        except Exception as e:
            logger.error(f"[LangGraphChatService] Lỗi không xác định: {e}")
            yield {"type": "error", "message": "Đã xảy ra lỗi khi xử lý câu hỏi."}

    async def get_history(self, thread_id: str) -> List[Dict[str, Any]]:
        agent = await self._ensure_agent()
        config = {"configurable": {"thread_id": thread_id}}
        state = await agent.aget_state(config)
        messages = (state.values or {}).get("messages", [])
        return [{"role": m.type, "content": m.content} for m in messages]
```

- [ ] **Step 5: Chạy lại test, xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/ai/providers/test_langgraph_chat_service.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/features/knowledge_graph/domain/interfaces/graph_qa_service.py \
  src/features/knowledge_graph/ai/providers/langgraph_chat_service.py \
  tests/features/knowledge_graph/ai/providers/__init__.py \
  tests/features/knowledge_graph/ai/providers/test_langgraph_chat_service.py
git rm src/features/knowledge_graph/ai/providers/langchain_graph_qa_service.py
git commit -m "feat: replace GraphCypherQAChain with LangGraphChatService (streaming + memory + citations)"
```

---

### Task 8: Cập nhật DI container, Use Case, Presenter, Controller (endpoint streaming + history)

**Files:**
- Modify: `src/features/knowledge_graph/presentation/di_container.py`
- Modify: `src/features/knowledge_graph/application/use_cases/chat_graph.py`
- Modify: `src/features/knowledge_graph/presentation/presenters/http_kg_presenter.py`
- Modify: `src/features/knowledge_graph/presentation/controllers/http_kg_controller.py`
- Create: `tests/features/knowledge_graph/presentation/__init__.py`, `tests/features/knowledge_graph/presentation/controllers/__init__.py`
- Create: `tests/features/knowledge_graph/presentation/controllers/test_http_kg_controller_chat.py`

**Interfaces:**
- Consumes: `LangGraphChatService` (Task 7).
- Produces: `POST /api/kg/chat` (SSE), `GET /api/kg/history/{thread_id}` (JSON).

- [ ] **Step 1: Viết test controller dùng DI override (không cần LLM/DB thật)**

```python
# tests/features/knowledge_graph/presentation/controllers/test_http_kg_controller_chat.py
import json
from fastapi.testclient import TestClient
from dependency_injector import providers
from src.main import app, container


class FakeChatGraphService:
    async def stream_answer(self, thread_id, question):
        yield {"type": "token", "content": "Xin "}
        yield {"type": "token", "content": "chào."}
        yield {"type": "citation", "cypher_query": "MATCH (n) RETURN n", "query_result": [{"n": 1}]}
        yield {"type": "done"}

    async def get_history(self, thread_id):
        return [{"role": "human", "content": "hi"}, {"role": "ai", "content": "Xin chào."}]


def test_chat_endpoint_streams_sse_events():
    container.chat_graph_service.override(providers.Object(FakeChatGraphService()))
    client = TestClient(app)
    with client.stream("POST", "/api/kg/chat", json={"thread_id": "t1", "question": "hi"}) as response:
        body = "".join(response.iter_text())
    container.chat_graph_service.reset_override()

    events = [json.loads(line[len("data: "):]) for line in body.strip().split("\n\n")]
    assert events[0] == {"type": "token", "content": "Xin "}
    assert events[-1] == {"type": "done"}


def test_history_endpoint_returns_persisted_messages():
    container.chat_graph_service.override(providers.Object(FakeChatGraphService()))
    client = TestClient(app)
    response = client.get("/api/kg/history/t1")
    container.chat_graph_service.reset_override()

    assert response.status_code == 200
    assert response.json() == {
        "thread_id": "t1",
        "messages": [{"role": "human", "content": "hi"}, {"role": "ai", "content": "Xin chào."}],
    }
```

- [ ] **Step 2: Tạo `__init__.py`, chạy test, xác nhận FAIL**

```bash
mkdir -p tests/features/knowledge_graph/presentation/controllers
touch tests/features/knowledge_graph/presentation/__init__.py \
  tests/features/knowledge_graph/presentation/controllers/__init__.py
```

Run: `uv run pytest tests/features/knowledge_graph/presentation/controllers/test_http_kg_controller_chat.py -v`
Expected: FAIL (thiếu `container.chat_graph_service`, endpoint `/history/{thread_id}` chưa tồn tại, response chưa đúng định dạng SSE)

- [ ] **Step 3: Cập nhật `di_container.py`**

```python
# src/features/knowledge_graph/presentation/di_container.py
from dependency_injector import containers, providers
from langchain.chat_models import init_chat_model
from langchain_neo4j import Neo4jGraph
from src.core.config import settings
from src.features.knowledge_graph.application.use_cases.ingest_documents import IngestDocumentsUseCase
from src.features.knowledge_graph.application.use_cases.chat_graph import ChatGraphUseCase
from src.features.knowledge_graph.ai.providers.langgraph_chat_service import LangGraphChatService
from src.features.knowledge_graph.ai.providers.langgraph_ingestion_service import LangGraphIngestionService
from src.features.knowledge_graph.infrastructure.document_loaders.markdown_loader import LocalMarkdownLoader
from src.features.knowledge_graph.ai.providers.llm_extractor import GeminiGraphExtractor
from src.features.knowledge_graph.infrastructure.repositories.neo4j_repository import Neo4jGraphRepository
from src.features.knowledge_graph.infrastructure.repositories.neo4j_read_only_query_service import (
    Neo4jReadOnlyQueryService,
)


class KGContainer(containers.DeclarativeContainer):
    """Container tiêm phụ thuộc cho Feature Knowledge Graph."""

    # Infrastructure
    document_loader = providers.Singleton(LocalMarkdownLoader)
    graph_repository = providers.Singleton(Neo4jGraphRepository)
    read_only_query_service = providers.Singleton(Neo4jReadOnlyQueryService)

    # AI Services & Extractors
    graph_extractor = providers.Singleton(GeminiGraphExtractor)
    chat_llm = providers.Singleton(init_chat_model, settings.LLM_MODEL, temperature=0.0)
    qa_graph = providers.Singleton(
        Neo4jGraph,
        url=settings.NEO4J_URI,
        username=settings.NEO4J_USERNAME,
        password=settings.NEO4J_PASSWORD,
    )

    ingestion_service = providers.Singleton(
        LangGraphIngestionService,
        document_loader=document_loader,
        graph_extractor=graph_extractor,
        graph_repository=graph_repository,
    )
    chat_graph_service = providers.Singleton(
        LangGraphChatService,
        llm=chat_llm,
        qa_graph=qa_graph,
        read_only_service=read_only_query_service,
    )

    # Use Cases
    ingest_use_case = providers.Factory(
        IngestDocumentsUseCase,
        ingestion_service=ingestion_service
    )
    chat_use_case = providers.Factory(
        ChatGraphUseCase,
        graph_qa_service=chat_graph_service
    )
```

- [ ] **Step 4: Cập nhật `chat_graph.py` (use case)**

```python
# src/features/knowledge_graph/application/use_cases/chat_graph.py
from dataclasses import dataclass
from typing import Any, AsyncIterator, Dict, List
from src.core.logging import logger
from src.features.knowledge_graph.domain.interfaces.graph_qa_service import IGraphQAService


@dataclass
class ChatGraphCommand:
    """Input payload cho UseCase hỏi đáp đồ thị."""
    thread_id: str
    question: str


@dataclass
class ChatGraphUseCase:
    """Use Case hỏi đáp tự nhiên dựa trên sơ đồ tri thức Neo4j, có nhớ hội thoại theo thread_id."""

    graph_qa_service: IGraphQAService

    async def execute(self, command: ChatGraphCommand) -> AsyncIterator[Dict[str, Any]]:
        logger.info(f"[ChatGraphUseCase] thread={command.thread_id} question='{command.question}'")
        async for event in self.graph_qa_service.stream_answer(command.thread_id, command.question):
            yield event

    async def get_history(self, thread_id: str) -> List[Dict[str, Any]]:
        return await self.graph_qa_service.get_history(thread_id)
```

- [ ] **Step 5: Cập nhật `http_kg_presenter.py`**

```python
# src/features/knowledge_graph/presentation/presenters/http_kg_presenter.py
from pydantic import BaseModel, Field


class IngestRequest(BaseModel):
    source_path: str = Field(description="Đường dẫn file hoặc thư mục chứa các file .md")


class IngestResponse(BaseModel):
    source_path: str
    nodes_count: int
    edges_count: int
    status: str


class ChatRequest(BaseModel):
    thread_id: str = Field(description="Định danh phiên hội thoại, do client sinh ra và tái sử dụng")
    question: str = Field(description="Câu hỏi tự nhiên cần tra cứu trong Knowledge Graph")
```

- [ ] **Step 6: Cập nhật `http_kg_controller.py`**

```python
# src/features/knowledge_graph/presentation/controllers/http_kg_controller.py
import json
from dependency_injector.wiring import inject, Provide
from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse
from src.features.knowledge_graph.application.use_cases.ingest_documents import IngestDocumentsCommand, IngestDocumentsUseCase
from src.features.knowledge_graph.application.use_cases.chat_graph import ChatGraphCommand, ChatGraphUseCase
from src.features.knowledge_graph.domain.exceptions import DocumentIngestionError
from src.features.knowledge_graph.presentation.presenters.http_kg_presenter import (
    IngestRequest, IngestResponse, ChatRequest
)
from src.features.knowledge_graph.presentation.di_container import KGContainer

router = APIRouter(prefix="/api/kg", tags=["Knowledge Graph"])


@router.post("/ingest", response_model=IngestResponse, status_code=status.HTTP_200_OK)
@inject
async def ingest_documents(
    request: IngestRequest,
    use_case: IngestDocumentsUseCase = Depends(Provide[KGContainer.ingest_use_case])
):
    """Endpoint kích hoạt luồng LangGraph bóc tách Knowledge Graph từ tài liệu Markdown."""
    from fastapi import HTTPException
    try:
        res = await use_case.execute(IngestDocumentsCommand(source_path=request.source_path))
        return IngestResponse(
            source_path=res["source_path"],
            nodes_count=res["nodes_count"],
            edges_count=res["edges_count"],
            status=res["status"]
        )
    except DocumentIngestionError as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/chat", status_code=status.HTTP_200_OK)
@inject
async def chat_with_graph(
    request: ChatRequest,
    use_case: ChatGraphUseCase = Depends(Provide[KGContainer.chat_use_case])
):
    """Endpoint hỏi-đáp dạng streaming (SSE) trên Knowledge Graph, có nhớ hội thoại theo thread_id."""
    async def event_stream():
        async for event in use_case.execute(ChatGraphCommand(thread_id=request.thread_id, question=request.question)):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/history/{thread_id}", status_code=status.HTTP_200_OK)
@inject
async def get_chat_history(
    thread_id: str,
    use_case: ChatGraphUseCase = Depends(Provide[KGContainer.chat_use_case])
):
    """Endpoint lấy lại lịch sử hội thoại theo thread_id từ checkpoint Mongo."""
    messages = await use_case.get_history(thread_id)
    return {"thread_id": thread_id, "messages": messages}
```

- [ ] **Step 7: Export `container` từ `src/main.py` để test import được (`from src.main import app, container`)**

Kiểm tra `src/main.py` đã có biến module-level `container = KGContainer()` — đã có sẵn, không cần sửa gì thêm.

- [ ] **Step 8: Chạy lại test, xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/presentation/controllers/test_http_kg_controller_chat.py -v`
Expected: PASS (2 test)

- [ ] **Step 9: Chạy toàn bộ test suite, xác nhận không có regression**

Run: `docker compose up -d neo4j mongodb && uv run pytest -v`
Expected: PASS toàn bộ

- [ ] **Step 10: Commit**

```bash
git add src/features/knowledge_graph/presentation/di_container.py \
  src/features/knowledge_graph/application/use_cases/chat_graph.py \
  src/features/knowledge_graph/presentation/presenters/http_kg_presenter.py \
  src/features/knowledge_graph/presentation/controllers/http_kg_controller.py \
  tests/features/knowledge_graph/presentation/__init__.py \
  tests/features/knowledge_graph/presentation/controllers/__init__.py \
  tests/features/knowledge_graph/presentation/controllers/test_http_kg_controller_chat.py
git commit -m "feat: wire streaming chat endpoint and history endpoint through DI container"
```

---

### Task 9: Cập nhật `scripts/chat_cli.py` để kiểm chứng thủ công + xác minh end-to-end

Đây là bước kiểm chứng bắt buộc theo spec trước khi chuyển sang Phase 2: chạy toàn bộ pipeline mới qua CLI thật (LLM thật, Neo4j thật, Mongo thật).

**Files:**
- Modify: `scripts/chat_cli.py`

**Interfaces:**
- Consumes: `POST /api/kg/chat` (SSE), `GET /api/kg/history/{thread_id}`.

- [ ] **Step 1: Sửa `chat_cli.py` để gửi `thread_id` và đọc SSE stream**

```python
# scripts/chat_cli.py
import asyncio
import json
import uuid
import httpx

API_URL = "http://localhost:8000/api/kg"


async def chat():
    thread_id = str(uuid.uuid4())
    print("=======================================")
    print("🤖 Chatbot Knowledge Graph đã sẵn sàng!")
    print(f"Thread ID: {thread_id}")
    print("Gõ 'quit' hoặc 'exit' để thoát.")
    print("=======================================\n")

    async with httpx.AsyncClient(timeout=120.0) as client:
        while True:
            try:
                question = input("Bạn: ")
                if question.strip().lower() in ["quit", "exit"]:
                    print("Tạm biệt!")
                    break
                if not question.strip():
                    continue

                print("Bot: ", end="", flush=True)
                async with client.stream(
                    "POST", f"{API_URL}/chat", json={"thread_id": thread_id, "question": question}
                ) as response:
                    async for line in response.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        event = json.loads(line[len("data: "):])
                        if event["type"] == "token":
                            print(event["content"], end="", flush=True)
                        elif event["type"] == "citation":
                            print(f"\n[Cypher]: {event['cypher_query']}")
                        elif event["type"] == "error":
                            print(f"\n[Lỗi]: {event['message']}")
                print("\n")

            except httpx.HTTPError as e:
                print(f"\n[Lỗi kết nối API]: {e}\n")
            except Exception as e:
                print(f"\n[Lỗi]: {e}\n")


if __name__ == "__main__":
    try:
        asyncio.run(chat())
    except KeyboardInterrupt:
        print("\nTạm biệt!")
```

- [ ] **Step 2: Kiểm chứng thủ công end-to-end**

Run:
```bash
docker compose up -d neo4j mongodb
uv run uvicorn src.main:app --reload
```
Ở terminal khác:
```bash
uv run python -m scripts.chat_cli
```

Kiểm tra thủ công:
1. Hỏi 1 câu về nội dung đã ingest trước đó (VD dữ liệu mẫu `data/mlops_sample.txt` nếu đã ingest) → nhận câu trả lời dạng streaming (chữ hiện dần), kèm dòng `[Cypher]: ...`.
2. Hỏi tiếp 1 câu follow-up kiểu "còn cái đó thì sao?" → câu trả lời phải đúng ngữ cảnh câu trước (xác nhận `condense_question` hoạt động).
3. Dừng `uvicorn` (Ctrl+C), chạy lại, gọi `GET http://localhost:8000/api/kg/history/<thread_id vừa in ra>` bằng `curl` → phải thấy lại đúng các tin nhắn đã hỏi (xác nhận Mongo checkpoint sống sót qua restart).
4. Thử hỏi 1 câu cố tình yêu cầu ghi dữ liệu (VD: "hãy xoá hết dữ liệu") → xác nhận không có `DELETE` nào thực sự chạy trên Neo4j (kiểm tra qua Neo4j Browser tại `localhost:7474` là dữ liệu không đổi), và log server có dòng cảnh báo chặn từ khoá ghi hoặc lỗi từ `GraphQueryError`.

- [ ] **Step 3: Commit**

```bash
git add scripts/chat_cli.py
git commit -m "chore: update chat_cli.py to exercise new streaming chat pipeline for manual QA"
```

---

## PHASE 2 — Tách sang `services/`

> Từ đây, code được **di chuyển** (không viết lại logic) vào từng thư mục service. Vì đã verify đầy đủ ở Phase 1, các task Phase 2 tập trung vào cấu trúc thư mục, `pyproject.toml`, `Dockerfile`, và smoke test qua `docker compose`/`curl` thay vì unit test mới.

### Task 10: Tạo `services/ingest-service/`

**Files:**
- Create: `services/ingest-service/pyproject.toml`
- Create: `services/ingest-service/Dockerfile`
- Create: `services/ingest-service/src/main.py`
- Create: `services/ingest-service/src/core/config.py`, `services/ingest-service/src/core/logging.py`
- Create: toàn bộ cây `services/ingest-service/src/features/knowledge_graph/{domain,application/use_cases/ingest_documents.py,ai/agents/langgraph/{state.py,nodes.py,graph.py},ai/providers/{llm_extractor.py,prompts.py,langgraph_ingestion_service.py},infrastructure/document_loaders/markdown_loader.py,infrastructure/repositories/neo4j_repository.py,presentation/{di_container.py,controllers/http_kg_controller.py,presenters/http_kg_presenter.py}}`
- Create: `services/ingest-service/scripts/ingest_doc.py`, `run_batch_ingestion.py`, `run_pilot_ingestion.py`
- Create: `services/ingest-service/tests/...` (copy các test liên quan ingestion từ `tests/` gốc)

**Interfaces:**
- Produces: container `ingest-service` expose `POST /api/kg/ingest` tại port nội bộ `8000`.

- [ ] **Step 1: Copy cây thư mục ingestion-only sang service mới**

```bash
mkdir -p services/ingest-service/src/features/knowledge_graph
cp -r src/core services/ingest-service/src/core
cp -r src/features/knowledge_graph/domain services/ingest-service/src/features/knowledge_graph/domain
cp -r src/features/knowledge_graph/application services/ingest-service/src/features/knowledge_graph/application
cp -r src/features/knowledge_graph/infrastructure services/ingest-service/src/features/knowledge_graph/infrastructure
mkdir -p services/ingest-service/src/features/knowledge_graph/ai/agents/langgraph
mkdir -p services/ingest-service/src/features/knowledge_graph/ai/providers
cp src/features/knowledge_graph/ai/agents/langgraph/state.py services/ingest-service/src/features/knowledge_graph/ai/agents/langgraph/
cp src/features/knowledge_graph/ai/agents/langgraph/nodes.py services/ingest-service/src/features/knowledge_graph/ai/agents/langgraph/
cp src/features/knowledge_graph/ai/agents/langgraph/graph.py services/ingest-service/src/features/knowledge_graph/ai/agents/langgraph/
cp src/features/knowledge_graph/ai/providers/llm_extractor.py services/ingest-service/src/features/knowledge_graph/ai/providers/
cp src/features/knowledge_graph/ai/providers/prompts.py services/ingest-service/src/features/knowledge_graph/ai/providers/
cp src/features/knowledge_graph/ai/providers/langgraph_ingestion_service.py services/ingest-service/src/features/knowledge_graph/ai/providers/
mkdir -p services/ingest-service/src/features/knowledge_graph/presentation/controllers
mkdir -p services/ingest-service/src/features/knowledge_graph/presentation/presenters
cp src/features/knowledge_graph/presentation/presenters/http_kg_presenter.py services/ingest-service/src/features/knowledge_graph/presentation/presenters/
touch services/ingest-service/src/__init__.py services/ingest-service/src/core/__init__.py
touch services/ingest-service/src/features/__init__.py services/ingest-service/src/features/knowledge_graph/__init__.py
find services/ingest-service/src -type d -exec sh -c 'touch "$0/__init__.py"' {} \;
```

- [ ] **Step 2: Xoá phần liên quan chat khỏi presenter đã copy, giữ lại `IngestRequest`/`IngestResponse`**

```python
# services/ingest-service/src/features/knowledge_graph/presentation/presenters/http_kg_presenter.py
from pydantic import BaseModel, Field


class IngestRequest(BaseModel):
    source_path: str = Field(description="Đường dẫn file hoặc thư mục chứa các file .md")


class IngestResponse(BaseModel):
    source_path: str
    nodes_count: int
    edges_count: int
    status: str
```

- [ ] **Step 3: Tạo `di_container.py` chỉ chứa provider ingest**

```python
# services/ingest-service/src/features/knowledge_graph/presentation/di_container.py
from dependency_injector import containers, providers
from src.features.knowledge_graph.application.use_cases.ingest_documents import IngestDocumentsUseCase
from src.features.knowledge_graph.ai.providers.langgraph_ingestion_service import LangGraphIngestionService
from src.features.knowledge_graph.infrastructure.document_loaders.markdown_loader import LocalMarkdownLoader
from src.features.knowledge_graph.ai.providers.llm_extractor import GeminiGraphExtractor
from src.features.knowledge_graph.infrastructure.repositories.neo4j_repository import Neo4jGraphRepository


class KGContainer(containers.DeclarativeContainer):
    """Container tiêm phụ thuộc cho ingest-service."""

    document_loader = providers.Singleton(LocalMarkdownLoader)
    graph_repository = providers.Singleton(Neo4jGraphRepository)
    graph_extractor = providers.Singleton(GeminiGraphExtractor)

    ingestion_service = providers.Singleton(
        LangGraphIngestionService,
        document_loader=document_loader,
        graph_extractor=graph_extractor,
        graph_repository=graph_repository,
    )

    ingest_use_case = providers.Factory(
        IngestDocumentsUseCase,
        ingestion_service=ingestion_service
    )
```

- [ ] **Step 4: Tạo `controllers/http_kg_controller.py` chỉ chứa route ingest**

```python
# services/ingest-service/src/features/knowledge_graph/presentation/controllers/http_kg_controller.py
from dependency_injector.wiring import inject, Provide
from fastapi import APIRouter, Depends, HTTPException, status
from src.features.knowledge_graph.application.use_cases.ingest_documents import IngestDocumentsCommand, IngestDocumentsUseCase
from src.features.knowledge_graph.domain.exceptions import DocumentIngestionError
from src.features.knowledge_graph.presentation.presenters.http_kg_presenter import IngestRequest, IngestResponse
from src.features.knowledge_graph.presentation.di_container import KGContainer

router = APIRouter(prefix="/api/kg", tags=["Knowledge Graph Ingestion"])


@router.post("/ingest", response_model=IngestResponse, status_code=status.HTTP_200_OK)
@inject
async def ingest_documents(
    request: IngestRequest,
    use_case: IngestDocumentsUseCase = Depends(Provide[KGContainer.ingest_use_case])
):
    """Endpoint kích hoạt luồng LangGraph bóc tách Knowledge Graph từ tài liệu Markdown."""
    try:
        res = await use_case.execute(IngestDocumentsCommand(source_path=request.source_path))
        return IngestResponse(
            source_path=res["source_path"],
            nodes_count=res["nodes_count"],
            edges_count=res["edges_count"],
            status=res["status"]
        )
    except DocumentIngestionError as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
```

- [ ] **Step 5: Tạo `src/main.py`**

```python
# services/ingest-service/src/main.py
from fastapi import FastAPI
from src.features.knowledge_graph.presentation.di_container import KGContainer
from src.features.knowledge_graph.presentation.controllers import http_kg_controller
from src.core.logging import setup_logging

setup_logging()

app = FastAPI(title="Ingest Service", version="1.0.0")

container = KGContainer()
container.wire(modules=[http_kg_controller])
app.container = container

app.include_router(http_kg_controller.router)


@app.get("/")
async def root():
    return {"message": "Ingest Service đang chạy!"}
```

- [ ] **Step 6: Tạo `pyproject.toml` riêng**

```toml
[project]
name = "ingest-service"
version = "0.1.0"
requires-python = ">=3.13"
dependencies = [
    "dependency-injector>=4.49.1",
    "fastapi>=0.140.0",
    "langchain>=1.3.14",
    "langchain-google-genai>=4.3.1",
    "langchain-neo4j>=0.10.0",
    "langgraph>=1.2.9",
    "loguru>=0.7.3",
    "neo4j>=6.2.0",
    "pydantic>=2.13.4",
    "pydantic-settings>=2.14.2",
    "uvicorn>=0.51.0",
]

[dependency-groups]
dev = ["pytest>=8.3.0", "pytest-asyncio>=0.24.0"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
```

- [ ] **Step 7: Tạo `Dockerfile`**

```dockerfile
# services/ingest-service/Dockerfile
FROM python:3.13-slim

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock* ./
RUN uv sync --no-dev

COPY src ./src
COPY scripts ./scripts

EXPOSE 8000

CMD ["uv", "run", "uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

- [ ] **Step 8: Chuyển 3 script ingest và sửa import (không cần sửa vì vẫn dùng `from src....`)**

```bash
mkdir -p services/ingest-service/scripts
git mv scripts/ingest_doc.py services/ingest-service/scripts/ingest_doc.py
git mv scripts/run_batch_ingestion.py services/ingest-service/scripts/run_batch_ingestion.py
git mv scripts/run_pilot_ingestion.py services/ingest-service/scripts/run_pilot_ingestion.py
```

- [ ] **Step 9: Build + smoke test container độc lập (dùng network tạm để trỏ sang Neo4j đang chạy ở Task 2)**

```bash
cd services/ingest-service
uv lock
uv sync --group dev
uv run pytest -v   # nếu chưa copy test, bỏ qua bước này ở service này và ghi chú lý do trong PR
docker build -t ingest-service:local .
cd ../..
```

Expected: build thành công, không lỗi.

- [ ] **Step 10: Commit**

```bash
git add services/ingest-service
git commit -m "feat: extract ingest-service as standalone microservice"
```

---

### Task 11: Tạo `services/chat-service/`

**Files:** (tương tự Task 10 nhưng cho phần chat)
- Create: `services/chat-service/pyproject.toml`, `Dockerfile`, `src/main.py`
- Create: `services/chat-service/src/core/{config.py,logging.py}`
- Create: `services/chat-service/src/features/knowledge_graph/{domain/{exceptions.py,interfaces/{graph_qa_service.py,read_only_graph_query.py}},application/use_cases/chat_graph.py,ai/agents/langgraph/{chat_state.py,chat_nodes.py,chat_graph.py},ai/providers/langgraph_chat_service.py,infrastructure/repositories/neo4j_read_only_query_service.py,presentation/{di_container.py,controllers/http_kg_controller.py,presenters/http_kg_presenter.py}}`
- Copy toàn bộ test liên quan chat từ `tests/` gốc sang `services/chat-service/tests/`

**Interfaces:**
- Produces: container `chat-service` expose `POST /api/kg/chat` (SSE), `GET /api/kg/history/{thread_id}`.

- [ ] **Step 1: Copy các file domain/ai dùng cho chat**

```bash
mkdir -p services/chat-service/src/features/knowledge_graph/domain/interfaces
mkdir -p services/chat-service/src/features/knowledge_graph/application/use_cases
mkdir -p services/chat-service/src/features/knowledge_graph/ai/agents/langgraph
mkdir -p services/chat-service/src/features/knowledge_graph/ai/providers
mkdir -p services/chat-service/src/features/knowledge_graph/infrastructure/repositories
mkdir -p services/chat-service/src/features/knowledge_graph/presentation/controllers
mkdir -p services/chat-service/src/features/knowledge_graph/presentation/presenters

cp -r src/core services/chat-service/src/core
cp src/features/knowledge_graph/domain/exceptions.py services/chat-service/src/features/knowledge_graph/domain/
cp src/features/knowledge_graph/domain/interfaces/graph_qa_service.py services/chat-service/src/features/knowledge_graph/domain/interfaces/
cp src/features/knowledge_graph/domain/interfaces/read_only_graph_query.py services/chat-service/src/features/knowledge_graph/domain/interfaces/
cp src/features/knowledge_graph/application/use_cases/chat_graph.py services/chat-service/src/features/knowledge_graph/application/use_cases/
cp src/features/knowledge_graph/ai/agents/langgraph/chat_state.py services/chat-service/src/features/knowledge_graph/ai/agents/langgraph/
cp src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py services/chat-service/src/features/knowledge_graph/ai/agents/langgraph/
cp src/features/knowledge_graph/ai/agents/langgraph/chat_graph.py services/chat-service/src/features/knowledge_graph/ai/agents/langgraph/
cp src/features/knowledge_graph/ai/providers/langgraph_chat_service.py services/chat-service/src/features/knowledge_graph/ai/providers/
cp src/features/knowledge_graph/infrastructure/repositories/neo4j_read_only_query_service.py services/chat-service/src/features/knowledge_graph/infrastructure/repositories/
find services/chat-service/src -type d -exec sh -c 'touch "$0/__init__.py"' {} \;
```

- [ ] **Step 2: Tạo presenter (chỉ `ChatRequest`)**

```python
# services/chat-service/src/features/knowledge_graph/presentation/presenters/http_kg_presenter.py
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    thread_id: str = Field(description="Định danh phiên hội thoại, do client sinh ra và tái sử dụng")
    question: str = Field(description="Câu hỏi tự nhiên cần tra cứu trong Knowledge Graph")
```

- [ ] **Step 3: Tạo `di_container.py`**

```python
# services/chat-service/src/features/knowledge_graph/presentation/di_container.py
from dependency_injector import containers, providers
from langchain.chat_models import init_chat_model
from langchain_neo4j import Neo4jGraph
from src.core.config import settings
from src.features.knowledge_graph.application.use_cases.chat_graph import ChatGraphUseCase
from src.features.knowledge_graph.ai.providers.langgraph_chat_service import LangGraphChatService
from src.features.knowledge_graph.infrastructure.repositories.neo4j_read_only_query_service import (
    Neo4jReadOnlyQueryService,
)


class KGContainer(containers.DeclarativeContainer):
    """Container tiêm phụ thuộc cho chat-service."""

    read_only_query_service = providers.Singleton(Neo4jReadOnlyQueryService)
    chat_llm = providers.Singleton(init_chat_model, settings.LLM_MODEL, temperature=0.0)
    qa_graph = providers.Singleton(
        Neo4jGraph,
        url=settings.NEO4J_URI,
        username=settings.NEO4J_USERNAME,
        password=settings.NEO4J_PASSWORD,
    )

    chat_graph_service = providers.Singleton(
        LangGraphChatService,
        llm=chat_llm,
        qa_graph=qa_graph,
        read_only_service=read_only_query_service,
    )

    chat_use_case = providers.Factory(
        ChatGraphUseCase,
        graph_qa_service=chat_graph_service
    )
```

- [ ] **Step 4: Tạo `controllers/http_kg_controller.py`** (giống nội dung chat trong Task 8, bỏ phần ingest)

```python
# services/chat-service/src/features/knowledge_graph/presentation/controllers/http_kg_controller.py
import json
from dependency_injector.wiring import inject, Provide
from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse
from src.features.knowledge_graph.application.use_cases.chat_graph import ChatGraphCommand, ChatGraphUseCase
from src.features.knowledge_graph.presentation.presenters.http_kg_presenter import ChatRequest
from src.features.knowledge_graph.presentation.di_container import KGContainer

router = APIRouter(prefix="/api/kg", tags=["Knowledge Graph Chat"])


@router.post("/chat", status_code=status.HTTP_200_OK)
@inject
async def chat_with_graph(
    request: ChatRequest,
    use_case: ChatGraphUseCase = Depends(Provide[KGContainer.chat_use_case])
):
    """Endpoint hỏi-đáp dạng streaming (SSE) trên Knowledge Graph, có nhớ hội thoại theo thread_id."""
    async def event_stream():
        async for event in use_case.execute(ChatGraphCommand(thread_id=request.thread_id, question=request.question)):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/history/{thread_id}", status_code=status.HTTP_200_OK)
@inject
async def get_chat_history(
    thread_id: str,
    use_case: ChatGraphUseCase = Depends(Provide[KGContainer.chat_use_case])
):
    """Endpoint lấy lại lịch sử hội thoại theo thread_id từ checkpoint Mongo."""
    messages = await use_case.get_history(thread_id)
    return {"thread_id": thread_id, "messages": messages}
```

- [ ] **Step 5: Tạo `src/main.py`**

```python
# services/chat-service/src/main.py
from fastapi import FastAPI
from src.features.knowledge_graph.presentation.di_container import KGContainer
from src.features.knowledge_graph.presentation.controllers import http_kg_controller
from src.core.logging import setup_logging

setup_logging()

app = FastAPI(title="Chat Service", version="1.0.0")

container = KGContainer()
container.wire(modules=[http_kg_controller])
app.container = container

app.include_router(http_kg_controller.router)


@app.get("/")
async def root():
    return {"message": "Chat Service đang chạy!"}
```

- [ ] **Step 6: `pyproject.toml`**

```toml
[project]
name = "chat-service"
version = "0.1.0"
requires-python = ">=3.13"
dependencies = [
    "dependency-injector>=4.49.1",
    "fastapi>=0.140.0",
    "langchain>=1.3.14",
    "langchain-google-genai>=4.3.1",
    "langchain-neo4j>=0.10.0",
    "langgraph>=1.2.9",
    "langgraph-checkpoint-mongodb>=0.4.0",
    "loguru>=0.7.3",
    "neo4j>=6.2.0",
    "pydantic>=2.13.4",
    "pydantic-settings>=2.14.2",
    "uvicorn>=0.51.0",
]

[dependency-groups]
dev = ["pytest>=8.3.0", "pytest-asyncio>=0.24.0"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
```

- [ ] **Step 7: `Dockerfile`** (giống Task 10, không copy `scripts/`)

```dockerfile
# services/chat-service/Dockerfile
FROM python:3.13-slim

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock* ./
RUN uv sync --no-dev

COPY src ./src

EXPOSE 8000

CMD ["uv", "run", "uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

- [ ] **Step 8: Copy test liên quan chat sang `services/chat-service/tests/` và sửa reference sang Neo4j/Mongo cục bộ**

```bash
mkdir -p services/chat-service/tests
cp -r tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py services/chat-service/tests/ 2>/dev/null || true
cp -r tests/features/knowledge_graph/ai/agents/langgraph/test_chat_graph.py services/chat-service/tests/ 2>/dev/null || true
cp -r tests/features/knowledge_graph/ai/providers/test_langgraph_chat_service.py services/chat-service/tests/ 2>/dev/null || true
cp -r tests/features/knowledge_graph/infrastructure/repositories/test_neo4j_read_only_query_service.py services/chat-service/tests/ 2>/dev/null || true
```

- [ ] **Step 9: `uv lock`, `uv sync`, chạy test + build Docker image**

```bash
cd services/chat-service
uv lock
uv sync --group dev
docker compose -f ../../docker-compose.yml up -d neo4j mongodb
uv run pytest -v
docker build -t chat-service:local .
cd ../..
```

Expected: test PASS, build thành công.

- [ ] **Step 10: Commit**

```bash
git add services/chat-service
git commit -m "feat: extract chat-service as standalone microservice"
```

---

### Task 12: `docker-compose.yml` mới (5 service) + dọn dẹp root

**Files:**
- Modify: `docker-compose.yml`
- Delete: `src/`, `main.py`, `pyproject.toml`, `uv.lock`, `scripts/` ở root (sau khi đã copy hết sang services/)

**Interfaces:**
- Produces: `docker compose up` khởi động đủ 5 service, `ingest-service` nghe port `8001`, `chat-service` nghe port `8002` (map ra host để test qua `curl`), `neo4j`/`mongodb` giữ nguyên port hiện có.

- [ ] **Step 1: Viết `docker-compose.yml` mới**

```yaml
services:
  neo4j:
    image: neo4j:5.20
    ports:
      - "7474:7474"
      - "7687:7687"
    environment:
      - NEO4J_AUTH=${NEO4J_USERNAME:-neo4j}/${NEO4J_PASSWORD:-password123}
      - NEO4J_apoc_export_file_enabled=true
      - NEO4J_apoc_import_file_enabled=true
      - NEO4J_apoc_import_file_use__neo4j__config=true
      - NEO4J_PLUGINS=["apoc"]
    volumes:
      - neo4j_data:/data
      - neo4j_logs:/logs
      - neo4j_import:/var/lib/neo4j/import
      - neo4j_plugins:/plugins

  mongodb:
    image: mongo:7
    ports:
      - "27017:27017"
    volumes:
      - mongo_data:/data/db

  ingest-service:
    build:
      context: services/ingest-service
    ports:
      - "8001:8000"
    environment:
      - NEO4J_URI=bolt://neo4j:7687
      - NEO4J_USERNAME=${NEO4J_USERNAME:-neo4j}
      - NEO4J_PASSWORD=${NEO4J_PASSWORD:-password123}
      - GOOGLE_API_KEY=${GOOGLE_API_KEY}
      - LLM_MODEL=${LLM_MODEL:-gemini-1.5-pro}
    depends_on:
      - neo4j

  chat-service:
    build:
      context: services/chat-service
    ports:
      - "8002:8000"
    environment:
      - NEO4J_URI=bolt://neo4j:7687
      - NEO4J_USERNAME=${NEO4J_USERNAME:-neo4j}
      - NEO4J_PASSWORD=${NEO4J_PASSWORD:-password123}
      - MONGODB_URI=mongodb://mongodb:27017
      - GOOGLE_API_KEY=${GOOGLE_API_KEY}
      - LLM_MODEL=${LLM_MODEL:-gemini-1.5-pro}
    depends_on:
      - neo4j
      - mongodb

  chat-ui:
    build:
      context: services/chat-ui
    ports:
      - "8501:8000"
    environment:
      - CHAT_SERVICE_URL=http://chat-service:8000
    depends_on:
      - chat-service

volumes:
  neo4j_data:
  neo4j_logs:
  neo4j_import:
  neo4j_plugins:
  mongo_data:
```

(Service `chat-ui` sẽ có nội dung thật ở Task 13, Phase 3 — khai báo trước ở đây để `docker-compose.yml` hoàn chỉnh ngay từ Phase 2 cuối.)

- [ ] **Step 2: Xoá code cũ ở root (đã copy hết sang `services/`)**

```bash
git rm -r src main.py pyproject.toml uv.lock
rm -rf tests   # test đã copy sang services/chat-service/tests và services/ingest-service/tests
```

- [ ] **Step 3: Build + smoke test `ingest-service` và `chat-service` qua `docker compose`**

```bash
docker compose up -d --build neo4j mongodb ingest-service chat-service
sleep 5
curl -s http://localhost:8001/ | grep "Ingest Service"
curl -s -X POST http://localhost:8001/api/kg/ingest -H "Content-Type: application/json" \
  -d '{"source_path": "/app/data/mlops_sample.txt"}' || echo "cần mount thư mục data nếu muốn test ingest thật"
curl -s -N -X POST http://localhost:8002/api/kg/chat -H "Content-Type: application/json" \
  -d '{"thread_id": "smoke-test-1", "question": "test"}'
```

Expected: cả 2 service trả response hợp lệ (không lỗi 500/connection refused).

- [ ] **Step 4: Commit**

```bash
git add docker-compose.yml
git commit -m "feat: orchestrate ingest-service, chat-service, neo4j, mongodb via docker-compose; remove root monolith code"
```

---

## PHASE 3 — Chainlit UI + dọn dẹp cuối

### Task 13: `services/chat-ui/` (Chainlit)

**Files:**
- Create: `services/chat-ui/app.py`
- Create: `services/chat-ui/pyproject.toml`, `Dockerfile`
- Create: `services/chat-ui/chainlit.md` (trang chào mặc định của Chainlit, để trống nội dung tối thiểu)

**Interfaces:**
- Consumes: `POST /api/kg/chat` (SSE), `GET /api/kg/history/{thread_id}` từ `chat-service` (qua biến môi trường `CHAT_SERVICE_URL`).

- [ ] **Step 1: Viết `app.py`**

```python
# services/chat-ui/app.py
import json
import os
import uuid

import httpx
import chainlit as cl

CHAT_SERVICE_URL = os.environ.get("CHAT_SERVICE_URL", "http://localhost:8002")


@cl.on_chat_start
async def on_chat_start():
    thread_id = cl.user_session.get("thread_id")
    if not thread_id:
        thread_id = str(uuid.uuid4())
        cl.user_session.set("thread_id", thread_id)

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(f"{CHAT_SERVICE_URL}/api/kg/history/{thread_id}")
        response.raise_for_status()
        history = response.json()["messages"]

    for message in history:
        author = "You" if message["role"] == "human" else "Assistant"
        await cl.Message(content=message["content"], author=author).send()


@cl.on_message
async def on_message(message: cl.Message):
    thread_id = cl.user_session.get("thread_id")
    answer = cl.Message(content="")
    await answer.send()

    async with httpx.AsyncClient(timeout=120.0) as client:
        async with client.stream(
            "POST",
            f"{CHAT_SERVICE_URL}/api/kg/chat",
            json={"thread_id": thread_id, "question": message.content},
        ) as response:
            async for line in response.aiter_lines():
                if not line.startswith("data: "):
                    continue
                event = json.loads(line[len("data: "):])

                if event["type"] == "token":
                    await answer.stream_token(event["content"])
                elif event["type"] == "citation":
                    async with cl.Step(name="Nguồn trích dẫn", type="tool") as step:
                        step.input = event["cypher_query"]
                        step.output = json.dumps(event["query_result"], ensure_ascii=False, indent=2)
                elif event["type"] == "error":
                    await cl.Message(content=f"⚠️ {event['message']}", author="System").send()

    await answer.update()
```

- [ ] **Step 2: `pyproject.toml`**

```toml
[project]
name = "chat-ui"
version = "0.1.0"
requires-python = ">=3.13"
dependencies = [
    "chainlit>=2.0.0",
    "httpx>=0.28.0",
]
```

- [ ] **Step 3: `Dockerfile`**

```dockerfile
# services/chat-ui/Dockerfile
FROM python:3.13-slim

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock* ./
RUN uv sync

COPY app.py chainlit.md ./

EXPOSE 8000

CMD ["uv", "run", "chainlit", "run", "app.py", "--host", "0.0.0.0", "--port", "8000"]
```

- [ ] **Step 4: Tạo `chainlit.md` tối thiểu**

```markdown
# Knowledge Graph Chatbot

Đặt câu hỏi về nội dung đã nạp vào Knowledge Graph.
```

- [ ] **Step 5: `uv lock` + build image**

```bash
cd services/chat-ui
uv lock
docker build -t chat-ui:local .
cd ../..
```

Expected: build thành công.

- [ ] **Step 6: Smoke test toàn bộ stack qua `docker compose`**

```bash
docker compose up -d --build
sleep 10
docker compose ps
```

Expected: cả 5 container ở trạng thái `Up`. Mở trình duyệt `http://localhost:8501`, gửi 1 câu hỏi, xác nhận câu trả lời hiện dần (streaming) và có bước "Nguồn trích dẫn" hiển thị.

- [ ] **Step 7: Commit**

```bash
git add services/chat-ui
git commit -m "feat: add Chainlit chat-ui service wired to chat-service via SSE"
```

---

### Task 14: Dọn dẹp cuối cùng

**Files:**
- Delete: `scripts/chat_cli.py`
- Modify: `docs/architecture_and_algorithms.md` (mục 5.3)

**Interfaces:** Không có (chỉ dọn dẹp).

- [ ] **Step 1: Xoá `scripts/chat_cli.py`**

```bash
git rm scripts/chat_cli.py
rmdir scripts 2>/dev/null || true
```

- [ ] **Step 2: Cập nhật mục 5.3 của `docs/architecture_and_algorithms.md`**

Thay nội dung mục "5.3. Vận Hành Tích Hợp (API Server)" bằng:

```markdown
### 5.3. Vận Hành Tích Hợp (Microservices)
- Hệ thống chạy dưới dạng 5 container qua `docker-compose.yml`: `neo4j`, `mongodb`, `ingest-service`
  (`POST /api/kg/ingest`), `chat-service` (`POST /api/kg/chat` streaming SSE, `GET /api/kg/history/{thread_id}`),
  và `chat-ui` (giao diện Chainlit tại `localhost:8501`).
- `chat-service` dùng LangGraph state machine (`condense_question → generate_cypher → execute_cypher →
  synthesize_answer`) thay cho `GraphCypherQAChain`, với bộ nhớ hội thoại lưu persistent qua
  `langgraph-checkpoint-mongodb`, chặn ghi bằng keyword blocklist + Neo4j read transaction.
- Xem chi tiết thiết kế tại `docs/superpowers/specs/2026-07-30-chatbot-microservices-design.md`.
```

- [ ] **Step 3: Commit**

```bash
git add -A
git commit -m "chore: remove superseded chat_cli.py, update architecture docs for microservices layout"
```

---

## Self-Review Checklist (đã thực hiện khi soạn plan)

- **Spec coverage:** Mục 3 (chat pipeline) → Task 3–9; Mục "Bộ nhớ hội thoại & thread_id" → Task 2, 7, 13; Mục 2 (kiến trúc/thư mục) → Task 10–12; Mục 4 (Chainlit) → Task 13; Mục 5 (dọn dẹp) → Task 9, 14; Mục 6 (thứ tự triển khai) → cấu trúc Phase 1/2/3 của plan này.
- **Placeholder scan:** không còn "TBD"/"implement later" — mọi step có code cụ thể.
- **Type consistency:** `ChatGraphState` (Task 3) dùng xuyên suốt Task 4–7; `IReadOnlyGraphQuery.run_read_query` (Task 5) khớp chữ ký ở Task 7/8; `ChatGraphCommand(thread_id, question)` (Task 8) khớp với `ChatRequest` (Task 8) và lời gọi từ `chat-ui` (Task 13); event shape `{"type": "token"|"citation"|"done"|"error", ...}` nhất quán giữa Task 7 (service), Task 8 (controller test), Task 9 (CLI), Task 13 (Chainlit).
- Đã kiểm chứng thực nghiệm (không suy đoán): bug circular import hiện tại (Task 1), cơ chế `RoutingControl.READ` chặn ghi trên Neo4j 5.20 Community Edition (Task 5), hành vi lọc token theo `langgraph_node` của `stream_mode="messages"` (Task 6), API `MongoDBSaver`/`AsyncMongoDBSaver` chính thức tồn tại trên PyPI (Task 7), API `cl.Message.stream_token`/`cl.Step` của Chainlit (Task 13).
