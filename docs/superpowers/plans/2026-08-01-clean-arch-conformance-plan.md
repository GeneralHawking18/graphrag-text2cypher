# Clean Arch Conformance (LG-1) Implementation Plan

> **Chưa quen thuật ngữ?** Xem [từ điển thuật ngữ](../THUAT-NGU.md) — giải thích các từ tiếng Anh dùng trong tài liệu này, kèm ví dụ có thật trong repo.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Đưa `ingest-service` và `chat-service` về đúng chuẩn skill `ai-clean-arch` theo quyết định LG-1, sửa 20 findings trong đó 6 là bug thật.

**Architecture:** LangGraph giữ vai orchestrator. Layer 2 (Application) là **boundary layer** — sở hữu Command và contract có kiểu, là cửa duy nhất Presentation được gọi. Mọi dependency của LangGraph node đi qua interface ở `domain/interfaces/`. Business rule (chặn Cypher ghi) chuyển thành value object ở domain. Không có `dict` thô nào đi xuyên layer.

**Tech Stack:** Python 3.13, FastAPI, LangChain 1.x, LangGraph 1.x, `langchain-neo4j`, Neo4j 5.20, MongoDB, `dependency-injector`, Loguru, pytest + pytest-asyncio, `uv`.

**Spec:** `docs/superpowers/specs/2026-08-01-clean-arch-conformance-design.md`

## Global Constraints

- Package manager là `uv`. Không dùng `pip install` hay `poetry add`. Chạy test bằng `uv run pytest`.
- Mỗi service là một project riêng: `cd services/<tên>` trước mọi lệnh `uv`. Chạy từ root repo sẽ không thấy gì.
- Logger: `from src.core.logging import logger`. Không `from loguru import logger` trong module.
- Mọi exception là typed domain exception. Không `raise ValueError` / `RuntimeError` thô.
- Docstring Google style **bằng tiếng Việt**, đủ `Args` / `Returns` / `Raises`; dataclass và entity có `Attributes`.
- UseCase là `@dataclass`, không có `_private_method()`, `execute()` chỉ gọi method trên injected field.
- `asyncio_mode = "auto"` đã bật ở cả hai `pyproject.toml` — test async **không** cần `@pytest.mark.asyncio`.
- "Test xanh" nghĩa là `uv run pytest -m "not integration"`. Integration test cần Neo4j + Mongo thật, chạy riêng khi có `docker compose up`.
- Hợp đồng wire với `services/chat-ui` **không được đổi**. `services/chat-ui/app.py` không sửa dòng nào.
- Interface đặt tên theo domain concept (`Graph` được phép). Tên vendor/framework (`Neo4j`, `LangGraph`, `Gemini`) chỉ xuất hiện ở tên implementation.

## Thứ tự và lý do

`ingest-service` trước (Task 1–6): nhỏ hơn, không streaming, không persistence phức tạp. Validate pattern trước khi chạm `chat-service` (Task 7–12). Test hygiene (Task 13) và config hardening (Task 14) để cuối vì Task 14 là **breaking change** cho local dev. Docstring sweep (Task 15) chốt lại.

---

# PHẦN A — ingest-service

Mọi lệnh trong phần này chạy từ `services/ingest-service/`.

### Task 1: Domain layer ingest — exceptions, IngestionResult, IChunkExtractor

Sửa #13 (exception chết), đặt nền cho #3 và #5.

**Files:**
- Modify: `src/features/knowledge_graph/domain/exceptions.py`
- Create: `src/features/knowledge_graph/domain/entities/ingestion_result.py`
- Create: `src/features/knowledge_graph/domain/interfaces/chunk_extractor.py`
- Create: `tests/features/knowledge_graph/domain/__init__.py`
- Test: `tests/features/knowledge_graph/domain/test_ingestion_result.py`

**Interfaces:**
- Consumes: `DocumentChunk`, `KnowledgeGraphEntity` từ `domain/entities/graph_entity.py` (đã tồn tại).
- Produces:
  - `DocumentIngestionError(message: str)` — giữ nguyên
  - `GraphExtractionError(message: str)` — mới
  - `GraphRepositoryNotConnectedError(message: str)` — mới
  - `GraphQueryError` — **bị xoá**
  - `IngestionResult(source_path: str, nodes_count: int, edges_count: int, failed_chunks: int)`
  - `IChunkExtractor.extract(chunk: DocumentChunk) -> KnowledgeGraphEntity`

- [ ] **Step 1: Tạo **toàn bộ chuỗi** `__init__.py` cho cây test**

```bash
mkdir -p tests/features/knowledge_graph/domain
touch tests/features/__init__.py
touch tests/features/knowledge_graph/__init__.py
touch tests/features/knowledge_graph/domain/__init__.py
```

**Phải tạo đủ cả chuỗi, không chỉ file trong cùng.** `tests/__init__.py` đã tồn tại nhưng `tests/features/__init__.py` và `tests/features/knowledge_graph/__init__.py` thì chưa. Ở chế độ import mặc định (`prepend`) của pytest, việc dò package đi ngược lên từ file test dừng ở thư mục đầu tiên **không** có `__init__.py` — nên `.../tests/features/knowledge_graph/domain` bị prepend vào `sys.path` thay vì thư mục gốc của service, và `import src...` fail với `ModuleNotFoundError: No module named 'src'`. Một lỗi collection làm **cả suite** đỏ, không chỉ file mới.

Sau bước này, mọi task sau chỉ cần tạo `__init__.py` cho thư mục con mới của mình.

Lưu ý: `chat-service` đã có đủ chuỗi này, nên vấn đề chỉ xảy ra ở `ingest-service`.

- [ ] **Step 2: Xác nhận pytest thu thập được test bằng đúng lệnh chuẩn**

Run: `uv run pytest -m "not integration" -v`
Expected: PASS (test hiện có `test_app_boot.py`), **không** có `ModuleNotFoundError`.

Dùng đúng `uv run pytest`. Không thay bằng `python -m pytest` hay `.venv/bin/python -m pytest`: hai lệnh đó tự thêm `cwd` vào `sys.path[0]` nên che mất đúng lỗi mà bước này đang kiểm.

- [ ] **Step 3: Viết test thất bại cho `IngestionResult`**

Tạo `tests/features/knowledge_graph/domain/test_ingestion_result.py`:

```python
from src.features.knowledge_graph.domain.entities.ingestion_result import IngestionResult


def test_ingestion_result_holds_counts_and_source_path():
    result = IngestionResult(
        source_path="/tmp/docs",
        nodes_count=12,
        edges_count=7,
        failed_chunks=0,
    )

    assert result.source_path == "/tmp/docs"
    assert result.nodes_count == 12
    assert result.edges_count == 7
    assert result.failed_chunks == 0


def test_ingestion_result_surfaces_failed_chunks_so_partial_failure_is_never_silent():
    result = IngestionResult(
        source_path="/tmp/docs",
        nodes_count=3,
        edges_count=1,
        failed_chunks=5,
    )

    assert result.failed_chunks == 5
```

- [ ] **Step 4: Chạy test để xác nhận FAIL**

Run: `uv run pytest tests/features/knowledge_graph/domain/test_ingestion_result.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src...ingestion_result'`

- [ ] **Step 5: Tạo `IngestionResult`**

Tạo `src/features/knowledge_graph/domain/entities/ingestion_result.py`:

```python
"""Entity mô tả kết quả một lượt nạp tài liệu."""
from dataclasses import dataclass


@dataclass
class IngestionResult:
    """Kết quả một lượt nạp tài liệu vào Knowledge Graph.

    Attributes:
        source_path (str): Đường dẫn file hoặc thư mục đã xử lý.
        nodes_count (int): Số node đã nạp vào graph database.
        edges_count (int): Số edge đã nạp vào graph database.
        failed_chunks (int): Số chunk bóc tách thất bại. Lớn hơn 0 nghĩa là
            kết quả chỉ thành công một phần — người gọi phải thấy con số này.
    """
    source_path: str
    nodes_count: int
    edges_count: int
    failed_chunks: int
```

- [ ] **Step 6: Chạy test để xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/domain/test_ingestion_result.py -v`
Expected: PASS — 2 passed

- [ ] **Step 7: Thay nội dung `domain/exceptions.py`**

Ghi đè `src/features/knowledge_graph/domain/exceptions.py` bằng:

```python
"""Typed domain exceptions cho Knowledge Graph feature (ingest-service)."""


class DocumentIngestionError(Exception):
    """Raise khi luồng nạp tài liệu thất bại ở mức tổng thể."""

    def __init__(self, message: str) -> None:
        """Khởi tạo exception.

        Args:
            message (str): Mô tả nguyên nhân thất bại.
        """
        super().__init__(f"Lỗi nạp tài liệu: {message}")
        self.message = message


class GraphExtractionError(Exception):
    """Raise khi LLM không bóc tách được đồ thị từ văn bản."""

    def __init__(self, message: str) -> None:
        """Khởi tạo exception.

        Args:
            message (str): Mô tả nguyên nhân thất bại.
        """
        super().__init__(f"Lỗi bóc tách đồ thị: {message}")
        self.message = message


class GraphRepositoryNotConnectedError(Exception):
    """Raise khi không kết nối được tới graph database."""

    def __init__(self, message: str) -> None:
        """Khởi tạo exception.

        Args:
            message (str): Mô tả nguyên nhân không kết nối được.
        """
        super().__init__(f"Không kết nối được graph database: {message}")
        self.message = message
```

`GraphQueryError` bị xoá — nó là copy-paste chết, `grep -rn "GraphQueryError" src tests` trước đó trả về đúng một dòng là chính định nghĩa của nó (#13).

- [ ] **Step 8: Xác nhận không còn ai tham chiếu `GraphQueryError`**

Run: `grep -rn "GraphQueryError" src tests scripts`
Expected: không có output (exit code 1)

- [ ] **Step 9: Tạo `IChunkExtractor`**

Tạo `src/features/knowledge_graph/domain/interfaces/chunk_extractor.py`:

```python
"""Interface chuẩn cho dịch vụ bóc tách đồ thị từ một đoạn văn bản."""
import abc

from src.features.knowledge_graph.domain.entities.graph_entity import (
    DocumentChunk,
    KnowledgeGraphEntity,
)


class IChunkExtractor(abc.ABC):
    """Quy định chuẩn bóc tách node và edge từ MỘT chunk văn bản."""

    @abc.abstractmethod
    async def extract(self, chunk: DocumentChunk) -> KnowledgeGraphEntity:
        """Bóc tách node và edge từ một chunk.

        Args:
            chunk (DocumentChunk): Đoạn văn bản kèm metadata cần xử lý.

        Raises:
            GraphExtractionError: Khi LLM thất bại hoặc trả về dữ liệu không dùng được.

        Returns:
            KnowledgeGraphEntity: Node và edge tìm thấy trong chunk.
        """
        ...
```

- [ ] **Step 10: Chạy toàn bộ test để chắc chưa hỏng gì**

Run: `uv run pytest -m "not integration" -v`
Expected: PASS — test cũ (`test_app_boot.py`) vẫn xanh, cộng 2 test mới

- [ ] **Step 11: Commit**

```bash
git add src/features/knowledge_graph/domain tests/features/knowledge_graph/domain
git commit -m "feat(ingest): add IngestionResult, IChunkExtractor, typed extraction exceptions

Drops dead GraphQueryError (copy-paste, never referenced).
Prepares typed cross-layer contract replacing raw dict."
```

---

### Task 2: `GeminiChunkExtractor` — hết thất bại im lặng

Sửa **bug #5** và #4 (một nửa: bỏ concrete type khỏi vai interface).

**Files:**
- Create: `src/features/knowledge_graph/ai/providers/gemini_chunk_extractor.py`
- **KHÔNG** xoá `src/features/knowledge_graph/ai/providers/llm_extractor.py` ở task này — xem Step 6. Việc xoá thuộc Task 5.
- Test: `tests/features/knowledge_graph/ai/providers/test_gemini_chunk_extractor.py`
- Create: `tests/features/knowledge_graph/ai/__init__.py`, `tests/features/knowledge_graph/ai/providers/__init__.py`

**Interfaces:**
- Consumes: `IChunkExtractor`, `GraphExtractionError` (Task 1); `DocumentChunk`, `KnowledgeGraphEntity`, `NodeEntity`, `EdgeEntity` từ `graph_entity.py`; `EXTRACTOR_SYSTEM_PROMPT`, `EXTRACTOR_HUMAN_PROMPT` từ `ai/providers/prompts.py` (giữ nguyên).
- Produces: `GeminiChunkExtractor(model_name: str | None = None)` implements `IChunkExtractor`. Pydantic schema `PydanticNode` / `PydanticEdge` / `PydanticGraph` giữ nguyên tên và field.

- [ ] **Step 1: Tạo package test còn thiếu**

```bash
mkdir -p tests/features/knowledge_graph/ai/providers
touch tests/features/knowledge_graph/ai/__init__.py
touch tests/features/knowledge_graph/ai/providers/__init__.py
```

- [ ] **Step 2: Viết test thất bại**

Tạo `tests/features/knowledge_graph/ai/providers/test_gemini_chunk_extractor.py`:

```python
import pytest

from src.features.knowledge_graph.ai.providers.gemini_chunk_extractor import (
    GeminiChunkExtractor,
    PydanticEdge,
    PydanticGraph,
    PydanticNode,
)
from src.features.knowledge_graph.domain.entities.graph_entity import DocumentChunk
from src.features.knowledge_graph.domain.exceptions import GraphExtractionError


class FakeChain:
    """Thay thế `prompt | structured_llm` — trả kết quả hoặc nổ lỗi theo ý test."""

    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.received_inputs = []

    async def ainvoke(self, payload):
        self.received_inputs.append(payload)
        if self.error is not None:
            raise self.error
        return self.result


def _extractor_with_chain(chain) -> GeminiChunkExtractor:
    """Dựng extractor mà không gọi init_chat_model (không cần API key)."""
    extractor = GeminiChunkExtractor.__new__(GeminiChunkExtractor)
    extractor.chain = chain
    return extractor


async def test_extract_maps_pydantic_graph_to_domain_entities():
    chain = FakeChain(result=PydanticGraph(
        nodes=[PydanticNode(id="Kubeflow", type="Technology", description="Nền tảng MLOps")],
        edges=[PydanticEdge(
            source_id="Kubeflow",
            target_id="Kubernetes",
            relation="BUILT_ON",
            description="Chạy trên",
        )],
    ))
    extractor = _extractor_with_chain(chain)

    graph = await extractor.extract(DocumentChunk(content="Kubeflow chạy trên Kubernetes."))

    assert [n.id for n in graph.nodes] == ["Kubeflow"]
    assert graph.nodes[0].type == "Technology"
    assert graph.nodes[0].properties == {"description": "Nền tảng MLOps"}
    assert graph.edges[0].source_id == "Kubeflow"
    assert graph.edges[0].target_id == "Kubernetes"
    assert graph.edges[0].type == "BUILT_ON"
    assert chain.received_inputs == [{"text": "Kubeflow chạy trên Kubernetes."}]


async def test_extract_raises_instead_of_returning_empty_graph_when_llm_fails():
    """Regression #5: trả graph rỗng khi LLM lỗi khiến ingest báo thành công
    với 0 node — thất bại im lặng. Phải raise."""
    chain = FakeChain(error=RuntimeError("429 quota exceeded"))
    extractor = _extractor_with_chain(chain)

    with pytest.raises(GraphExtractionError) as exc_info:
        await extractor.extract(DocumentChunk(content="bất kỳ"))

    assert "429 quota exceeded" in str(exc_info.value)


async def test_extract_returns_empty_graph_when_llm_genuinely_finds_nothing():
    """Chunk không có thực thể nào là kết quả hợp lệ — khác hoàn toàn với lỗi."""
    chain = FakeChain(result=PydanticGraph(nodes=[], edges=[]))
    extractor = _extractor_with_chain(chain)

    graph = await extractor.extract(DocumentChunk(content="..."))

    assert graph.nodes == []
    assert graph.edges == []
```

- [ ] **Step 3: Chạy test để xác nhận FAIL**

Run: `uv run pytest tests/features/knowledge_graph/ai/providers/test_gemini_chunk_extractor.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src...gemini_chunk_extractor'`

- [ ] **Step 4: Tạo `gemini_chunk_extractor.py`**

Tạo `src/features/knowledge_graph/ai/providers/gemini_chunk_extractor.py`:

```python
"""Bóc tách Knowledge Graph từ văn bản bằng Gemini + LangChain structured output."""
from typing import List, Optional

from langchain.chat_models import init_chat_model
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from src.core.config import settings
from src.core.logging import logger
from src.features.knowledge_graph.ai.providers.prompts import (
    EXTRACTOR_HUMAN_PROMPT,
    EXTRACTOR_SYSTEM_PROMPT,
)
from src.features.knowledge_graph.domain.entities.graph_entity import (
    DocumentChunk,
    EdgeEntity,
    KnowledgeGraphEntity,
    NodeEntity,
)
from src.features.knowledge_graph.domain.exceptions import GraphExtractionError
from src.features.knowledge_graph.domain.interfaces.chunk_extractor import IChunkExtractor


class PydanticNode(BaseModel):
    """Schema node để ép LLM trả về JSON đúng cấu trúc."""
    id: str = Field(description="Tên thực thể, VD: Kubeflow, Model Serving")
    type: str = Field(description="Loại thực thể, VD: Technology, Concept, Process, Metric")
    description: str = Field(default="", description="Mô tả ngắn thực thể trong bối cảnh văn bản")


class PydanticEdge(BaseModel):
    """Schema edge để ép LLM trả về JSON đúng cấu trúc."""
    source_id: str = Field(description="ID thực thể nguồn (khớp với node.id)")
    target_id: str = Field(description="ID thực thể đích (khớp với node.id)")
    relation: str = Field(description="Quan hệ dạng SNAKE_CASE, VD: BUILT_ON, DEPLOYS, USES")
    description: str = Field(default="", description="Mô tả mối quan hệ")


class PydanticGraph(BaseModel):
    """Schema tổng để ép LLM trả về danh sách node và edge."""
    nodes: List[PydanticNode] = Field(default_factory=list, description="Các thực thể tìm thấy")
    edges: List[PydanticEdge] = Field(default_factory=list, description="Các mối quan hệ")


class GeminiChunkExtractor(IChunkExtractor):
    """Hiện thực IChunkExtractor bằng Gemini qua LangChain structured output."""

    def __init__(self, model_name: Optional[str] = None) -> None:
        """Khởi tạo chain prompt → LLM có structured output.

        Args:
            model_name (Optional[str]): Tên model. Mặc định lấy `settings.LLM_MODEL`.
        """
        llm = init_chat_model(model_name or settings.LLM_MODEL, temperature=0.0)
        prompt = ChatPromptTemplate.from_messages([
            ("system", EXTRACTOR_SYSTEM_PROMPT),
            ("human", EXTRACTOR_HUMAN_PROMPT),
        ])
        self.chain = prompt | llm.with_structured_output(PydanticGraph)

    async def extract(self, chunk: DocumentChunk) -> KnowledgeGraphEntity:
        """Bóc tách node và edge từ một chunk.

        Args:
            chunk (DocumentChunk): Đoạn văn bản kèm metadata.

        Raises:
            GraphExtractionError: Khi LLM thất bại. KHÔNG bao giờ trả graph rỗng
                để che lỗi — chunk rỗng thật và chunk lỗi phải phân biệt được.

        Returns:
            KnowledgeGraphEntity: Node và edge tìm thấy.
        """
        try:
            result = await self.chain.ainvoke({"text": chunk.content})
            # `with_structured_output` có thể trả `None` khi model không phát ra
            # tool call nào. Nếu để nguyên, `result.nodes` phía dưới nổ
            # `AttributeError` thô — đúng loại exception mà chuẩn kiến trúc cấm,
            # và trái với hợp đồng `Raises: GraphExtractionError` của method này.
            if result is None:
                raise GraphExtractionError("LLM không trả về structured output nào")

            # Việc map phải nằm TRONG `try`: mọi lỗi hình dạng dữ liệu từ LLM đều
            # phải thoát ra dưới dạng GraphExtractionError, không phải lỗi thô.
            nodes = [
                NodeEntity(id=n.id, type=n.type, properties={"description": n.description})
                for n in result.nodes
            ]
            edges = [
                EdgeEntity(
                    source_id=e.source_id,
                    target_id=e.target_id,
                    type=e.relation,
                    properties={"description": e.description},
                )
                for e in result.edges
            ]
        except GraphExtractionError:
            raise
        except Exception as e:
            logger.error(f"[GeminiChunkExtractor] Lỗi khi bóc tách chunk: {e}")
            raise GraphExtractionError(str(e)) from e

        return KnowledgeGraphEntity(nodes=nodes, edges=edges)
```

- [ ] **Step 5: Chạy test để xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/ai/providers/test_gemini_chunk_extractor.py -v`
Expected: PASS — 3 passed

- [ ] **Step 6: KHÔNG xoá `llm_extractor.py` ở task này**

`nodes.py`, `langgraph_ingestion_service.py` và `di_container.py` vẫn đang import `GeminiGraphExtractor` từ file cũ. Xoá bây giờ làm vỡ import và `test_app_boot.py` đỏ suốt Task 2–4, vi phạm Global Constraint "test xanh mỗi bước". File cũ được xoá ở **Task 5**, sau khi người import cuối cùng đã chuyển sang tên mới.

Hai file cùng tồn tại tạm thời trong Task 2–4. Đó là chủ ý.

- [ ] **Step 7: Xác nhận ai còn dùng tên cũ**

Run: `grep -rln "GeminiGraphExtractor\|llm_extractor" src scripts`
Expected: 4 file — `ai/providers/llm_extractor.py` (chính nó), `ai/agents/langgraph/nodes.py` (sửa ở Task 4), `ai/providers/langgraph_ingestion_service.py` và `presentation/di_container.py` (sửa ở Task 5, nơi file cũ bị xoá).

- [ ] **Step 8: Chạy toàn bộ test — phải xanh, kể cả `test_app_boot.py`**

Run: `uv run pytest -m "not integration" -v`
Expected: PASS. Vì `llm_extractor.py` vẫn còn nên không có import nào vỡ.

- [ ] **Step 9: Commit**

```bash
git add -A src/features/knowledge_graph/ai/providers tests/features/knowledge_graph/ai
git commit -m "fix(ingest): raise GraphExtractionError instead of returning empty graph

Bug #5: swallowing every exception and returning an empty
KnowledgeGraphEntity made ingestion report status=saved with
nodes_count=0 on LLM failure — a silent failure.

Adds gemini_chunk_extractor.py implementing the new IChunkExtractor
interface (extract now takes a DocumentChunk). The old llm_extractor.py
stays until Task 5 removes its last importer, so no step leaves the repo
with broken imports."
```

---

### Task 3: `Neo4jGraphRepository` — lazy init, typed exception, mapper, bỏ method dư

Sửa **bug #8**, #12 (mapper), #15 (method dư), và **bug #19** (Cypher label injection — phát hiện trong lúc viết plan, xem Step 4).

**Files:**
- Modify: `src/features/knowledge_graph/domain/exceptions.py` (thêm `InvalidGraphLabelError`)
- Create: `src/features/knowledge_graph/infrastructure/mappers/__init__.py`
- Create: `src/features/knowledge_graph/infrastructure/mappers/neo4j_graph_mapper.py`
- Modify: `src/features/knowledge_graph/infrastructure/repositories/neo4j_repository.py` (viết lại toàn bộ)
- Modify: `src/features/knowledge_graph/domain/interfaces/graph_repository.py` (bỏ `execute_query`)
- Test: `tests/features/knowledge_graph/infrastructure/mappers/test_neo4j_graph_mapper.py`
- Create: `tests/features/knowledge_graph/infrastructure/__init__.py`, `tests/features/knowledge_graph/infrastructure/mappers/__init__.py`

**Interfaces:**
- Consumes: `KnowledgeGraphEntity`, `NodeEntity`, `EdgeEntity`; `GraphRepositoryNotConnectedError` (Task 1).
- Produces:
  - `Neo4jGraphMapper.node_statements(graph: KnowledgeGraphEntity) -> List[Tuple[str, dict]]`
  - `Neo4jGraphMapper.edge_statements(graph: KnowledgeGraphEntity) -> List[Tuple[str, dict]]`
  - `Neo4jGraphMapper.sanitize_label(raw: str) -> str`
  - `IGraphRepository.save_graph(graph: KnowledgeGraphEntity) -> None` — **method duy nhất còn lại**
  - `Neo4jGraphRepository()` — constructor không làm I/O

- [ ] **Step 1: Tạo package còn thiếu**

```bash
mkdir -p src/features/knowledge_graph/infrastructure/mappers
touch src/features/knowledge_graph/infrastructure/mappers/__init__.py
mkdir -p tests/features/knowledge_graph/infrastructure/mappers
touch tests/features/knowledge_graph/infrastructure/__init__.py
touch tests/features/knowledge_graph/infrastructure/mappers/__init__.py
```

- [ ] **Step 2: Thêm `InvalidGraphLabelError` vào `domain/exceptions.py`**

Thêm vào cuối file (giữ nguyên ba exception Task 1 đã tạo):

```python
class InvalidGraphLabelError(Exception):
    """Raise khi label hoặc relation type không còn ký tự hợp lệ sau khi chuẩn hoá."""

    def __init__(self, raw_label: str) -> None:
        """Khởi tạo exception.

        Args:
            raw_label (str): Giá trị thô do LLM sinh ra, không chuẩn hoá được.
        """
        super().__init__(f"Label không hợp lệ sau khi chuẩn hoá: {raw_label!r}")
        self.raw_label = raw_label
```

Lý do cần exception riêng thay vì `ValueError`: Global Constraint của plan này cấm exception thô, và đó chính là quy tắc refactor đang thực thi (finding #8). Một mapper raise `ValueError` sẽ là vi phạm ngay trong bản sửa vi phạm.

- [ ] **Step 3: Viết test thất bại cho mapper**

Tạo `tests/features/knowledge_graph/infrastructure/mappers/test_neo4j_graph_mapper.py`:

```python
import pytest

from src.features.knowledge_graph.domain.entities.graph_entity import (
    EdgeEntity,
    KnowledgeGraphEntity,
    NodeEntity,
)
from src.features.knowledge_graph.domain.exceptions import InvalidGraphLabelError
from src.features.knowledge_graph.infrastructure.mappers.neo4j_graph_mapper import (
    Neo4jGraphMapper,
)


def test_node_statements_produce_merge_cypher_with_parameterised_id_and_properties():
    graph = KnowledgeGraphEntity(
        nodes=[NodeEntity(id="Kubeflow", type="Technology", properties={"description": "MLOps"})],
        edges=[],
    )

    statements = Neo4jGraphMapper.node_statements(graph)

    assert len(statements) == 1
    cypher, params = statements[0]
    assert "MERGE (n:`Technology` {id: $id})" in cypher
    assert "SET n += $properties" in cypher
    assert params == {"id": "Kubeflow", "properties": {"description": "MLOps"}}


def test_edge_statements_produce_merge_cypher_with_parameterised_endpoints():
    graph = KnowledgeGraphEntity(
        nodes=[],
        edges=[EdgeEntity(
            source_id="Kubeflow",
            target_id="Kubernetes",
            type="BUILT_ON",
            properties={"description": "chạy trên"},
        )],
    )

    statements = Neo4jGraphMapper.edge_statements(graph)

    assert len(statements) == 1
    cypher, params = statements[0]
    assert "MERGE (source)-[r:`BUILT_ON`]->(target)" in cypher
    assert params == {
        "source_id": "Kubeflow",
        "target_id": "Kubernetes",
        "properties": {"description": "chạy trên"},
    }


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Technology", "Technology"),
        ("Model Serving", "Model_Serving"),
        ("Tech-Stack", "Tech_Stack"),
        ("Tech`) DETACH DELETE (n", "Tech_DETACH_DELETE_n"),
        ("Người dùng", "Người_dùng"),
        ("Kiến trúc dữ liệu", "Kiến_trúc_dữ_liệu"),
    ],
)
def test_sanitize_label_strips_everything_that_could_break_out_of_backticks(raw, expected):
    """Bug #19: node.type do LLM sinh ra và được nội suy thẳng vào label Cypher.
    Một backtick trong đó thoát khỏi dấu nháy và cho phép chèn Cypher tuỳ ý."""
    assert Neo4jGraphMapper.sanitize_label(raw) == expected


def test_sanitize_label_keeps_diacritics_so_distinct_vietnamese_types_do_not_collide():
    """Whitelist ASCII biến cả "Kiến trúc" và "Kiên trúc" thành "Ki_n_tr_c", gộp
    hai loại thực thể khác nhau vào cùng một label. Tài liệu nguồn là tiếng Việt
    nên đây là lỗi dữ liệu thật, không phải chuyện thẩm mỹ."""
    assert Neo4jGraphMapper.sanitize_label("Kiến trúc") != Neo4jGraphMapper.sanitize_label("Kiên trúc")


def test_sanitize_label_still_strips_backtick_even_though_it_keeps_unicode():
    """Nới whitelist sang Unicode không được làm giảm an toàn: backtick không phải
    word character nên vẫn bị loại."""
    assert "`" not in Neo4jGraphMapper.sanitize_label("Tech`Injection")


def test_sanitize_label_rejects_value_that_becomes_empty():
    """Phải là typed domain exception, không phải `ValueError` thô — đó là
    chính quy tắc mà refactor này đang thực thi."""
    with pytest.raises(InvalidGraphLabelError):
        Neo4jGraphMapper.sanitize_label("```")


def test_edge_statements_use_sanitized_relation():
    """Nhánh edge phải được bảo vệ y như nhánh node — cùng payload thoát backtick."""
    graph = KnowledgeGraphEntity(
        nodes=[],
        edges=[EdgeEntity(
            source_id="A", target_id="B",
            type="REL`]->(x) DETACH DELETE (n)-[:Y", properties={},
        )],
    )

    cypher, _ = Neo4jGraphMapper.edge_statements(graph)[0]

    assert "DETACH DELETE (n)" not in cypher
    assert cypher.count("`") == 2


def test_node_statements_use_sanitized_label():
    graph = KnowledgeGraphEntity(
        nodes=[NodeEntity(id="X", type="Tech`) DETACH DELETE (n", properties={})],
        edges=[],
    )

    cypher, _ = Neo4jGraphMapper.node_statements(graph)[0]

    assert "`Tech_DETACH_DELETE_n`" in cypher
    assert "DETACH DELETE (n" not in cypher
```

- [ ] **Step 4: Chạy test để xác nhận FAIL**

Run: `uv run pytest tests/features/knowledge_graph/infrastructure/mappers/ -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src...neo4j_graph_mapper'`

- [ ] **Step 5: Tạo mapper**

Tạo `src/features/knowledge_graph/infrastructure/mappers/neo4j_graph_mapper.py`:

```python
"""Mapper chuyển KnowledgeGraphEntity thành câu lệnh Cypher và tham số.

Tách hoàn toàn hình dạng câu lệnh Cypher khỏi Repository, và khỏi Domain Entity.
"""
import re
from typing import Any, Dict, List, Tuple

from src.features.knowledge_graph.domain.entities.graph_entity import KnowledgeGraphEntity
from src.features.knowledge_graph.domain.exceptions import InvalidGraphLabelError

_NODE_MERGE = """
MERGE (n:`{label}` {{id: $id}})
SET n += $properties
"""

_EDGE_MERGE = """
MATCH (source {{id: $source_id}})
MATCH (target {{id: $target_id}})
MERGE (source)-[r:`{relation}`]->(target)
SET r += $properties
"""

# Label và relation type KHÔNG thể truyền qua tham số Cypher — Neo4j chỉ nhận
# tham số cho giá trị, không cho định danh. Chúng buộc phải nội suy vào chuỗi.
# Vì `node.type` / `edge.type` do LLM sinh ra, một ký tự backtick trong đó sẽ
# thoát khỏi cặp nháy `` và cho phép chèn Cypher tuỳ ý (bug #19). Whitelist
# ký tự là biện pháp duy nhất đúng ở đây.
#
# Dùng `\w` (Unicode-aware, mặc định của Python 3) thay vì `A-Za-z0-9_`:
# backtick KHÔNG phải word character nên vẫn bị loại — mức an toàn y hệt — trong
# khi chữ có dấu được giữ nguyên. Điều này quan trọng vì tài liệu nguồn là tiếng
# Việt: với whitelist ASCII, "Kiến trúc" và "Kiên trúc" đều thành "Ki_n_tr_c",
# tức hai loại thực thể khác nhau bị gộp vào cùng một label trong graph.
_UNSAFE_LABEL_CHARS = re.compile(r"[^\w]")


class Neo4jGraphMapper:
    """Chuyển đổi giữa Domain Entity và câu lệnh Cypher."""

    @staticmethod
    def sanitize_label(raw: str) -> str:
        """Chuẩn hoá label/relation về tập ký tự an toàn cho Cypher.

        Args:
            raw (str): Giá trị thô do LLM sinh ra.

        Raises:
            InvalidGraphLabelError: Nếu sau khi lọc không còn ký tự nào dùng được.

        Returns:
            str: Chuỗi chỉ gồm chữ, số và dấu gạch dưới.
        """
        cleaned = _UNSAFE_LABEL_CHARS.sub("_", raw).strip("_")
        cleaned = re.sub(r"_{2,}", "_", cleaned)
        if not cleaned:
            raise InvalidGraphLabelError(raw)
        return cleaned

    @staticmethod
    def node_statements(graph: KnowledgeGraphEntity) -> List[Tuple[str, Dict[str, Any]]]:
        """Sinh danh sách (cypher, params) để MERGE toàn bộ node.

        Args:
            graph (KnowledgeGraphEntity): Đồ thị cần lưu.

        Raises:
            InvalidGraphLabelError: Nếu `node.type` không chuẩn hoá được.

        Returns:
            List[Tuple[str, Dict[str, Any]]]: Cặp câu lệnh và tham số cho từng node.
        """
        return [
            (
                _NODE_MERGE.format(label=Neo4jGraphMapper.sanitize_label(node.type)),
                {"id": node.id, "properties": node.properties},
            )
            for node in graph.nodes
        ]

    @staticmethod
    def edge_statements(graph: KnowledgeGraphEntity) -> List[Tuple[str, Dict[str, Any]]]:
        """Sinh danh sách (cypher, params) để MERGE toàn bộ edge.

        Args:
            graph (KnowledgeGraphEntity): Đồ thị cần lưu.

        Raises:
            InvalidGraphLabelError: Nếu `edge.type` không chuẩn hoá được.

        Returns:
            List[Tuple[str, Dict[str, Any]]]: Cặp câu lệnh và tham số cho từng edge.
        """
        return [
            (
                _EDGE_MERGE.format(relation=Neo4jGraphMapper.sanitize_label(edge.type)),
                {
                    "source_id": edge.source_id,
                    "target_id": edge.target_id,
                    "properties": edge.properties,
                },
            )
            for edge in graph.edges
        ]
```

- [ ] **Step 6: Chạy test để xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/infrastructure/mappers/ -v`
Expected: PASS — 9 passed

- [ ] **Step 7: Bỏ `execute_query` khỏi interface (#15)**

Ghi đè `src/features/knowledge_graph/domain/interfaces/graph_repository.py`:

```python
"""Interface chuẩn cho Repository giao tiếp với cơ sở dữ liệu đồ thị."""
import abc

from src.features.knowledge_graph.domain.entities.graph_entity import KnowledgeGraphEntity


class IGraphRepository(abc.ABC):
    """Quy định chuẩn lưu Knowledge Graph xuống graph database."""

    @abc.abstractmethod
    async def save_graph(self, graph: KnowledgeGraphEntity) -> None:
        """Lưu đồ thị xuống DB, MERGE node và edge để tránh trùng lặp.

        Args:
            graph (KnowledgeGraphEntity): Node và edge cần lưu.

        Raises:
            GraphRepositoryNotConnectedError: Khi không kết nối được database.
            InvalidGraphLabelError: Khi label hoặc relation type không chuẩn hoá được.
        """
        ...
```

`execute_query` bị bỏ: `grep -rn "execute_query" src scripts` trước đó cho thấy không có ai gọi ngoài chính impl — method dư vi phạm ISP.

- [ ] **Step 8: Viết lại `Neo4jGraphRepository`**

Ghi đè `src/features/knowledge_graph/infrastructure/repositories/neo4j_repository.py`:

```python
"""Hiện thực IGraphRepository bằng gói langchain-neo4j."""
import asyncio
from typing import Optional

from langchain_neo4j import Neo4jGraph

from src.core.config import settings
from src.core.logging import logger
from src.features.knowledge_graph.domain.entities.graph_entity import KnowledgeGraphEntity
from src.features.knowledge_graph.domain.exceptions import GraphRepositoryNotConnectedError
from src.features.knowledge_graph.domain.interfaces.graph_repository import IGraphRepository
from src.features.knowledge_graph.infrastructure.mappers.neo4j_graph_mapper import (
    Neo4jGraphMapper,
)


class Neo4jGraphRepository(IGraphRepository):
    """Repository Neo4j với khởi tạo lazy.

    Constructor KHÔNG làm I/O: `Neo4jGraph` chỉ được dựng ở lần `save_graph`
    đầu tiên rồi cache lại. Nhờ vậy container vẫn khởi động được khi Neo4j chưa
    sẵn sàng, nhưng lỗi kết nối nổ ra đúng lúc và đúng loại
    (`GraphRepositoryNotConnectedError`) thay vì bị nuốt rồi lộ ra dưới dạng
    `.graph is None` ở một node LangGraph khác (bug #6, #8).
    """

    def __init__(self) -> None:
        """Lưu cấu hình, không kết nối."""
        self._graph: Optional[Neo4jGraph] = None

    def _connect(self) -> Neo4jGraph:
        """Dựng client Neo4j, cache lại nếu thành công.

        Raises:
            GraphRepositoryNotConnectedError: Khi không dựng được client.

        Returns:
            Neo4jGraph: Client đã kết nối.
        """
        if self._graph is None:
            try:
                self._graph = Neo4jGraph(
                    url=settings.NEO4J_URI,
                    username=settings.NEO4J_USERNAME,
                    password=settings.NEO4J_PASSWORD,
                )
                logger.info("[Neo4jRepository] Kết nối Neo4j thành công.")
            except Exception as e:
                raise GraphRepositoryNotConnectedError(str(e)) from e
        return self._graph

    async def save_graph(self, graph: KnowledgeGraphEntity) -> None:
        """MERGE toàn bộ node và edge vào Neo4j.

        Args:
            graph (KnowledgeGraphEntity): Node và edge cần lưu.

        Raises:
            GraphRepositoryNotConnectedError: Khi không kết nối được Neo4j.
            InvalidGraphLabelError: Khi label hoặc relation type không chuẩn hoá được.
        """
        client = await asyncio.to_thread(self._connect)

        statements = Neo4jGraphMapper.node_statements(graph) + Neo4jGraphMapper.edge_statements(graph)
        for cypher, params in statements:
            await asyncio.to_thread(client.query, cypher, params)

        logger.info(
            f"[Neo4jRepository] Đã MERGE {len(graph.nodes)} nodes "
            f"và {len(graph.edges)} edges vào Neo4j."
        )
```

Chú ý: `Neo4jGraph.query` là I/O **đồng bộ**. Bản cũ gọi trực tiếp trong `async def`, chặn event loop. Bọc `asyncio.to_thread` sửa luôn điều đó — cùng loại lỗi với #18 ở chat-service.

- [ ] **Step 9: Chạy toàn bộ test**

Run: `uv run pytest -m "not integration" -v`
Expected: PASS. Nếu `test_app_boot.py` fail do import `GeminiGraphExtractor` cũ thì đúng — Task 4 và 5 sửa. Ghi lại và tiếp tục.

- [ ] **Step 10: Commit**

```bash
git add -A src/features/knowledge_graph tests/features/knowledge_graph/infrastructure
git commit -m "fix(ingest): lazy Neo4j init, typed exception, extract mapper, sanitize labels

- #8: constructor no longer swallows connection errors or does I/O;
  raises GraphRepositoryNotConnectedError instead of RuntimeError.
- #12: Cypher construction moves to Neo4jGraphMapper.
- #15: drops unused IGraphRepository.execute_query (ISP).
- #19: node.type / edge.type come from the LLM and are interpolated into
  Cypher labels, which parameters cannot cover. A backtick escaped the
  quoting and allowed arbitrary Cypher. Now whitelist-sanitized.
- Wraps sync Neo4jGraph.query in asyncio.to_thread so it stops blocking
  the event loop."
```

---

### Task 4: LangGraph nodes, state, graph — interface hoá và đếm chunk lỗi

Sửa #4 (concrete type trong node), **bug #6** (getattr probe), và phần state của #5.

**Files:**
- Modify: `src/features/knowledge_graph/ai/agents/langgraph/state.py`
- Modify: `src/features/knowledge_graph/ai/agents/langgraph/nodes.py`
- Modify: `src/features/knowledge_graph/ai/agents/langgraph/graph.py`
- Test: `tests/features/knowledge_graph/ai/agents/langgraph/test_nodes.py`
- Test: `tests/features/knowledge_graph/ai/agents/langgraph/test_graph.py`
- Create: `tests/features/knowledge_graph/ai/agents/__init__.py`, `tests/features/knowledge_graph/ai/agents/langgraph/__init__.py`

**Interfaces:**
- Consumes: `IDocumentLoader`, `IChunkExtractor` (Task 1), `IGraphRepository` (Task 3), `GraphExtractionError` (Task 1).
- Produces:
  - `GraphExtractionState` với key: `source_path: str`, `chunks: List[DocumentChunk]`, `extracted_nodes: List[NodeEntity]`, `extracted_edges: List[EdgeEntity]`, `failed_chunks: int`, `status: str`
  - `load_and_split_node(state, loader: IDocumentLoader) -> Dict[str, Any]`
  - `extract_knowledge_node(state, extractor: IChunkExtractor) -> Dict[str, Any]`
  - `save_to_neo4j_node(state, repo: IGraphRepository) -> Dict[str, Any]`
  - `create_knowledge_graph_agent(loader, extractor, repo)` — signature không đổi

- [ ] **Step 1: Tạo package test**

```bash
mkdir -p tests/features/knowledge_graph/ai/agents/langgraph
touch tests/features/knowledge_graph/ai/agents/__init__.py
touch tests/features/knowledge_graph/ai/agents/langgraph/__init__.py
```

- [ ] **Step 2: Viết test thất bại cho nodes**

Tạo `tests/features/knowledge_graph/ai/agents/langgraph/test_nodes.py`:

```python
import pytest

from src.features.knowledge_graph.ai.agents.langgraph.nodes import (
    extract_knowledge_node,
    load_and_split_node,
    save_to_neo4j_node,
)
from src.features.knowledge_graph.domain.entities.graph_entity import (
    DocumentChunk,
    EdgeEntity,
    KnowledgeGraphEntity,
    NodeEntity,
)
from src.features.knowledge_graph.domain.exceptions import GraphExtractionError


class FakeLoader:
    def __init__(self, chunks):
        self.chunks = chunks
        self.received_paths = []

    async def load_and_split(self, source_path):
        self.received_paths.append(source_path)
        return self.chunks


class FakeExtractor:
    """Trả kết quả theo thứ tự; phần tử là Exception thì raise."""

    def __init__(self, results):
        self.results = list(results)
        self.call_count = 0

    async def extract(self, chunk):
        result = self.results[self.call_count]
        self.call_count += 1
        if isinstance(result, Exception):
            raise result
        return result


class FakeRepo:
    def __init__(self, error=None):
        self.error = error
        self.saved = []

    async def save_graph(self, graph):
        if self.error is not None:
            raise self.error
        self.saved.append(graph)


async def test_load_and_split_node_delegates_to_loader():
    chunks = [DocumentChunk(content="a"), DocumentChunk(content="b")]
    loader = FakeLoader(chunks)

    result = await load_and_split_node({"source_path": "/tmp/docs"}, loader=loader)

    assert result == {"chunks": chunks, "status": "chunked"}
    assert loader.received_paths == ["/tmp/docs"]


async def test_extract_knowledge_node_aggregates_nodes_and_edges_across_chunks():
    extractor = FakeExtractor([
        KnowledgeGraphEntity(nodes=[NodeEntity(id="A", type="T")], edges=[]),
        KnowledgeGraphEntity(
            nodes=[NodeEntity(id="B", type="T")],
            edges=[EdgeEntity(source_id="A", target_id="B", type="USES")],
        ),
    ])
    state = {"chunks": [DocumentChunk(content="x"), DocumentChunk(content="y")]}

    result = await extract_knowledge_node(state, extractor=extractor)

    assert [n.id for n in result["extracted_nodes"]] == ["A", "B"]
    assert [e.type for e in result["extracted_edges"]] == ["USES"]
    assert result["failed_chunks"] == 0
    assert result["status"] == "extracted"


async def test_extract_knowledge_node_counts_partial_failures_and_keeps_going():
    """Một chunk flaky không được làm mất cả batch, nhưng phải bị đếm."""
    extractor = FakeExtractor([
        KnowledgeGraphEntity(nodes=[NodeEntity(id="A", type="T")], edges=[]),
        GraphExtractionError("429 quota"),
        KnowledgeGraphEntity(nodes=[NodeEntity(id="C", type="T")], edges=[]),
    ])
    state = {"chunks": [DocumentChunk(content=str(i)) for i in range(3)]}

    result = await extract_knowledge_node(state, extractor=extractor)

    assert [n.id for n in result["extracted_nodes"]] == ["A", "C"]
    assert result["failed_chunks"] == 1


async def test_extract_knowledge_node_raises_when_every_chunk_fails():
    """Toàn bộ thất bại không được báo thành công với 0 node (bug #5)."""
    extractor = FakeExtractor([
        GraphExtractionError("boom"),
        GraphExtractionError("boom"),
    ])
    state = {"chunks": [DocumentChunk(content="x"), DocumentChunk(content="y")]}

    with pytest.raises(GraphExtractionError):
        await extract_knowledge_node(state, extractor=extractor)


async def test_extract_knowledge_node_handles_empty_chunk_list():
    extractor = FakeExtractor([])
    result = await extract_knowledge_node({"chunks": []}, extractor=extractor)

    assert result["extracted_nodes"] == []
    assert result["failed_chunks"] == 0


async def test_save_to_neo4j_node_passes_aggregated_graph_to_repo():
    repo = FakeRepo()
    state = {
        "extracted_nodes": [NodeEntity(id="A", type="T")],
        "extracted_edges": [EdgeEntity(source_id="A", target_id="B", type="USES")],
    }

    result = await save_to_neo4j_node(state, repo=repo)

    assert result == {"status": "saved"}
    assert len(repo.saved) == 1
    assert [n.id for n in repo.saved[0].nodes] == ["A"]


async def test_save_to_neo4j_node_lets_repository_errors_propagate():
    """Bug #6: bản cũ dò `getattr(repo, "graph", True) is None` để đoán xem
    repo có kết nối chưa — sentinel True khiến check luôn pass với impl khác,
    và node không được biết nội tại của implementation."""
    from src.features.knowledge_graph.domain.exceptions import (
        GraphRepositoryNotConnectedError,
    )

    repo = FakeRepo(error=GraphRepositoryNotConnectedError("neo4j down"))
    state = {"extracted_nodes": [], "extracted_edges": []}

    with pytest.raises(GraphRepositoryNotConnectedError):
        await save_to_neo4j_node(state, repo=repo)
```

- [ ] **Step 3: Chạy test để xác nhận FAIL**

Run: `uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/test_nodes.py -v`
Expected: FAIL — `test_save_to_neo4j_node_lets_repository_errors_propagate` fail vì `getattr` probe trả `status: skipped_neo4j` thay vì raise; `failed_chunks` không có trong output của `extract_knowledge_node`.

- [ ] **Step 4: Cập nhật `state.py`**

Ghi đè `src/features/knowledge_graph/ai/agents/langgraph/state.py`:

```python
"""Trạng thái của luồng trích xuất Knowledge Graph trong LangGraph."""
from typing import List, TypedDict

from src.features.knowledge_graph.domain.entities.graph_entity import (
    DocumentChunk,
    EdgeEntity,
    NodeEntity,
)


class GraphExtractionState(TypedDict):
    """State cho luồng load → extract → save.

    Attributes:
        source_path (str): Đường dẫn tài liệu đầu vào.
        chunks (List[DocumentChunk]): Các đoạn văn bản sau khi băm.
        extracted_nodes (List[NodeEntity]): Node bóc tách được.
        extracted_edges (List[EdgeEntity]): Edge bóc tách được.
        failed_chunks (int): Số chunk bóc tách thất bại.
        status (str): Trạng thái hiện tại của luồng.
    """
    source_path: str
    chunks: List[DocumentChunk]
    extracted_nodes: List[NodeEntity]
    extracted_edges: List[EdgeEntity]
    failed_chunks: int
    status: str
```

Bỏ `Annotated[..., operator.add]`: reducer chỉ có nghĩa khi nhiều node ghi song song vào cùng key. Luồng này tuyến tính (`START → load_and_split → extract_knowledge → save_to_neo4j → END`) nên reducer đang vô dụng — dấu vết của một ý định fan-out chưa làm. Fan-out nằm ngoài phạm vi (mục 10 của spec).

- [ ] **Step 5: Ghi đè `nodes.py`**

```python
"""Các node của LangGraph workflow trích xuất Knowledge Graph.

Mọi dependency đi qua interface ở `domain/interfaces/` — node không bao giờ
biết implementation cụ thể nào đứng sau.
"""
from typing import Any, Dict

from src.core.logging import logger
from src.features.knowledge_graph.ai.agents.langgraph.state import GraphExtractionState
from src.features.knowledge_graph.domain.entities.graph_entity import KnowledgeGraphEntity
from src.features.knowledge_graph.domain.exceptions import GraphExtractionError
from src.features.knowledge_graph.domain.interfaces.chunk_extractor import IChunkExtractor
from src.features.knowledge_graph.domain.interfaces.document_loader import IDocumentLoader
from src.features.knowledge_graph.domain.interfaces.graph_repository import IGraphRepository


async def load_and_split_node(
    state: GraphExtractionState, loader: IDocumentLoader
) -> Dict[str, Any]:
    """Node 1: Đọc tài liệu từ `source_path` và băm thành các chunk.

    Args:
        state (GraphExtractionState): State hiện tại, cần `source_path`.
        loader (IDocumentLoader): Interface tải và băm tài liệu.

    Returns:
        Dict[str, Any]: Cập nhật `chunks` và `status`.
    """
    source_path = state["source_path"]
    logger.info(f"[Node load_and_split] Đọc dữ liệu từ: {source_path}")
    chunks = await loader.load_and_split(source_path)
    return {"chunks": chunks, "status": "chunked"}


async def extract_knowledge_node(
    state: GraphExtractionState, extractor: IChunkExtractor
) -> Dict[str, Any]:
    """Node 2: Bóc tách đồ thị từ từng chunk, gộp kết quả và đếm chunk lỗi.

    Một chunk lỗi không làm mất cả batch — nhưng số chunk lỗi được đếm và đẩy
    lên tới response, nên thất bại một phần không bao giờ im lặng. Chỉ khi
    TOÀN BỘ chunk đều lỗi thì mới coi là thất bại hoàn toàn.

    Args:
        state (GraphExtractionState): State hiện tại, cần `chunks`.
        extractor (IChunkExtractor): Interface bóc tách từng chunk.

    Raises:
        GraphExtractionError: Khi mọi chunk đều thất bại.

    Returns:
        Dict[str, Any]: Cập nhật `extracted_nodes`, `extracted_edges`,
            `failed_chunks`, `status`.
    """
    chunks = state.get("chunks", [])
    logger.info(f"[Node extract_knowledge] Bắt đầu bóc tách {len(chunks)} chunks...")

    all_nodes = []
    all_edges = []
    failed_chunks = 0
    last_error: str | None = None

    for index, chunk in enumerate(chunks):
        logger.info(f"[Node extract_knowledge] Chunk {index + 1}/{len(chunks)}")
        try:
            graph_entity = await extractor.extract(chunk)
        except GraphExtractionError as e:
            failed_chunks += 1
            # `e.message` chứ không `str(e)`: `str(e)` đã có tiền tố "Lỗi bóc tách
            # đồ thị: ", và thông điệp này lại bị bọc thêm hai lần nữa
            # (GraphExtractionError rồi DocumentIngestionError). Dùng `.message`
            # cho ra một chuỗi sạch thay vì tiền tố lặp ba lần.
            last_error = e.message
            logger.error(f"[Node extract_knowledge] Chunk {index + 1} thất bại: {e}")
            continue
        all_nodes.extend(graph_entity.nodes)
        all_edges.extend(graph_entity.edges)

    if chunks and failed_chunks == len(chunks):
        # Giữ lại nguyên nhân gốc: nếu chỉ báo "toàn bộ N chunk thất bại" thì người
        # vận hành mất manh mối thật (hết quota, sai API key, timeout) và phải đi
        # đọc log để đoán. Thông điệp gốc phải đi kèm tới tận HTTP response.
        raise GraphExtractionError(
            f"Toàn bộ {failed_chunks} chunk đều bóc tách thất bại. Lỗi cuối: {last_error}"
        )

    logger.info(
        f"[Node extract_knowledge] Hoàn tất: {len(all_nodes)} nodes, "
        f"{len(all_edges)} edges, {failed_chunks} chunk lỗi."
    )
    return {
        "extracted_nodes": all_nodes,
        "extracted_edges": all_edges,
        "failed_chunks": failed_chunks,
        "status": "extracted",
    }


async def save_to_neo4j_node(
    state: GraphExtractionState, repo: IGraphRepository
) -> Dict[str, Any]:
    """Node 3: Lưu toàn bộ node và edge đã bóc tách xuống graph database.

    Args:
        state (GraphExtractionState): State hiện tại.
        repo (IGraphRepository): Interface lưu đồ thị.

    Raises:
        GraphRepositoryNotConnectedError: Khi không kết nối được database.
            Node để lỗi propagate thay vì đoán trạng thái kết nối của repo.

    Returns:
        Dict[str, Any]: Cập nhật `status`.
    """
    graph_entity = KnowledgeGraphEntity(
        nodes=state.get("extracted_nodes", []),
        edges=state.get("extracted_edges", []),
    )
    logger.info("[Node save_to_neo4j] Đang lưu đồ thị...")
    await repo.save_graph(graph_entity)
    logger.info("[Node save_to_neo4j] Lưu thành công.")
    return {"status": "saved"}
```

- [ ] **Step 6: Chạy test nodes để xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/test_nodes.py -v`
Expected: PASS — 7 passed

- [ ] **Step 7: Thêm docstring cho `graph.py`**

Sửa `src/features/knowledge_graph/ai/agents/langgraph/graph.py` — thêm module docstring và type hint interface cho tham số:

```python
"""Dựng và biên dịch LangGraph workflow trích xuất Knowledge Graph."""
import functools

from langgraph.graph import END, START, StateGraph

from src.features.knowledge_graph.ai.agents.langgraph.nodes import (
    extract_knowledge_node,
    load_and_split_node,
    save_to_neo4j_node,
)
from src.features.knowledge_graph.ai.agents.langgraph.state import GraphExtractionState
from src.features.knowledge_graph.domain.interfaces.chunk_extractor import IChunkExtractor
from src.features.knowledge_graph.domain.interfaces.document_loader import IDocumentLoader
from src.features.knowledge_graph.domain.interfaces.graph_repository import IGraphRepository


def create_knowledge_graph_agent(
    loader: IDocumentLoader,
    extractor: IChunkExtractor,
    repo: IGraphRepository,
):
    """Tạo và biên dịch workflow load → extract → save.

    Args:
        loader (IDocumentLoader): Interface tải và băm tài liệu.
        extractor (IChunkExtractor): Interface bóc tách đồ thị từng chunk.
        repo (IGraphRepository): Interface lưu đồ thị.

    Returns:
        CompiledStateGraph: Workflow đã biên dịch, gọi qua `ainvoke`.
    """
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

- [ ] **Step 8: Viết test cho graph end-to-end với fake**

Tạo `tests/features/knowledge_graph/ai/agents/langgraph/test_graph.py`:

```python
from src.features.knowledge_graph.ai.agents.langgraph.graph import (
    create_knowledge_graph_agent,
)
from src.features.knowledge_graph.domain.entities.graph_entity import (
    DocumentChunk,
    EdgeEntity,
    KnowledgeGraphEntity,
    NodeEntity,
)


class FakeLoader:
    async def load_and_split(self, source_path):
        return [DocumentChunk(content="Kubeflow chạy trên Kubernetes.")]


class FakeExtractor:
    async def extract(self, chunk):
        return KnowledgeGraphEntity(
            nodes=[NodeEntity(id="Kubeflow", type="Technology")],
            edges=[EdgeEntity(source_id="Kubeflow", target_id="Kubernetes", type="BUILT_ON")],
        )


class FakeRepo:
    def __init__(self):
        self.saved = []

    async def save_graph(self, graph):
        self.saved.append(graph)


async def test_agent_runs_full_pipeline_and_reports_counts_in_final_state():
    repo = FakeRepo()
    agent = create_knowledge_graph_agent(
        loader=FakeLoader(), extractor=FakeExtractor(), repo=repo
    )

    final_state = await agent.ainvoke({
        "source_path": "/tmp/docs",
        "chunks": [],
        "extracted_nodes": [],
        "extracted_edges": [],
        "failed_chunks": 0,
        "status": "started",
    })

    assert final_state["status"] == "saved"
    assert len(final_state["extracted_nodes"]) == 1
    assert len(final_state["extracted_edges"]) == 1
    assert final_state["failed_chunks"] == 0
    assert len(repo.saved) == 1
```

- [ ] **Step 9: Chạy test graph để xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/test_graph.py -v`
Expected: PASS — 1 passed

- [ ] **Step 10: Chạy toàn bộ suite để bắt hồi quy**

Run: `uv run pytest -m "not integration" -v`
Expected: PASS — 29 passed. Chạy **toàn bộ** suite, không chỉ hai file test mới: bước này để bắt hồi quy ở nơi khác.

- [ ] **Step 11: Commit**

```bash
git add -A src/features/knowledge_graph/ai/agents tests/features/knowledge_graph/ai/agents
git commit -m "fix(ingest): nodes depend only on interfaces; count failed chunks

- #4: extract_knowledge_node no longer type-hints the concrete
  GeminiGraphExtractor; it takes IChunkExtractor.
- #6: drops getattr(repo, 'graph', True) is None — a node probing an
  implementation's internals through the interface, whose True sentinel
  made the check silently pass for any conforming impl.
- #5 (state half): failed_chunks tracked in state; raises only when every
  chunk fails.
- Drops the operator.add reducers, which were dead on a linear pipeline."
```

---

### Task 5: Typed contract xuyên layer — service, UseCase, DI, controller, presenter

Sửa #3 (`dict` thô), phần còn lại của #4 (DI dùng interface), và tạo **UseCase mock test** đang thiếu hoàn toàn (#12).

**Files:**
- Modify: `src/features/knowledge_graph/domain/interfaces/ingestion_service.py`
- Modify: `src/features/knowledge_graph/ai/providers/langgraph_ingestion_service.py`
- Modify: `src/features/knowledge_graph/application/use_cases/ingest_documents.py`
- Modify: `src/features/knowledge_graph/presentation/di_container.py`
- Modify: `src/features/knowledge_graph/presentation/presenters/http_kg_presenter.py`
- Modify: `src/features/knowledge_graph/presentation/controllers/http_kg_controller.py`
- Test: `tests/features/knowledge_graph/application/use_cases/test_ingest_documents.py`
- Test: `tests/features/knowledge_graph/ai/providers/test_langgraph_ingestion_service.py`
- Create: `tests/features/knowledge_graph/application/__init__.py`, `tests/features/knowledge_graph/application/use_cases/__init__.py`

**Interfaces:**
- Consumes: `IngestionResult`, `IChunkExtractor` (Task 1); `GraphExtractionError`, `GraphRepositoryNotConnectedError`, `DocumentIngestionError` (Task 1); `create_knowledge_graph_agent` (Task 4); `Neo4jGraphRepository` (Task 3); `GeminiChunkExtractor` (Task 2); `LocalMarkdownLoader` (không đổi).
- Produces:
  - `IIngestionService.process_document(source_path: str) -> IngestionResult`
  - `LangGraphIngestionService(document_loader: IDocumentLoader, chunk_extractor: IChunkExtractor, graph_repository: IGraphRepository)`
  - `IngestDocumentsCommand(source_path: str)`
  - `IngestDocumentsUseCase(ingestion_service: IIngestionService).execute(command) -> IngestionResult`
  - `IngestResponse(source_path: str, nodes_count: int, edges_count: int, failed_chunks: int, status: str)`
  - `KGContainer.ingest_use_case` — provider `Factory`

- [ ] **Step 1: Tạo package test**

```bash
mkdir -p tests/features/knowledge_graph/application/use_cases
touch tests/features/knowledge_graph/application/__init__.py
touch tests/features/knowledge_graph/application/use_cases/__init__.py
```

- [ ] **Step 2: Viết UseCase test thất bại (mock interface — loại test skill bắt buộc)**

Tạo `tests/features/knowledge_graph/application/use_cases/test_ingest_documents.py`:

```python
import pytest

from src.features.knowledge_graph.application.use_cases.ingest_documents import (
    IngestDocumentsCommand,
    IngestDocumentsUseCase,
)
from src.features.knowledge_graph.domain.entities.ingestion_result import IngestionResult
from src.features.knowledge_graph.domain.exceptions import DocumentIngestionError


class MockIngestionService:
    """Mock cho IIngestionService — UseCase test không được chạm LLM hay DB."""

    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.received_paths = []

    async def process_document(self, source_path):
        self.received_paths.append(source_path)
        if self.error is not None:
            raise self.error
        return self.result


@pytest.fixture
def valid_command() -> IngestDocumentsCommand:
    return IngestDocumentsCommand(source_path="/tmp/docs")


async def test_execute_when_service_succeeds_should_return_typed_result(valid_command):
    service = MockIngestionService(result=IngestionResult(
        source_path="/tmp/docs", nodes_count=5, edges_count=3, failed_chunks=0,
    ))
    use_case = IngestDocumentsUseCase(ingestion_service=service)

    result = await use_case.execute(valid_command)

    assert isinstance(result, IngestionResult)
    assert result.nodes_count == 5
    assert result.edges_count == 3
    assert service.received_paths == ["/tmp/docs"]


async def test_execute_should_pass_source_path_from_command_unchanged(valid_command):
    service = MockIngestionService(result=IngestionResult(
        source_path="/tmp/docs", nodes_count=0, edges_count=0, failed_chunks=0,
    ))
    use_case = IngestDocumentsUseCase(ingestion_service=service)

    await use_case.execute(valid_command)

    assert service.received_paths == ["/tmp/docs"]


async def test_execute_when_service_fails_should_propagate_domain_exception(valid_command):
    service = MockIngestionService(error=DocumentIngestionError("neo4j down"))
    use_case = IngestDocumentsUseCase(ingestion_service=service)

    with pytest.raises(DocumentIngestionError):
        await use_case.execute(valid_command)


async def test_execute_surfaces_failed_chunks_to_caller(valid_command):
    """Thất bại một phần phải đi hết lên tới người gọi, không bị làm phẳng."""
    service = MockIngestionService(result=IngestionResult(
        source_path="/tmp/docs", nodes_count=2, edges_count=1, failed_chunks=4,
    ))
    use_case = IngestDocumentsUseCase(ingestion_service=service)

    result = await use_case.execute(valid_command)

    assert result.failed_chunks == 4
```

- [ ] **Step 3: Chạy test để xác nhận FAIL**

Run: `uv run pytest tests/features/knowledge_graph/application/use_cases/ -v`
Expected: FAIL — `test_execute_when_service_succeeds_should_return_typed_result` fail vì UseCase hiện log `result['nodes_count']` trên một `IngestionResult` (TypeError: not subscriptable)

- [ ] **Step 4: Sửa `IIngestionService`**

Ghi đè `src/features/knowledge_graph/domain/interfaces/ingestion_service.py`:

```python
"""Interface chuẩn cho dịch vụ nạp tài liệu."""
import abc

from src.features.knowledge_graph.domain.entities.ingestion_result import IngestionResult


class IIngestionService(abc.ABC):
    """Quy định chuẩn giao tiếp với dịch vụ nạp và bóc tách Knowledge Graph."""

    @abc.abstractmethod
    async def process_document(self, source_path: str) -> IngestionResult:
        """Thực hiện luồng xử lý tài liệu.

        Args:
            source_path (str): Đường dẫn file hoặc thư mục cần nạp.

        Raises:
            DocumentIngestionError: Khi luồng nạp thất bại.

        Returns:
            IngestionResult: Số node/edge đã nạp và số chunk lỗi.
        """
        ...
```

- [ ] **Step 5: Sửa `LangGraphIngestionService`**

Ghi đè `src/features/knowledge_graph/ai/providers/langgraph_ingestion_service.py`:

```python
"""Hiện thực IIngestionService bằng LangGraph workflow."""
from src.core.logging import logger
from src.features.knowledge_graph.ai.agents.langgraph.graph import (
    create_knowledge_graph_agent,
)
from src.features.knowledge_graph.domain.entities.ingestion_result import IngestionResult
from src.features.knowledge_graph.domain.exceptions import (
    DocumentIngestionError,
    GraphExtractionError,
    GraphRepositoryNotConnectedError,
    InvalidGraphLabelError,
)
from src.features.knowledge_graph.domain.interfaces.chunk_extractor import IChunkExtractor
from src.features.knowledge_graph.domain.interfaces.document_loader import IDocumentLoader
from src.features.knowledge_graph.domain.interfaces.graph_repository import IGraphRepository
from src.features.knowledge_graph.domain.interfaces.ingestion_service import IIngestionService


class LangGraphIngestionService(IIngestionService):
    """Điều phối luồng nạp tài liệu bằng LangGraph workflow."""

    def __init__(
        self,
        document_loader: IDocumentLoader,
        chunk_extractor: IChunkExtractor,
        graph_repository: IGraphRepository,
    ) -> None:
        """Dựng workflow với các dependency đã tiêm.

        Args:
            document_loader (IDocumentLoader): Interface tải và băm tài liệu.
            chunk_extractor (IChunkExtractor): Interface bóc tách từng chunk.
            graph_repository (IGraphRepository): Interface lưu đồ thị.
        """
        self.agent = create_knowledge_graph_agent(
            loader=document_loader,
            extractor=chunk_extractor,
            repo=graph_repository,
        )

    async def process_document(self, source_path: str) -> IngestionResult:
        """Chạy workflow và gói kết quả thành entity có kiểu.

        Args:
            source_path (str): Đường dẫn cần nạp.

        Raises:
            DocumentIngestionError: Khi bóc tách hoặc lưu thất bại. Bắt đủ **cả ba**
                domain exception có thể nổi lên từ workflow — thiếu
                `InvalidGraphLabelError` thì một label do LLM sinh ra mà chuẩn hoá
                thành rỗng sẽ lọt ra thành 500 trần, tệ hơn cả `except Exception`
                cũ. Lỗi ngoài ba loại đó vẫn propagate nguyên trạng để không che
                lỗi lập trình.

        Returns:
            IngestionResult: Số node/edge đã nạp và số chunk lỗi.
        """
        initial_state = {
            "source_path": source_path,
            "chunks": [],
            "extracted_nodes": [],
            "extracted_edges": [],
            "failed_chunks": 0,
            "status": "started",
        }
        try:
            final_state = await self.agent.ainvoke(initial_state)
        except (
            GraphExtractionError,
            GraphRepositoryNotConnectedError,
            InvalidGraphLabelError,
        ) as e:
            logger.error(f"[LangGraphIngestionService] Lỗi khi xử lý tài liệu: {e}")
            raise DocumentIngestionError(str(e)) from e

        return IngestionResult(
            source_path=source_path,
            nodes_count=len(final_state.get("extracted_nodes", [])),
            edges_count=len(final_state.get("extracted_edges", [])),
            failed_chunks=final_state.get("failed_chunks", 0),
        )
```

- [ ] **Step 6: Sửa UseCase**

Ghi đè `src/features/knowledge_graph/application/use_cases/ingest_documents.py`:

```python
"""Use Case nạp tài liệu và bóc tách Knowledge Graph."""
from dataclasses import dataclass

from src.core.logging import logger
from src.features.knowledge_graph.domain.entities.ingestion_result import IngestionResult
from src.features.knowledge_graph.domain.interfaces.ingestion_service import IIngestionService


@dataclass
class IngestDocumentsCommand:
    """Input payload cho Use Case nạp tài liệu.

    Attributes:
        source_path (str): Đường dẫn file hoặc thư mục chứa tài liệu.
    """
    source_path: str


@dataclass
class IngestDocumentsUseCase:
    """Boundary giữa HTTP và dịch vụ nạp tài liệu.

    Attributes:
        ingestion_service (IIngestionService): Dịch vụ nạp và bóc tách.
    """
    ingestion_service: IIngestionService

    async def execute(self, command: IngestDocumentsCommand) -> IngestionResult:
        """Chuyển tiếp yêu cầu nạp tài liệu sang dịch vụ.

        Args:
            command (IngestDocumentsCommand): Payload từ controller.

        Raises:
            DocumentIngestionError: Khi nạp hoặc bóc tách thất bại.

        Returns:
            IngestionResult: Số node/edge đã nạp và số chunk lỗi.
        """
        logger.info(f"[IngestDocuments] Bắt đầu xử lý: {command.source_path}")
        result = await self.ingestion_service.process_document(command.source_path)
        logger.info(
            f"[IngestDocuments] Hoàn thành: {result.nodes_count} nodes, "
            f"{result.edges_count} edges, {result.failed_chunks} chunk lỗi."
        )
        return result
```

- [ ] **Step 7: Chạy UseCase test để xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/application/use_cases/ -v`
Expected: PASS — 4 passed

- [ ] **Step 8: Cập nhật DI container**

Ghi đè `src/features/knowledge_graph/presentation/di_container.py`:

```python
"""Dependency Injection Container cho ingest-service."""
from dependency_injector import containers, providers

from src.features.knowledge_graph.ai.providers.gemini_chunk_extractor import (
    GeminiChunkExtractor,
)
from src.features.knowledge_graph.ai.providers.langgraph_ingestion_service import (
    LangGraphIngestionService,
)
from src.features.knowledge_graph.application.use_cases.ingest_documents import (
    IngestDocumentsUseCase,
)
from src.features.knowledge_graph.infrastructure.document_loaders.markdown_loader import (
    LocalMarkdownLoader,
)
from src.features.knowledge_graph.infrastructure.repositories.neo4j_repository import (
    Neo4jGraphRepository,
)


class KGContainer(containers.DeclarativeContainer):
    """Container tiêm phụ thuộc cho ingest-service."""

    # Infrastructure — tạo một lần cho cả process
    document_loader = providers.Singleton(LocalMarkdownLoader)
    graph_repository = providers.Singleton(Neo4jGraphRepository)

    # AI providers
    chunk_extractor = providers.Singleton(GeminiChunkExtractor)

    ingestion_service = providers.Singleton(
        LangGraphIngestionService,
        document_loader=document_loader,
        chunk_extractor=chunk_extractor,
        graph_repository=graph_repository,
    )

    # Use Cases — tạo mới mỗi request
    ingest_use_case = providers.Factory(
        IngestDocumentsUseCase,
        ingestion_service=ingestion_service,
    )
```

- [ ] **Step 9: Cập nhật presenter — thêm `failed_chunks`**

Ghi đè `src/features/knowledge_graph/presentation/presenters/http_kg_presenter.py`:

```python
"""Pydantic schema cho Knowledge Graph Ingestion API."""
from pydantic import BaseModel, Field


class IngestRequest(BaseModel):
    """Dữ liệu đầu vào từ client."""
    source_path: str = Field(description="Đường dẫn file hoặc thư mục chứa các file .md")


class IngestResponse(BaseModel):
    """Kết quả nạp tài liệu trả về client."""
    source_path: str = Field(description="Đường dẫn đã xử lý")
    nodes_count: int = Field(description="Số node đã nạp vào graph")
    edges_count: int = Field(description="Số edge đã nạp vào graph")
    failed_chunks: int = Field(
        description="Số chunk bóc tách thất bại. Lớn hơn 0 nghĩa là kết quả chỉ thành công một phần"
    )
    status: str = Field(description="Trạng thái luồng xử lý")
```

- [ ] **Step 10: Cập nhật controller**

Ghi đè `src/features/knowledge_graph/presentation/controllers/http_kg_controller.py`:

```python
"""Router FastAPI cho Knowledge Graph Ingestion API."""
from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Depends, HTTPException, status

from src.features.knowledge_graph.application.use_cases.ingest_documents import (
    IngestDocumentsCommand,
    IngestDocumentsUseCase,
)
from src.features.knowledge_graph.domain.exceptions import DocumentIngestionError
from src.features.knowledge_graph.presentation.di_container import KGContainer
from src.features.knowledge_graph.presentation.presenters.http_kg_presenter import (
    IngestRequest,
    IngestResponse,
)

router = APIRouter(prefix="/api/kg", tags=["Knowledge Graph Ingestion"])


@router.post("/ingest", response_model=IngestResponse, status_code=status.HTTP_200_OK)
@inject
async def ingest_documents(
    request: IngestRequest,
    use_case: IngestDocumentsUseCase = Depends(Provide[KGContainer.ingest_use_case]),
):
    """Kích hoạt luồng bóc tách Knowledge Graph từ tài liệu Markdown."""
    try:
        result = await use_case.execute(
            IngestDocumentsCommand(source_path=request.source_path)
        )
    except DocumentIngestionError as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
        )

    return IngestResponse(
        source_path=result.source_path,
        nodes_count=result.nodes_count,
        edges_count=result.edges_count,
        failed_chunks=result.failed_chunks,
        status="completed" if result.failed_chunks == 0 else "completed_with_failures",
    )
```

- [ ] **Step 11: Viết test cho service**

Tạo `tests/features/knowledge_graph/ai/providers/test_langgraph_ingestion_service.py`:

```python
import pytest

from src.features.knowledge_graph.ai.providers.langgraph_ingestion_service import (
    LangGraphIngestionService,
)
from src.features.knowledge_graph.domain.entities.graph_entity import (
    DocumentChunk,
    EdgeEntity,
    KnowledgeGraphEntity,
    NodeEntity,
)
from src.features.knowledge_graph.domain.entities.ingestion_result import IngestionResult
from src.features.knowledge_graph.domain.exceptions import (
    DocumentIngestionError,
    GraphExtractionError,
)


class FakeLoader:
    def __init__(self, chunks):
        self.chunks = chunks

    async def load_and_split(self, source_path):
        return self.chunks


class FakeExtractor:
    def __init__(self, error=None):
        self.error = error

    async def extract(self, chunk):
        if self.error is not None:
            raise self.error
        return KnowledgeGraphEntity(
            nodes=[NodeEntity(id="Kubeflow", type="Technology")],
            edges=[EdgeEntity(source_id="Kubeflow", target_id="K8s", type="BUILT_ON")],
        )


class FakeRepo:
    def __init__(self):
        self.saved = []

    async def save_graph(self, graph):
        self.saved.append(graph)


async def test_process_document_returns_typed_ingestion_result_not_dict():
    service = LangGraphIngestionService(
        document_loader=FakeLoader([DocumentChunk(content="x")]),
        chunk_extractor=FakeExtractor(),
        graph_repository=FakeRepo(),
    )

    result = await service.process_document("/tmp/docs")

    assert isinstance(result, IngestionResult)
    assert result.source_path == "/tmp/docs"
    assert result.nodes_count == 1
    assert result.edges_count == 1
    assert result.failed_chunks == 0


async def test_process_document_wraps_extraction_failure_in_document_ingestion_error():
    service = LangGraphIngestionService(
        document_loader=FakeLoader([DocumentChunk(content="x")]),
        chunk_extractor=FakeExtractor(error=GraphExtractionError("429 quota")),
        graph_repository=FakeRepo(),
    )

    with pytest.raises(DocumentIngestionError) as exc_info:
        await service.process_document("/tmp/docs")

    assert "429 quota" in str(exc_info.value)


async def test_process_document_does_not_swallow_unexpected_errors():
    """`except Exception` bao trùm ở bản cũ che cả lỗi lập trình. Lỗi ngoài
    các domain exception đã biết phải propagate nguyên trạng."""

    class ExplodingLoader:
        async def load_and_split(self, source_path):
            raise KeyError("lỗi lập trình")

    service = LangGraphIngestionService(
        document_loader=ExplodingLoader(),
        chunk_extractor=FakeExtractor(),
        graph_repository=FakeRepo(),
    )

    with pytest.raises(KeyError):
        await service.process_document("/tmp/docs")
```

- [ ] **Step 12: Xoá `llm_extractor.py` — người import cuối cùng vừa được chuyển**

```bash
git rm src/features/knowledge_graph/ai/providers/llm_extractor.py
```

Task 2 tạo `gemini_chunk_extractor.py` nhưng cố ý giữ file cũ để không vỡ import. `nodes.py` đã chuyển ở Task 4; `langgraph_ingestion_service.py` và `di_container.py` vừa chuyển ở task này. Giờ mới xoá được.

Run: `grep -rn "GeminiGraphExtractor\|llm_extractor" src scripts`
Expected: không có output (exit code 1)

- [ ] **Step 13: Chạy toàn bộ test**

Run: `uv run pytest -m "not integration" -v`
Expected: PASS — tất cả xanh, gồm cả `test_app_boot.py`

- [ ] **Step 14: Kiểm tra app khởi động thật**

Run:
```bash
uv run python -c "
from src.main import app
paths = set()
for r in app.router.routes:
    p = getattr(r, 'path', None)
    if p: paths.add(p)
    if type(r).__name__ == '_IncludedRouter' and hasattr(r, 'original_router'):
        paths.update(getattr(n, 'path', None) for n in r.original_router.routes)
print(sorted(x for x in paths if x))
"
```
Expected: in ra danh sách có `/api/kg/ingest`, không có traceback.

Không dùng `[r.path for r in app.router.routes]`: từ FastAPI 0.141, router được `include_router` bọc trong `_IncludedRouter` không có thuộc tính `.path`, nên list comprehension đó nổ `AttributeError` — đúng khuôn duyệt route mà `tests/test_app_boot.py` đang dùng.

- [ ] **Step 15: Commit**

```bash
git add -A src tests
git commit -m "feat(ingest): typed IngestionResult contract across all layers

- #3: IIngestionService returns IngestionResult, not dict. UseCase no
  longer indexes result['nodes_count']; controller no longer digs through
  a dict.
- #4: DI container wires GeminiChunkExtractor as IChunkExtractor.
- #12: adds the UseCase mock tests the skill mandates — previously absent
  from both services entirely.
- Service stops catching bare Exception, which was hiding programming
  errors behind DocumentIngestionError.
- Response now exposes failed_chunks so partial failure is visible."
```

---

### Task 6: Sửa hai script chết

Sửa **bug #7**. Đã verify bằng cách chạy thật: `IngestDocumentsUseCase()` raise `TypeError: missing 1 required positional argument: 'ingestion_service'`.

**Files:**
- Modify: `scripts/run_pilot_ingestion.py` (viết lại)
- Modify: `scripts/run_batch_ingestion.py` (viết lại)
- Modify: `scripts/ingest_doc.py` (chỉ thêm docstring và `failed_chunks`)

**Interfaces:**
- Consumes: `KGContainer.ingest_use_case` (Task 5), `IngestDocumentsCommand` (Task 5), `IngestionResult` (Task 1).
- Produces: không có — script là entrypoint.

- [ ] **Step 1: Xác nhận bug còn tồn tại**

Run:
```bash
uv run python -c "
from src.features.knowledge_graph.application.use_cases.ingest_documents import IngestDocumentsUseCase
try:
    IngestDocumentsUseCase()
except TypeError as e:
    print('TypeError:', e)
"
```
Expected: `TypeError: IngestDocumentsUseCase.__init__() missing 1 required positional argument: 'ingestion_service'`

- [ ] **Step 2: Viết lại `scripts/run_pilot_ingestion.py`**

```python
"""Chạy thử nạp tài liệu cho một thư mục (pilot run).

Cách dùng:
    uv run python -m scripts.run_pilot_ingestion <đường_dẫn>
"""
import asyncio
import os
import sys

from src.core.logging import logger
from src.features.knowledge_graph.application.use_cases.ingest_documents import (
    IngestDocumentsCommand,
)
from src.features.knowledge_graph.presentation.di_container import KGContainer


async def main(target_path: str) -> int:
    """Nạp tài liệu từ `target_path` và in kết quả.

    Args:
        target_path (str): Đường dẫn file hoặc thư mục cần nạp.

    Returns:
        int: Exit code — 0 nếu thành công, 1 nếu đường dẫn không tồn tại.
    """
    if not os.path.exists(target_path):
        logger.error(f"Đường dẫn không tồn tại: {target_path}")
        return 1

    logger.info(f"=== BẮT ĐẦU PILOT INGESTION: {target_path} ===")

    container = KGContainer()
    use_case = container.ingest_use_case()
    result = await use_case.execute(IngestDocumentsCommand(source_path=target_path))

    logger.info(f"Source: {result.source_path}")
    logger.info(f"Nodes: {result.nodes_count}")
    logger.info(f"Edges: {result.edges_count}")
    logger.info(f"Chunk lỗi: {result.failed_chunks}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Sử dụng: uv run python -m scripts.run_pilot_ingestion <đường_dẫn>")
        sys.exit(1)
    sys.exit(asyncio.run(main(sys.argv[1])))
```

Bỏ hardcode `~/workspaces/study/mlops/docs/course/07-reproducibility` — đường dẫn máy cá nhân không thuộc source code.

- [ ] **Step 3: Viết lại `scripts/run_batch_ingestion.py`**

```python
"""Nạp toàn bộ tài liệu trong một thư mục gốc (batch run).

Cách dùng:
    uv run python -m scripts.run_batch_ingestion <đường_dẫn_gốc>
"""
import asyncio
import os
import sys

from src.core.logging import logger
from src.features.knowledge_graph.application.use_cases.ingest_documents import (
    IngestDocumentsCommand,
)
from src.features.knowledge_graph.presentation.di_container import KGContainer


async def main(course_root: str) -> int:
    """Nạp toàn bộ tài liệu dưới `course_root`.

    Args:
        course_root (str): Thư mục gốc chứa tài liệu.

    Returns:
        int: Exit code — 0 nếu thành công, 1 nếu thư mục không tồn tại.
    """
    if not os.path.isdir(course_root):
        logger.error(f"Thư mục không tồn tại: {course_root}")
        return 1

    logger.info(f"=== BẮT ĐẦU BATCH INGESTION: {course_root} ===")

    container = KGContainer()
    use_case = container.ingest_use_case()
    result = await use_case.execute(IngestDocumentsCommand(source_path=course_root))

    logger.info(f"=== HOÀN THÀNH BATCH INGESTION ===")
    logger.info(f"Nodes: {result.nodes_count}")
    logger.info(f"Edges: {result.edges_count}")
    logger.info(f"Chunk lỗi: {result.failed_chunks}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Sử dụng: uv run python -m scripts.run_batch_ingestion <đường_dẫn_gốc>")
        sys.exit(1)
    sys.exit(asyncio.run(main(sys.argv[1])))
```

- [ ] **Step 4: Cập nhật `scripts/ingest_doc.py` để in `failed_chunks`**

Sửa `src/../scripts/ingest_doc.py` — thay khối in kết quả:

```python
            print("Nạp thành công!")
            print(f"- Số Nodes trích xuất: {data.get('nodes_count')}")
            print(f"- Số Edges trích xuất: {data.get('edges_count')}")
            print(f"- Số chunk lỗi: {data.get('failed_chunks')}")
            print(f"- Trạng thái: {data.get('status')}")
```

Và thêm module docstring ở đầu file:

```python
"""Gọi HTTP API của ingest-service để nạp một file tài liệu.

Cách dùng (ingest-service phải đang chạy):
    uv run python -m scripts.ingest_doc <đường_dẫn_file.md>
"""
```

- [ ] **Step 5: Xác nhận hai script import được và fail đúng cách khi thiếu tham số**

Run:
```bash
uv run python -m scripts.run_pilot_ingestion
uv run python -m scripts.run_batch_ingestion
```
Expected: cả hai in dòng "Sử dụng: ..." và exit code 1 — **không** có `TypeError`

- [ ] **Step 6: Xác nhận không còn hardcode path máy cá nhân**

Run: `grep -rn "~" scripts src`
Expected: không có output (exit code 1)

- [ ] **Step 7: Chạy toàn bộ test**

Run: `uv run pytest -m "not integration" -v`
Expected: PASS

- [ ] **Step 8: Commit**

```bash
git add -A scripts
git commit -m "fix(ingest): repair two dead scripts

Bug #7: both called IngestDocumentsUseCase() with no arguments, raising
TypeError immediately (verified by running them). They now resolve the
use case from KGContainer.

Also removes hardcoded ~/workspaces/study/mlops paths and the
unused sys import, and surfaces failed_chunks in all three scripts."
```

---

# PHẦN B — chat-service

Mọi lệnh trong phần này chạy từ `services/chat-service/`.

### Task 7: `CypherQuery` value object — business rule về domain

Sửa #11 (business rule là hàm rời ở Layer 5) và #13 (exception chết ở chat-service).

**Files:**
- Create: `src/features/knowledge_graph/domain/entities/cypher_query.py`
- Modify: `src/features/knowledge_graph/domain/exceptions.py` (bỏ `DocumentIngestionError`)
- Create: `tests/features/knowledge_graph/domain/__init__.py`
- Test: `tests/features/knowledge_graph/domain/test_cypher_query.py`

**Interfaces:**
- Consumes: `GraphQueryError` từ `domain/exceptions.py` (đã tồn tại, giữ nguyên).
- Produces:
  - `CypherQuery(text: str)` — frozen dataclass, validate trong `__post_init__`
  - `FORBIDDEN_KEYWORDS: tuple[str, ...]`
  - `FORBIDDEN_PATTERNS: tuple[tuple[str, str], ...]`
  - `DocumentIngestionError` — **bị xoá**

- [ ] **Step 1: Tạo package test**

```bash
mkdir -p tests/features/knowledge_graph/domain
touch tests/features/knowledge_graph/domain/__init__.py
```

- [ ] **Step 2: Viết test thất bại**

Tạo `tests/features/knowledge_graph/domain/test_cypher_query.py`:

```python
import pytest

from src.features.knowledge_graph.domain.entities.cypher_query import CypherQuery
from src.features.knowledge_graph.domain.exceptions import GraphQueryError


def test_accepts_plain_read_query():
    query = CypherQuery(text="MATCH (n) RETURN n")

    assert query.text == "MATCH (n) RETURN n"


def test_is_frozen_so_a_validated_query_cannot_be_mutated_afterwards():
    query = CypherQuery(text="MATCH (n) RETURN n")

    with pytest.raises(Exception):
        query.text = "DELETE (n)"


def test_two_queries_with_same_text_are_equal():
    assert CypherQuery(text="MATCH (n) RETURN n") == CypherQuery(text="MATCH (n) RETURN n")


@pytest.mark.parametrize("keyword", ["CREATE", "MERGE", "DELETE", "SET", "REMOVE", "DROP"])
def test_rejects_write_keywords(keyword):
    with pytest.raises(GraphQueryError) as exc_info:
        CypherQuery(text=f"{keyword} (n:Test) RETURN n")

    assert keyword in str(exc_info.value)


@pytest.mark.parametrize("keyword", ["create", "Merge", "dElEtE"])
def test_rejects_write_keywords_regardless_of_case(keyword):
    with pytest.raises(GraphQueryError):
        CypherQuery(text=f"{keyword} (n:Test) RETURN n")


@pytest.mark.parametrize(
    "cypher",
    [
        "CALL apoc.refactor.mergeNodes([n1, n2]) YIELD node RETURN node",
        "CALL apoc.periodic.iterate('MATCH (n) RETURN n', 'DETACH DELETE n', {}) YIELD batches RETURN batches",
        # Hai payload dưới đây đã được kiểm chứng là KHAI THÁC ĐƯỢC trên Neo4j thật
        # trước khi namespace APOC bị chặn toàn bộ.
        "CALL apoc.load.jsonParams('http://169.254.169.254/latest/meta-data/', {}, null) YIELD value RETURN value",
        "CALL apoc.export.csv.all('exfil.csv', {}) YIELD file RETURN file",
        "CALL apoc.load.xml('file:///etc/passwd') YIELD value RETURN value",
        "CALL db.createLabel('Injected')",
        "CALL dbms.listConfig() YIELD name RETURN name",
        # Biến thể có khoảng trắng quanh dấu chấm: parser Neo4j chấp nhận y như
        # thường, và nó đã vượt được bản blocklist `\bAPOC\.` trước đó.
        "CALL apoc . load . jsonParams ( 'http://127.0.0.1:1' , {} , null ) YIELD value RETURN value",
        "CALL apoc . export . csv . all ( 'x.csv' , {} ) YIELD file RETURN file",
        "CALL dbms . listConfig() YIELD name RETURN name",
        "CALL db . labels()",
        "CALL/**/apoc.load.json('http://x/') YIELD value RETURN value",
        "RETURN apoc.text.join(['a','b'], ',')",
        "RETURN apoc . text . join(['a'], ',')",
        "LOAD CSV FROM 'file:///etc/passwd' AS row RETURN row",
        "LOAD CSV WITH HEADERS FROM 'https://evil.example.com/x.csv' AS row RETURN row",
    ],
)
def test_rejects_apoc_write_procedures_and_load_csv(cypher):
    """APOC write procedure có dấu chấm và `LOAD CSV` là hai từ, nên không
    khớp khuôn `\\b{kw}\\b` — cần pattern riêng. `LOAD CSV` cho phép đọc file
    hoặc URL bất kỳ từ trong container Neo4j (vector SSRF / đọc file cục bộ)
    dù bản thân là câu lệnh chỉ-đọc."""
    with pytest.raises(GraphQueryError):
        CypherQuery(text=cypher)


def test_does_not_reject_nested_map_property_access():
    """`n.db.host` là Cypher đọc hợp lệ. Một blocklist chặn `db.` trần sẽ chặn oan
    nó — đây là payload phân biệt được hai cách viết luật, khác với `n.db_version`
    (có gạch dưới nên không khớp `db.` ở cả hai cách)."""
    query = CypherQuery(text="MATCH (n) RETURN n.db.host, n.db_version, n.dbname")

    assert query.text.startswith("MATCH")


def test_allows_call_subquery_which_is_legitimate_read_cypher():
    """`CALL { ... }` là subquery đọc hợp lệ và phải được cho qua — luật fail-closed
    chỉ chặn `CALL <procedure>`, không chặn mọi chữ CALL."""
    assert CypherQuery(text="CALL { MATCH (n) RETURN n } RETURN n").text.startswith("CALL")
    assert CypherQuery(text="CALL {\n  MATCH (n) RETURN n\n} RETURN count(n)")


def test_does_not_reject_read_query_that_merely_contains_keyword_as_substring():
    """`\\b` word boundary phải ngăn false positive — `SETTINGS` không phải `SET`."""
    query = CypherQuery(text="MATCH (n:SETTINGS) RETURN n.createdBy")

    assert query.text.startswith("MATCH")


def test_rejects_write_keyword_hidden_after_a_newline():
    with pytest.raises(GraphQueryError):
        CypherQuery(text="MATCH (n)\nDETACH DELETE n")
```

- [ ] **Step 3: Chạy test để xác nhận FAIL**

Run: `uv run pytest tests/features/knowledge_graph/domain/test_cypher_query.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src...cypher_query'`

- [ ] **Step 4: Tạo `CypherQuery`**

Tạo `src/features/knowledge_graph/domain/entities/cypher_query.py`:

```python
"""Value object cho câu Cypher chỉ-đọc, tự validate khi khởi tạo."""
import re
from dataclasses import dataclass

from src.features.knowledge_graph.domain.exceptions import GraphQueryError

FORBIDDEN_KEYWORDS = ("CREATE", "MERGE", "DELETE", "SET", "REMOVE", "DROP")

# Các mẫu bổ sung không phải là từ khoá đơn nên không dùng chung khuôn
# `\b{kw}\b` phía trên: APOC write procedure có dấu chấm, `LOAD CSV` là hai từ.
# Đây là lớp phòng thủ ứng dụng thứ nhất (bên cạnh Neo4j read-transaction) —
# bắt cả `apoc.refactor.*` / `apoc.periodic.*` lẫn `LOAD CSV`, thứ cho phép
# Cypher đọc file hoặc URL bất kỳ từ trong container Neo4j (vector SSRF / đọc
# file cục bộ) dù bản thân là câu lệnh chỉ-đọc.
FORBIDDEN_PATTERNS = (
    # KHÔNG cho gọi procedure. Đây là text-to-Cypher chỉ để ĐỌC knowledge graph;
    # câu truy vấn hợp lệ chỉ cần MATCH / WHERE / RETURN / WITH / UNWIND /
    # ORDER BY / LIMIT — không bao giờ cần `CALL <namespace>.<procedure>`.
    #
    # Chặn cả lớp thay vì liệt kê từng namespace, vì blocklist theo tên đã bị vượt
    # HAI lần trên Neo4j thật:
    #   1. `apoc.load.jsonParams` cho SSRF (Neo4j phát request ra ngoài) và
    #      `apoc.export.csv.all` ghi file vào container — cả hai không mutate graph
    #      nên `RoutingControl.READ` cũng không chặn.
    #   2. Sau khi chặn `\bAPOC\.`, biến thể có khoảng trắng quanh dấu chấm
    #      (`CALL apoc . load . jsonParams(...)`) vẫn lọt, và parser Neo4j chấp nhận
    #      nó y như thường — SSRF tái hiện.
    #
    # Chỉ `CALL { ... }` (subquery) được phép. Quy tắc **fail-closed**: bất cứ thứ
    # gì sau `CALL` mà không phải `{` đều bị từ chối, nên khoảng trắng, newline hay
    # comment (`CALL/**/apoc...`) đều không lách được.
    (r"\bCALL\b(?!\s*\{)", "CALL procedure"),
    # Lớp thứ hai cho APOC: *function* APOC (khác procedure) gọi được inline mà
    # không cần `CALL`, ví dụ `RETURN apoc.text.join(...)`. `\s*` để khoảng trắng
    # quanh dấu chấm không lách được.
    (r"\bAPOC\s*\.", "APOC"),
    (r"\bLOAD\s+CSV\b", "LOAD CSV"),
),
)


@dataclass(frozen=True)
class CypherQuery:
    """Câu Cypher chỉ-đọc. Không tồn tại instance nào chứa câu lệnh ghi.

    Rule bảo mật nằm ngay trong constructor thay vì ở một hàm rời — nhờ vậy
    không thể quên gọi validation, và mọi nơi nhận `CypherQuery` đều biết
    chắc nó đã được kiểm tra.

    Attributes:
        text (str): Nội dung câu lệnh Cypher.
    """
    text: str

    def __post_init__(self) -> None:
        """Kiểm tra câu lệnh không chứa từ khoá ghi.

        Raises:
            GraphQueryError: Nếu chứa từ khoá ghi, APOC write procedure,
                hoặc `LOAD CSV`.
        """
        upper = self.text.upper()
        for keyword in FORBIDDEN_KEYWORDS:
            if re.search(rf"\b{keyword}\b", upper):
                raise GraphQueryError(f"Câu Cypher chứa từ khoá ghi bị cấm: {keyword}")
        for pattern, label in FORBIDDEN_PATTERNS:
            if re.search(pattern, upper):
                raise GraphQueryError(f"Câu Cypher chứa từ khoá ghi bị cấm: {label}")
```

- [ ] **Step 5: Chạy test để xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/domain/test_cypher_query.py -v`
Expected: PASS — 18 passed

- [ ] **Step 6: Bỏ exception chết khỏi `domain/exceptions.py`**

Ghi đè `src/features/knowledge_graph/domain/exceptions.py`:

```python
"""Typed domain exceptions cho Knowledge Graph feature (chat-service)."""


class GraphQueryError(Exception):
    """Raise khi truy vấn Knowledge Graph thất bại hoặc bị từ chối."""

    def __init__(self, message: str) -> None:
        """Khởi tạo exception.

        Args:
            message (str): Mô tả nguyên nhân thất bại.
        """
        super().__init__(f"Lỗi truy vấn đồ thị: {message}")
        self.message = message
```

`DocumentIngestionError` bị xoá — copy-paste từ ingest-service, `grep -rn "DocumentIngestionError" src tests` chỉ trả về đúng dòng định nghĩa (#13).

- [ ] **Step 7: Xác nhận không còn tham chiếu**

Run: `grep -rn "DocumentIngestionError" src tests`
Expected: không có output (exit code 1)

- [ ] **Step 8: Chạy toàn bộ test không phải integration**

Run: `uv run pytest -m "not integration" -v --ignore=tests/features/knowledge_graph/ai/providers`
Expected: PASS. (Bỏ qua `ai/providers` vì `test_langgraph_chat_service.py` cần Neo4j + Mongo thật — Task 13 đánh dấu nó đúng cách.)

- [ ] **Step 9: Commit**

```bash
git add -A src/features/knowledge_graph/domain tests/features/knowledge_graph/domain
git commit -m "feat(chat): CypherQuery value object carries the read-only rule

#11: _assert_read_only was a free function in the LangGraph node layer —
any caller that forgot it lost the security rule entirely. As a frozen
value object validating in __post_init__, no invalid instance can exist.

#13: drops dead DocumentIngestionError (copy-paste, never referenced)."
```

---

### Task 8: Typed chat events và `ChatMessage`

Sửa #3 (`dict` thô làm hợp đồng xuyên layer) ở phía chat-service.

**Files:**
- Create: `src/features/knowledge_graph/domain/entities/chat_event.py`
- Create: `src/features/knowledge_graph/domain/entities/chat_message.py`
- Test: `tests/features/knowledge_graph/domain/test_chat_event.py`

**Interfaces:**
- Consumes: không có.
- Produces:
  - `TokenEvent(content: str)`
  - `CitationEvent(query: str, rows: List[Dict[str, Any]])`
  - `DoneEvent()`
  - `ErrorEvent(message: str)`
  - `ChatEvent = TokenEvent | CitationEvent | DoneEvent | ErrorEvent`
  - `ChatMessage(role: str, content: str)`

Chú ý: `CitationEvent.query` là `str`, **không** phải `CypherQuery`. Domain event không mang tên ngôn ngữ query của một vendor cụ thể — đó là chỗ rò rỉ hạ tầng thật, nghiêm trọng hơn việc đặt tên interface.

- [ ] **Step 1: Viết test thất bại**

Tạo `tests/features/knowledge_graph/domain/test_chat_event.py`:

```python
from src.features.knowledge_graph.domain.entities.chat_event import (
    CitationEvent,
    DoneEvent,
    ErrorEvent,
    TokenEvent,
)
from src.features.knowledge_graph.domain.entities.chat_message import ChatMessage


def test_token_event_carries_a_plain_string_chunk():
    event = TokenEvent(content="Kubeflow")

    assert event.content == "Kubeflow"


def test_citation_event_carries_query_as_plain_string_not_a_vendor_type():
    """Domain event không được mang type `CypherQuery` — nếu đổi hạ tầng lưu
    trữ thì citation vẫn còn nghĩa, chỉ nội dung `query` thay đổi."""
    event = CitationEvent(query="MATCH (n) RETURN n", rows=[{"n": "Kubeflow"}])

    assert isinstance(event.query, str)
    assert event.rows == [{"n": "Kubeflow"}]


def test_citation_event_accepts_empty_result_set():
    event = CitationEvent(query="MATCH (n) RETURN n", rows=[])

    assert event.rows == []


def test_done_event_needs_no_payload():
    assert DoneEvent() == DoneEvent()


def test_error_event_carries_a_message():
    event = ErrorEvent(message="Neo4j từ chối câu lệnh")

    assert event.message == "Neo4j từ chối câu lệnh"


def test_chat_message_holds_role_and_flat_string_content():
    message = ChatMessage(role="human", content="Kubeflow là gì?")

    assert message.role == "human"
    assert message.content == "Kubeflow là gì?"
```

- [ ] **Step 2: Chạy test để xác nhận FAIL**

Run: `uv run pytest tests/features/knowledge_graph/domain/test_chat_event.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src...chat_event'`

- [ ] **Step 3: Tạo `chat_event.py`**

```python
"""Typed event cho luồng hỏi đáp streaming trên Knowledge Graph.

Thay cho `dict` thô làm hợp đồng xuyên layer. Việc serialize sang JSON cho
SSE thuộc trách nhiệm của Presentation — domain không biết hình dạng wire.
"""
from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class TokenEvent:
    """Một mảnh câu trả lời đang được stream về client.

    Attributes:
        content (str): Đoạn văn bản, luôn là chuỗi phẳng.
    """
    content: str


@dataclass
class CitationEvent:
    """Nguồn trích dẫn cho câu trả lời.

    Attributes:
        query (str): Câu truy vấn đã chạy, dưới dạng chuỗi thuần. Không dùng
            type của vendor cụ thể để domain event không rò rỉ hạ tầng.
        rows (List[Dict[str, Any]]): Kết quả thô trả về từ database.
    """
    query: str
    rows: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class DoneEvent:
    """Báo hiệu lượt trả lời đã kết thúc bình thường."""


@dataclass
class ErrorEvent:
    """Lỗi xảy ra trong lượt trả lời.

    Attributes:
        message (str): Thông điệp an toàn để hiển thị cho người dùng.
    """
    message: str


ChatEvent = TokenEvent | CitationEvent | DoneEvent | ErrorEvent
```

- [ ] **Step 4: Tạo `chat_message.py`**

```python
"""Entity mô tả một tin nhắn trong lịch sử hội thoại."""
from dataclasses import dataclass


@dataclass
class ChatMessage:
    """Một tin nhắn đã lưu trong lịch sử hội thoại.

    Attributes:
        role (str): Vai của người gửi — "human" hoặc "ai".
        content (str): Nội dung dạng chuỗi phẳng. Phải luôn là chuỗi, kể cả
            khi message gốc được lưu với content dạng list content-block
            (phản hồi của Gemini) — dùng `.text` chứ không phải `.content`
            khi chuyển đổi.
    """
    role: str
    content: str
```

- [ ] **Step 5: Chạy test để xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/domain/test_chat_event.py -v`
Expected: PASS — 6 passed

- [ ] **Step 6: Chạy toàn bộ suite để bắt hồi quy**

Run: `uv run pytest -m "not integration" -v --ignore=tests/features/knowledge_graph/ai/providers/test_langgraph_chat_service.py`
Expected: PASS. Bỏ qua `test_langgraph_chat_service.py` vì nó cần Neo4j + Mongo thật; Task 13 đánh dấu nó đúng cách.

- [ ] **Step 7: Commit**

```bash
git add src/features/knowledge_graph/domain/entities tests/features/knowledge_graph/domain
git commit -m "feat(chat): typed ChatEvent and ChatMessage replace raw dicts

#3: IGraphQAService.stream_answer returned AsyncIterator[Dict[str, Any]]
and get_history returned a list of dicts — raw dicts as the cross-layer
contract. CitationEvent deliberately carries query as str, not
CypherQuery, so domain events do not name a vendor's query language."
```

---

### Task 9: `IGraphSchemaProvider` — chặn `Neo4jGraph` rò ra AI layer

Sửa #4 (concrete DB client trong signature của Layer 5) và **bug #18** (I/O đồng bộ chặn event loop).

**Files:**
- Create: `src/features/knowledge_graph/domain/interfaces/graph_schema_provider.py`
- Create: `src/features/knowledge_graph/infrastructure/repositories/neo4j_schema_provider.py`
- Test: `tests/features/knowledge_graph/infrastructure/repositories/test_neo4j_schema_provider.py`

**Interfaces:**
- Consumes: `settings` từ `src.core.config`.
- Produces:
  - `IGraphSchemaProvider.get_schema() -> str`
  - `Neo4jSchemaProvider()` implements `IGraphSchemaProvider`

- [ ] **Step 1: Tạo interface**

Tạo `src/features/knowledge_graph/domain/interfaces/graph_schema_provider.py`:

```python
"""Interface chuẩn cho việc lấy schema đồ thị."""
import abc


class IGraphSchemaProvider(abc.ABC):
    """Cung cấp schema đồ thị để đưa vào prompt sinh câu truy vấn."""

    @abc.abstractmethod
    async def get_schema(self) -> str:
        """Lấy schema đồ thị hiện tại.

        Returns:
            str: Mô tả schema dạng văn bản, sẵn sàng nhét vào prompt.
        """
        ...
```

- [ ] **Step 2: Viết integration test thất bại**

Tạo `tests/features/knowledge_graph/infrastructure/repositories/test_neo4j_schema_provider.py`:

```python
import asyncio

import pytest

from src.features.knowledge_graph.domain.interfaces.graph_schema_provider import (
    IGraphSchemaProvider,
)
from src.features.knowledge_graph.infrastructure.repositories.neo4j_schema_provider import (
    Neo4jSchemaProvider,
)


def test_neo4j_schema_provider_implements_the_domain_interface():
    assert issubclass(Neo4jSchemaProvider, IGraphSchemaProvider)


async def test_get_schema_does_not_block_the_event_loop():
    """Bug #18: bản cũ gọi `graph.refresh_schema()` — I/O đồng bộ — ngay trong
    async node, chặn toàn bộ event loop mỗi lượt chat. Test chứng minh loop
    vẫn chạy được task khác trong lúc chờ schema."""
    ticks = []

    class SlowSyncGraph:
        schema = "(:Technology)-[:BUILT_ON]->(:Technology)"

        def refresh_schema(self):
            import time
            time.sleep(0.2)

    provider = Neo4jSchemaProvider.__new__(Neo4jSchemaProvider)
    provider._graph = SlowSyncGraph()

    async def ticker():
        for _ in range(10):
            ticks.append(1)
            await asyncio.sleep(0.01)

    schema, _ = await asyncio.gather(provider.get_schema(), ticker())

    assert schema == "(:Technology)-[:BUILT_ON]->(:Technology)"
    # Nếu refresh_schema chặn loop, ticker không tick được lần nào trong 0.2s.
    assert len(ticks) == 10


@pytest.mark.integration
async def test_get_schema_returns_real_schema_from_neo4j():
    provider = Neo4jSchemaProvider()

    schema = await provider.get_schema()

    assert isinstance(schema, str)
```

- [ ] **Step 3: Chạy test để xác nhận FAIL**

Run: `uv run pytest tests/features/knowledge_graph/infrastructure/repositories/test_neo4j_schema_provider.py -m "not integration" -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src...neo4j_schema_provider'`

- [ ] **Step 4: Tạo `Neo4jSchemaProvider`**

Tạo `src/features/knowledge_graph/infrastructure/repositories/neo4j_schema_provider.py`:

```python
"""Hiện thực IGraphSchemaProvider bằng langchain_neo4j.Neo4jGraph."""
import asyncio

from langchain_neo4j import Neo4jGraph

from src.core.config import settings
from src.features.knowledge_graph.domain.interfaces.graph_schema_provider import (
    IGraphSchemaProvider,
)


class Neo4jSchemaProvider(IGraphSchemaProvider):
    """Bọc `Neo4jGraph` để client hạ tầng không lọt ra AI layer.

    Layer 5 (AI) được phép biết LangChain/LangGraph, nhưng không được phép
    biết DB client. Trước đây `Neo4jGraph` xuất hiện thẳng trong signature của
    `create_chat_graph_agent` và `LangGraphChatService.__init__` (#4).
    """

    def __init__(self) -> None:
        """Dựng client Neo4j dùng cấu hình tập trung."""
        self._graph = Neo4jGraph(
            url=settings.NEO4J_URI,
            username=settings.NEO4J_USERNAME,
            password=settings.NEO4J_PASSWORD,
        )

    async def get_schema(self) -> str:
        """Refresh và trả về schema đồ thị.

        `Neo4jGraph.refresh_schema()` là I/O **đồng bộ**. Gọi trực tiếp trong
        coroutine sẽ chặn event loop — kể cả các request đang chạy song song —
        trong suốt thời gian chờ Neo4j (bug #18). `asyncio.to_thread` đẩy việc
        đó ra thread pool.

        Returns:
            str: Mô tả schema dạng văn bản.
        """
        await asyncio.to_thread(self._graph.refresh_schema)
        return self._graph.schema
```

- [ ] **Step 5: Chạy test để xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/infrastructure/repositories/test_neo4j_schema_provider.py -m "not integration" -v`
Expected: PASS — 2 passed, 1 deselected

Nếu marker `integration` chưa khai báo, pytest in warning `PytestUnknownMarkWarning`. Task 13 khai báo nó. Warning không làm fail test.

- [ ] **Step 6: Chạy toàn bộ suite để bắt hồi quy**

Run: `uv run pytest -m "not integration" -v --ignore=tests/features/knowledge_graph/ai/providers/test_langgraph_chat_service.py`
Expected: PASS. Bỏ qua `test_langgraph_chat_service.py` vì nó cần Neo4j + Mongo thật; Task 13 đánh dấu nó đúng cách.

- [ ] **Step 7: Commit**

```bash
git add src/features/knowledge_graph/domain/interfaces/graph_schema_provider.py src/features/knowledge_graph/infrastructure/repositories/neo4j_schema_provider.py tests/features/knowledge_graph/infrastructure/repositories/test_neo4j_schema_provider.py
git commit -m "feat(chat): IGraphSchemaProvider wraps Neo4jGraph off the AI layer

- #4: Neo4jGraph, an infrastructure DB client, appeared directly in
  create_chat_graph_agent and LangGraphChatService.__init__ signatures.
- #18: refresh_schema() is sync I/O and was called inside an async node,
  blocking the event loop on every chat turn. Now wrapped in
  asyncio.to_thread, with a test proving the loop keeps running."
```

---

### Task 10: `chat_nodes` và `chat_state` — interface hoá, dùng `CypherQuery`

Hoàn tất #4, #11, #18 ở tầng node.

**Files:**
- Modify: `src/features/knowledge_graph/ai/agents/langgraph/chat_state.py`
- Modify: `src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py`
- Modify: `tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py`

**Interfaces:**
- Consumes: `CypherQuery` (Task 7), `IGraphSchemaProvider` (Task 9), `IReadOnlyGraphQuery` (đã có), `GraphQueryError` (đã có).
- Produces:
  - `ChatGraphState` với `cypher_query: CypherQuery` (đổi từ `str`)
  - `condense_question_node(state, llm: BaseChatModel) -> Dict[str, Any]` — không đổi
  - `generate_cypher_node(state, llm: BaseChatModel, schema_provider: IGraphSchemaProvider) -> Dict[str, Any]` — **đổi tham số** `graph` → `schema_provider`
  - `execute_cypher_node(state, read_only_service: IReadOnlyGraphQuery) -> Dict[str, Any]`
  - `_extract_cypher(raw: str) -> str` — giữ nguyên
  - `_assert_read_only`, `FORBIDDEN_KEYWORDS`, `FORBIDDEN_PATTERNS` — **bị xoá khỏi node**, đã chuyển sang `CypherQuery`

- [ ] **Step 1: Cập nhật `chat_state.py`**

Ghi đè `src/features/knowledge_graph/ai/agents/langgraph/chat_state.py`:

```python
"""Trạng thái luồng hỏi-đáp Text-to-Cypher đa lượt trong LangGraph."""
from typing import Annotated, Any, Dict, List

from langgraph.graph.message import add_messages
from typing_extensions import TypedDict

from src.features.knowledge_graph.domain.entities.cypher_query import CypherQuery


class ChatGraphState(TypedDict):
    """State cho luồng condense → generate → execute → synthesize.

    Attributes:
        messages (list): Lịch sử hội thoại, gộp qua reducer `add_messages`.
        standalone_question (str): Câu hỏi đã viết lại thành độc lập ngữ cảnh.
        cypher_query (CypherQuery): Câu truy vấn đã được validate chỉ-đọc.
        query_result (List[Dict[str, Any]]): Kết quả thô từ database.
    """
    messages: Annotated[list, add_messages]
    standalone_question: str
    cypher_query: CypherQuery
    query_result: List[Dict[str, Any]]
```

- [ ] **Step 2: Cập nhật test hiện có cho `generate_cypher_node` và `execute_cypher_node`**

Trong `tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py`:

Thay import ở đầu file:

```python
import pytest
from langchain_core.messages import HumanMessage, AIMessage, AIMessageChunk
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from src.features.knowledge_graph.ai.agents.langgraph.chat_nodes import (
    condense_question_node, generate_cypher_node, _extract_cypher, execute_cypher_node, synthesize_answer_node,
)
from src.features.knowledge_graph.domain.entities.cypher_query import CypherQuery
from src.features.knowledge_graph.domain.exceptions import GraphQueryError
```

Thay `class FakeQaGraph` (hai chỗ, dòng ~40 và trong `test_generate_cypher_node_extracts_cypher_from_list_shaped_content`) bằng:

```python
class FakeSchemaProvider:
    """Thay Neo4jGraph — node chỉ được biết interface IGraphSchemaProvider."""

    def __init__(self):
        self.schema_calls = 0

    async def get_schema(self):
        self.schema_calls += 1
        return "(:Technology)-[:BUILT_ON]->(:Technology)"
```

Thay `test_generate_cypher_node_uses_schema_and_standalone_question`:

```python
async def test_generate_cypher_node_uses_schema_and_standalone_question():
    llm = GenericFakeChatModel(messages=iter([AIMessageChunk(content="```cypher\nMATCH (n) RETURN n\n```")]))
    schema_provider = FakeSchemaProvider()
    state = {"standalone_question": "Kubeflow chạy trên nền tảng nào?"}

    result = await generate_cypher_node(state, llm=llm, schema_provider=schema_provider)

    assert result == {"cypher_query": CypherQuery(text="MATCH (n) RETURN n")}
    assert schema_provider.schema_calls == 1
```

Thay `test_generate_cypher_node_extracts_cypher_from_list_shaped_content`:

```python
async def test_generate_cypher_node_extracts_cypher_from_list_shaped_content():
    llm = GenericFakeChatModel(messages=iter([
        AIMessage(content=_list_shaped("```cypher\nMATCH (n) RETURN n\n```"), id="cypher-1"),
    ]))
    state = {"standalone_question": "Kubeflow chạy trên nền tảng nào?"}

    result = await generate_cypher_node(state, llm=llm, schema_provider=FakeSchemaProvider())

    assert result == {"cypher_query": CypherQuery(text="MATCH (n) RETURN n")}
    assert isinstance(result["cypher_query"].text, str)
```

Thêm test mới chứng minh validation xảy ra ngay khi sinh:

```python
async def test_generate_cypher_node_rejects_write_query_at_construction_time():
    """Rule chỉ-đọc nằm trong CypherQuery, nên câu lệnh ghi bị chặn ngay lúc
    sinh — không cần node nhớ gọi hàm kiểm tra nào."""
    llm = GenericFakeChatModel(messages=iter([AIMessageChunk(content="DETACH DELETE (n)")]))

    with pytest.raises(GraphQueryError):
        await generate_cypher_node(
            {"standalone_question": "xoá hết đi"}, llm=llm, schema_provider=FakeSchemaProvider()
        )
```

Thay `test_execute_cypher_node_passes_through_read_query`:

```python
async def test_execute_cypher_node_passes_through_read_query():
    service = FakeReadOnlyService(rows=[{"n": "Kubeflow"}])
    state = {"cypher_query": CypherQuery(text="MATCH (n) RETURN n")}

    result = await execute_cypher_node(state, read_only_service=service)

    assert result == {"query_result": [{"n": "Kubeflow"}]}
    assert service.received_queries == ["MATCH (n) RETURN n"]
```

**Xoá** hai test `test_execute_cypher_node_blocks_write_keywords_before_calling_service` và `test_execute_cypher_node_blocks_apoc_write_procedures_and_load_csv` — cùng bộ assertion đó giờ nằm ở `tests/features/knowledge_graph/domain/test_cypher_query.py` (Task 7), đúng tầng chịu trách nhiệm. Không mất coverage.

- [ ] **Step 3: Chạy test để xác nhận FAIL**

Run: `uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py -v`
Expected: FAIL — `generate_cypher_node() got an unexpected keyword argument 'schema_provider'`

- [ ] **Step 4: Ghi đè `chat_nodes.py`**

```python
"""Các node của LangGraph workflow hỏi-đáp Text-to-Cypher.

Mọi dependency đi qua interface ở `domain/interfaces/`. Layer này được phép
biết LangChain (`BaseChatModel` là abstract base của LangChain), nhưng không
được phép biết DB client — schema đến từ `IGraphSchemaProvider`.
"""
import json
import re
from typing import Any, Dict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.prompts import ChatPromptTemplate
from langgraph.constants import TAG_NOSTREAM

from src.core.logging import logger
from src.features.knowledge_graph.ai.agents.langgraph.chat_state import ChatGraphState
from src.features.knowledge_graph.domain.entities.cypher_query import CypherQuery
from src.features.knowledge_graph.domain.interfaces.graph_schema_provider import (
    IGraphSchemaProvider,
)
from src.features.knowledge_graph.domain.interfaces.read_only_graph_query import (
    IReadOnlyGraphQuery,
)

CONDENSE_SYSTEM_PROMPT = (
    "Bạn viết lại câu hỏi hiện tại của người dùng thành một câu hỏi độc lập, đầy đủ ngữ cảnh, "
    "không phụ thuộc vào lịch sử hội thoại phía trên. Nếu câu hỏi hiện tại đã rõ ràng và không "
    "cần ngữ cảnh, trả về nguyên văn câu hỏi đó. Chỉ trả về câu hỏi, không giải thích thêm."
)


async def condense_question_node(state: ChatGraphState, llm: BaseChatModel) -> Dict[str, Any]:
    """Node 1: Viết lại câu hỏi hiện tại thành câu hỏi độc lập.

    Args:
        state (ChatGraphState): State hiện tại, cần `messages`.
        llm (BaseChatModel): Model dùng để viết lại. Không được stream ra client.

    Returns:
        Dict[str, Any]: Cập nhật `standalone_question`.
    """
    messages = state["messages"]
    current_question = messages[-1].text

    if len(messages) <= 1:
        return {"standalone_question": current_question}

    history_text = "\n".join(f"{m.type}: {m.text}" for m in messages[:-1])
    prompt = ChatPromptTemplate.from_messages([
        ("system", CONDENSE_SYSTEM_PROMPT),
        ("human", "Lịch sử hội thoại:\n{history}\n\nCâu hỏi hiện tại: {question}"),
    ])
    chain = prompt | llm.with_config(tags=[TAG_NOSTREAM])
    result = await chain.ainvoke({"history": history_text, "question": current_question})
    logger.info(f"[condense_question] '{current_question}' -> '{result.text}'")
    return {"standalone_question": result.text}


CYPHER_SYSTEM_PROMPT = (
    "Bạn là chuyên gia Cypher cho Neo4j. Dựa vào schema đồ thị dưới đây, hãy viết MỘT câu lệnh "
    "Cypher CHỈ ĐỌC (không dùng CREATE, MERGE, DELETE, SET, REMOVE, DROP) để trả lời câu hỏi. "
    "Chỉ trả về câu lệnh Cypher, không giải thích thêm, không bọc trong markdown nếu không cần thiết.\n\n"
    "Schema:\n{schema}"
)


def _extract_cypher(raw: str) -> str:
    """Bóc câu lệnh Cypher khỏi output LLM, bỏ markdown fence nếu có.

    Args:
        raw (str): Chuỗi thô do LLM trả về.

    Returns:
        str: Câu lệnh Cypher đã làm sạch.
    """
    match = re.search(r"```(?:cypher)?\s*(.*?)```", raw, re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else raw.strip()


async def generate_cypher_node(
    state: ChatGraphState,
    llm: BaseChatModel,
    schema_provider: IGraphSchemaProvider,
) -> Dict[str, Any]:
    """Node 2: Sinh câu Cypher từ câu hỏi độc lập, dựa trên schema hiện tại.

    Args:
        state (ChatGraphState): State hiện tại, cần `standalone_question`.
        llm (BaseChatModel): Model sinh Cypher. Không được stream ra client.
        schema_provider (IGraphSchemaProvider): Interface lấy schema đồ thị.

    Raises:
        GraphQueryError: Khi LLM sinh ra câu lệnh ghi — `CypherQuery` validate
            ngay lúc khởi tạo, nên node không cần gọi hàm kiểm tra riêng.

    Returns:
        Dict[str, Any]: Cập nhật `cypher_query` với một `CypherQuery` đã validate.
    """
    schema = await schema_provider.get_schema()
    prompt = ChatPromptTemplate.from_messages([
        ("system", CYPHER_SYSTEM_PROMPT),
        ("human", "{question}"),
    ])
    chain = prompt | llm.with_config(tags=[TAG_NOSTREAM])
    result = await chain.ainvoke({"schema": schema, "question": state["standalone_question"]})
    cypher = CypherQuery(text=_extract_cypher(result.text))
    logger.info(f"[generate_cypher] {cypher.text}")
    return {"cypher_query": cypher}


async def execute_cypher_node(
    state: ChatGraphState, read_only_service: IReadOnlyGraphQuery
) -> Dict[str, Any]:
    """Node 3: Thực thi câu truy vấn chỉ-đọc.

    Không còn kiểm tra từ khoá ghi ở đây: `state["cypher_query"]` là một
    `CypherQuery`, và loại đó không thể tồn tại nếu chứa câu lệnh ghi.

    Args:
        state (ChatGraphState): State hiện tại, cần `cypher_query`.
        read_only_service (IReadOnlyGraphQuery): Interface truy vấn chỉ-đọc.

    Raises:
        GraphQueryError: Khi database từ chối câu lệnh.

    Returns:
        Dict[str, Any]: Cập nhật `query_result`.
    """
    cypher = state["cypher_query"]
    result = await read_only_service.run_read_query(cypher.text)
    return {"query_result": result}


SYNTHESIZE_SYSTEM_PROMPT = (
    "Bạn trả lời câu hỏi của người dùng bằng tiếng Việt, dựa trên kết quả truy vấn Cypher dưới đây. "
    "Nếu kết quả rỗng, trả lời rằng không tìm thấy thông tin phù hợp trong Knowledge Graph."
)


async def synthesize_answer_node(state: ChatGraphState, llm: BaseChatModel) -> Dict[str, Any]:
    """Node 4: Tổng hợp câu trả lời tự nhiên. Node DUY NHẤT được stream ra client.

    Args:
        state (ChatGraphState): State hiện tại, cần `standalone_question` và `query_result`.
        llm (BaseChatModel): Model sinh câu trả lời.

    Returns:
        Dict[str, Any]: Cập nhật `messages` với một `AIMessage`.
    """
    prompt = ChatPromptTemplate.from_messages([
        ("system", SYNTHESIZE_SYSTEM_PROMPT),
        ("human", "Câu hỏi: {question}\n\nKết quả truy vấn (JSON): {result}"),
    ])
    chain = prompt | llm
    response = await chain.ainvoke({
        "question": state["standalone_question"],
        "result": json.dumps(state["query_result"], ensure_ascii=False),
    })
    return {"messages": [AIMessage(content=response.text, id=response.id)]}
```

- [ ] **Step 5: Chạy test để xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py -v`
Expected: PASS — tất cả xanh, gồm test mới `test_generate_cypher_node_rejects_write_query_at_construction_time`

- [ ] **Step 6: Xác nhận `_assert_read_only` không còn tồn tại**

Run: `grep -rn "_assert_read_only\|FORBIDDEN_KEYWORDS" src/features/knowledge_graph/ai`
Expected: không có output (exit code 1) — rule đã chuyển hết sang `domain/entities/cypher_query.py`

- [ ] **Step 7: Chạy toàn bộ suite để bắt hồi quy**

Run: `uv run pytest -m "not integration" -v --ignore=tests/features/knowledge_graph/ai/providers/test_langgraph_chat_service.py`
Expected: PASS. Bỏ qua `test_langgraph_chat_service.py` vì nó cần Neo4j + Mongo thật; Task 13 đánh dấu nó đúng cách.

- [ ] **Step 8: Commit**

```bash
git add -A src/features/knowledge_graph/ai/agents tests/features/knowledge_graph/ai/agents
git commit -m "refactor(chat): nodes take IGraphSchemaProvider and produce CypherQuery

- #4: generate_cypher_node no longer receives a Neo4jGraph.
- #11: _assert_read_only and the keyword tables are gone from the node
  layer; validation lives in CypherQuery. The two node tests covering
  blocked keywords move to the domain test, the tier that owns the rule.
- #18: schema now comes from an awaited provider instead of a sync
  refresh_schema() call inside the coroutine."
```

---

### Task 11: `chat_graph` và `LangGraphChatService` — typed events, đổi tên interface

Hoàn tất #3 và #4 ở tầng service, đổi `IGraphQAService` → `IGraphQuestionAnswerer`.

**Files:**
- Create: `src/features/knowledge_graph/domain/interfaces/graph_question_answerer.py`
- Delete: `src/features/knowledge_graph/domain/interfaces/graph_qa_service.py`
- Modify: `src/features/knowledge_graph/ai/agents/langgraph/chat_graph.py`
- Modify: `src/features/knowledge_graph/ai/providers/langgraph_chat_service.py`
- Modify: `tests/features/knowledge_graph/ai/agents/langgraph/test_chat_graph.py`

**Interfaces:**
- Consumes: `ChatEvent`, `TokenEvent`, `CitationEvent`, `DoneEvent`, `ErrorEvent`, `ChatMessage` (Task 8); `IGraphSchemaProvider` (Task 9); `CypherQuery` (Task 7); nodes (Task 10).
- Produces:
  - `IGraphQuestionAnswerer.stream_answer(thread_id: str, question: str) -> AsyncIterator[ChatEvent]`
  - `IGraphQuestionAnswerer.get_history(thread_id: str) -> List[ChatMessage]`
  - `create_chat_graph_agent(llm: BaseChatModel, schema_provider: IGraphSchemaProvider, read_only_service: IReadOnlyGraphQuery, checkpointer=None)` — **đổi tham số** `qa_graph` → `schema_provider`
  - `LangGraphChatService(llm, schema_provider, read_only_service)` implements `IGraphQuestionAnswerer`

- [ ] **Step 1: Tạo interface mới**

Tạo `src/features/knowledge_graph/domain/interfaces/graph_question_answerer.py`:

```python
"""Interface chuẩn cho dịch vụ hỏi đáp trên Knowledge Graph."""
import abc
from typing import AsyncIterator, List

from src.features.knowledge_graph.domain.entities.chat_event import ChatEvent
from src.features.knowledge_graph.domain.entities.chat_message import ChatMessage


class IGraphQuestionAnswerer(abc.ABC):
    """Dịch vụ hỏi đáp streaming, có nhớ hội thoại, trên Knowledge Graph.

    Tên tránh viết tắt "QA" vì nó mơ hồ (Question Answering hay Quality
    Assurance). Giữ chữ "Graph" vì đồ thị là domain concept của feature này,
    không phải chi tiết vendor — tên vendor chỉ xuất hiện ở implementation.
    """

    @abc.abstractmethod
    def stream_answer(self, thread_id: str, question: str) -> AsyncIterator[ChatEvent]:
        """Trả lời câu hỏi dạng streaming.

        Args:
            thread_id (str): Định danh phiên hội thoại.
            question (str): Câu hỏi tự nhiên của người dùng.

        Yields:
            ChatEvent: `TokenEvent` nhiều lần, rồi `CitationEvent`, rồi
                `DoneEvent`. Hoặc `ErrorEvent` nếu thất bại.
        """
        ...

    @abc.abstractmethod
    async def get_history(self, thread_id: str) -> List[ChatMessage]:
        """Lấy lại toàn bộ lịch sử hội thoại đã lưu.

        Args:
            thread_id (str): Định danh phiên hội thoại.

        Returns:
            List[ChatMessage]: Lịch sử theo thứ tự thời gian.
        """
        ...
```

- [ ] **Step 2: KHÔNG xoá `graph_qa_service.py` ở task này**

`application/use_cases/chat_graph.py` và `presentation/di_container.py` vẫn import `IGraphQAService`. Xoá bây giờ làm vỡ import và `test_app_boot.py` đỏ suốt Task 11, vi phạm Global Constraint "test xanh mỗi bước". File cũ được xoá ở **Task 12**, cùng lúc `chat_graph.py` use case bị xoá và `di_container.py` được viết lại.

Hai interface cùng tồn tại tạm thời trong Task 11. Đó là chủ ý.

- [ ] **Step 3: Cập nhật test `test_chat_graph.py`**

Thay `class FakeQaGraph` bằng `FakeSchemaProvider`, và đổi tham số khi gọi:

```python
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


class FakeSchemaProvider:
    async def get_schema(self):
        return "(:Technology)-[:BUILT_ON]->(:Technology)"


async def test_chat_graph_streams_only_synthesize_answer_tokens():
    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content="MATCH (n) RETURN n"),          # generate_cypher
        AIMessageChunk(content="Kubeflow chạy trên Kubernetes."),  # synthesize_answer
    ]))
    read_only_service = FakeReadOnlyService(rows=[{"n": "Kubeflow"}])
    agent = create_chat_graph_agent(
        llm=llm, schema_provider=FakeSchemaProvider(), read_only_service=read_only_service
    )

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
        llm=llm,
        schema_provider=FakeSchemaProvider(),
        read_only_service=read_only_service,
        checkpointer=checkpointer,
    )
    config = {"configurable": {"thread_id": "test-thread-2"}}

    await agent.ainvoke({"messages": [HumanMessage(content="Kubeflow chạy trên gì?")]}, config)
    await agent.ainvoke({"messages": [HumanMessage(content="còn cái đó thì sao?")]}, config)

    state = await agent.aget_state(config)
    assert len(state.values["messages"]) == 4  # 2 human + 2 ai
```

- [ ] **Step 4: Chạy test để xác nhận FAIL**

Run: `uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/test_chat_graph.py -v`
Expected: FAIL — `create_chat_graph_agent() got an unexpected keyword argument 'schema_provider'`

- [ ] **Step 5: Ghi đè `chat_graph.py`**

```python
"""Dựng và biên dịch LangGraph workflow hỏi-đáp Text-to-Cypher đa lượt."""
import functools

from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, START, StateGraph

from src.features.knowledge_graph.ai.agents.langgraph.chat_nodes import (
    condense_question_node,
    execute_cypher_node,
    generate_cypher_node,
    synthesize_answer_node,
)
from src.features.knowledge_graph.ai.agents.langgraph.chat_state import ChatGraphState
from src.features.knowledge_graph.domain.interfaces.graph_schema_provider import (
    IGraphSchemaProvider,
)
from src.features.knowledge_graph.domain.interfaces.read_only_graph_query import (
    IReadOnlyGraphQuery,
)


def create_chat_graph_agent(
    llm: BaseChatModel,
    schema_provider: IGraphSchemaProvider,
    read_only_service: IReadOnlyGraphQuery,
    checkpointer=None,
):
    """Tạo và biên dịch workflow condense → generate → execute → synthesize.

    Args:
        llm (BaseChatModel): Model dùng cho cả bốn node.
        schema_provider (IGraphSchemaProvider): Interface lấy schema đồ thị.
        read_only_service (IReadOnlyGraphQuery): Interface truy vấn chỉ-đọc.
        checkpointer: Checkpointer LangGraph để nhớ hội thoại. `None` nghĩa là
            không nhớ giữa các lượt.

    Returns:
        CompiledStateGraph: Workflow đã biên dịch.
    """
    workflow = StateGraph(ChatGraphState)

    workflow.add_node("condense_question", functools.partial(condense_question_node, llm=llm))
    workflow.add_node(
        "generate_cypher",
        functools.partial(generate_cypher_node, llm=llm, schema_provider=schema_provider),
    )
    workflow.add_node(
        "execute_cypher",
        functools.partial(execute_cypher_node, read_only_service=read_only_service),
    )
    workflow.add_node("synthesize_answer", functools.partial(synthesize_answer_node, llm=llm))

    workflow.add_edge(START, "condense_question")
    workflow.add_edge("condense_question", "generate_cypher")
    workflow.add_edge("generate_cypher", "execute_cypher")
    workflow.add_edge("execute_cypher", "synthesize_answer")
    workflow.add_edge("synthesize_answer", END)

    return workflow.compile(checkpointer=checkpointer)
```

- [ ] **Step 6: Ghi đè `langgraph_chat_service.py`**

Chỉ đổi phần signature, import và map event. **Giữ nguyên nguyên văn** khối `_ensure_agent` cùng toàn bộ comment giải thích `MongoDBSaver`.

```python
"""Hiện thực IGraphQuestionAnswerer bằng LangGraph + checkpoint MongoDB."""
import asyncio
from typing import AsyncIterator, List

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.mongodb import MongoDBSaver

from src.core.config import settings
from src.core.logging import logger
from src.features.knowledge_graph.ai.agents.langgraph.chat_graph import create_chat_graph_agent
from src.features.knowledge_graph.domain.entities.chat_event import (
    ChatEvent,
    CitationEvent,
    DoneEvent,
    ErrorEvent,
    TokenEvent,
)
from src.features.knowledge_graph.domain.entities.chat_message import ChatMessage
from src.features.knowledge_graph.domain.exceptions import GraphQueryError
from src.features.knowledge_graph.domain.interfaces.graph_question_answerer import (
    IGraphQuestionAnswerer,
)
from src.features.knowledge_graph.domain.interfaces.graph_schema_provider import (
    IGraphSchemaProvider,
)
from src.features.knowledge_graph.domain.interfaces.read_only_graph_query import (
    IReadOnlyGraphQuery,
)


class LangGraphChatService(IGraphQuestionAnswerer):
    """Chat QA service dùng LangGraph state machine + checkpoint Mongo cho bộ nhớ hội thoại.

    Lưu ý: bản `langgraph-checkpoint-mongodb` được cài (>=0.4.0) không còn cung cấp
    `AsyncMongoDBSaver` (module `langgraph.checkpoint.mongodb.aio` đã bị gỡ) — chỉ còn
    `MongoDBSaver` với các phương thức async (`aget_tuple`, `aput`, ...) chạy sync qua
    thread executor nội bộ. `from_conn_string` do đó là một sync `@contextmanager`, nên
    ta mở nó bằng `__enter__()` thường (không phải `__aenter__()`), và tự đẩy lệnh gọi
    đó ra thread pool qua `asyncio.to_thread` (xem `_ensure_agent`) để không chặn event
    loop bằng I/O đồng bộ của pymongo.
    """

    def __init__(
        self,
        llm: BaseChatModel,
        schema_provider: IGraphSchemaProvider,
        read_only_service: IReadOnlyGraphQuery,
    ) -> None:
        """Khởi tạo service.

        Args:
            llm (BaseChatModel): Model dùng cho các node.
            schema_provider (IGraphSchemaProvider): Interface lấy schema đồ thị.
            read_only_service (IReadOnlyGraphQuery): Interface truy vấn chỉ-đọc.
        """
        self._llm = llm
        self._schema_provider = schema_provider
        self._read_only_service = read_only_service
        self._checkpointer_cm = MongoDBSaver.from_conn_string(settings.MONGODB_URI)
        self._checkpointer = None
        self._agent = None
        # Chỉ cần cho lần khởi tạo đầu tiên: bảo vệ đoạn có `await` (mở checkpointer trong
        # thread riêng) khỏi bị hai lệnh gọi đầu tiên chạy đồng thời cùng khởi tạo trùng lặp.
        self._init_lock = asyncio.Lock()

    async def _ensure_agent(self):
        # Mở checkpointer Mongo một lần, sống theo vòng đời của process (không gọi __exit__
        # tường minh — chấp nhận được vì service này là singleton sống suốt vòng đời app,
        # giống connection pool).
        #
        # `MongoDBSaver.from_conn_string(...).__enter__()` thực hiện I/O đồng bộ (kết nối
        # pymongo + `_create_saver_indexes` gọi `list_indexes()`/`create_index()` trên cả hai
        # collection). Chạy trực tiếp trong coroutine này sẽ chặn (block) toàn bộ event loop —
        # kể cả các request khác đang chạy — trong lúc chờ Mongo. Dùng `asyncio.to_thread` để
        # đẩy việc này ra thread pool, không chặn loop.
        #
        # Vì bước trên có `await`, việc kiểm tra `self._agent is None` và gán không còn là một
        # khối nguyên tử nữa — hai lệnh gọi đầu tiên chạy đồng thời có thể cùng vượt qua kiểm
        # tra rồi cùng mở checkpointer. `_init_lock` (double-checked locking) ngăn việc đó mà
        # không phải khoá các lệnh gọi sau này (khi `_agent` đã sẵn sàng, không cần vào lock).
        if self._agent is None:
            async with self._init_lock:
                if self._agent is None:
                    self._checkpointer = await asyncio.to_thread(self._checkpointer_cm.__enter__)
                    self._agent = create_chat_graph_agent(
                        llm=self._llm,
                        schema_provider=self._schema_provider,
                        read_only_service=self._read_only_service,
                        checkpointer=self._checkpointer,
                    )
        return self._agent

    async def stream_answer(self, thread_id: str, question: str) -> AsyncIterator[ChatEvent]:
        """Trả lời câu hỏi dạng streaming, phát ra typed event.

        Args:
            thread_id (str): Định danh phiên hội thoại.
            question (str): Câu hỏi tự nhiên.

        Yields:
            ChatEvent: `TokenEvent` nhiều lần, rồi `CitationEvent`, rồi
                `DoneEvent`. Hoặc `ErrorEvent` nếu thất bại.
        """
        config = {"configurable": {"thread_id": thread_id}}
        try:
            agent = await self._ensure_agent()
            async for chunk, meta in agent.astream(
                {"messages": [HumanMessage(content=question)]},
                config,
                stream_mode="messages",
            ):
                if meta.get("langgraph_node") == "synthesize_answer" and chunk.text:
                    yield TokenEvent(content=chunk.text)

            final_state = await agent.aget_state(config)
            values = final_state.values or {}
            cypher = values.get("cypher_query")
            yield CitationEvent(
                query=cypher.text if cypher is not None else "",
                rows=values.get("query_result", []),
            )
            yield DoneEvent()
        except GraphQueryError as e:
            logger.error(f"[LangGraphChatService] Lỗi truy vấn: {e}")
            yield ErrorEvent(message=str(e))
        except Exception as e:
            logger.error(f"[LangGraphChatService] Lỗi không xác định: {e}")
            yield ErrorEvent(message="Đã xảy ra lỗi khi xử lý câu hỏi.")

    async def get_history(self, thread_id: str) -> List[ChatMessage]:
        """Lấy lại lịch sử hội thoại từ checkpoint Mongo.

        Args:
            thread_id (str): Định danh phiên hội thoại.

        Returns:
            List[ChatMessage]: Lịch sử theo thứ tự thời gian.
        """
        agent = await self._ensure_agent()
        config = {"configurable": {"thread_id": thread_id}}
        state = await agent.aget_state(config)
        messages = (state.values or {}).get("messages", [])
        # `.text` (không phải `.content`) đảm bảo luôn nhận chuỗi phẳng, kể cả khi
        # message được lưu với content dạng list content-block (Gemini) thay vì string.
        return [ChatMessage(role=m.type, content=m.text) for m in messages]
```

- [ ] **Step 7: Chạy test graph để xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/ -v`
Expected: PASS

- [ ] **Step 8: Chạy toàn bộ test — phải xanh**

Run: `uv run pytest -m "not integration" -v --ignore=tests/features/knowledge_graph/ai/providers/test_langgraph_chat_service.py`
Expected: PASS, kể cả `test_app_boot.py`. Vì `graph_qa_service.py` vẫn còn nên không có import nào vỡ.

- [ ] **Step 9: Xác nhận ai còn dùng tên cũ**

Run: `grep -rln "IGraphQAService\|graph_qa_service" src`
Expected: 3 file — `domain/interfaces/graph_qa_service.py` (chính nó), `presentation/di_container.py` và `application/use_cases/chat_graph.py`. Cả ba biến mất ở Task 12.

- [ ] **Step 10: Commit**

```bash
git add -A src/features/knowledge_graph tests/features/knowledge_graph/ai
git commit -m "refactor(chat): typed ChatEvent stream, IGraphQuestionAnswerer

- #3: stream_answer yields TokenEvent/CitationEvent/DoneEvent/ErrorEvent
  instead of raw dicts; get_history returns List[ChatMessage].
- #4: create_chat_graph_agent and LangGraphChatService.__init__ take
  IGraphSchemaProvider, no longer a Neo4jGraph.
- Renames IGraphQAService -> IGraphQuestionAnswerer ('QA' is an ambiguous
  abbreviation). 'Graph' stays: it is the domain concept, not a vendor
  detail.
- MongoDBSaver checkpointer and its _ensure_agent workaround are kept
  verbatim, per spec section 2.3."
```

---

### Task 12: Tách hai UseCase, DI, controller, presenter

Sửa #1 (hai UseCase nhồi vào một class), #2 (trùng tên file), #14 (thiếu response schema).

**Files:**
- Create: `src/features/knowledge_graph/application/use_cases/ask_graph_question.py`
- Create: `src/features/knowledge_graph/application/use_cases/get_chat_history.py`
- Delete: `src/features/knowledge_graph/application/use_cases/chat_graph.py`
- Modify: `src/features/knowledge_graph/presentation/di_container.py`
- Modify: `src/features/knowledge_graph/presentation/presenters/http_kg_presenter.py`
- Modify: `src/features/knowledge_graph/presentation/controllers/http_kg_controller.py`
- Test: `tests/features/knowledge_graph/application/use_cases/test_ask_graph_question.py`
- Test: `tests/features/knowledge_graph/application/use_cases/test_get_chat_history.py`
- Modify: `tests/features/knowledge_graph/presentation/controllers/test_http_kg_controller_chat.py`
- Create: `tests/features/knowledge_graph/application/__init__.py`, `tests/features/knowledge_graph/application/use_cases/__init__.py`

**Interfaces:**
- Consumes: `IGraphQuestionAnswerer` (Task 11), `ChatEvent` và các event cụ thể (Task 8), `ChatMessage` (Task 8), `Neo4jSchemaProvider` (Task 9), `Neo4jReadOnlyQueryService` (không đổi), `LangGraphChatService` (Task 11).
- Produces:
  - `AskGraphQuestionCommand(thread_id: str, question: str)`
  - `AskGraphQuestionUseCase(question_answerer: IGraphQuestionAnswerer).execute(command) -> AsyncIterator[ChatEvent]`
  - `GetChatHistoryCommand(thread_id: str)`
  - `GetChatHistoryUseCase(question_answerer: IGraphQuestionAnswerer).execute(command) -> List[ChatMessage]`
  - `chat_event_to_wire(event: ChatEvent) -> dict`
  - `ChatMessageResponse(role: str, content: str)`, `ChatHistoryResponse(thread_id: str, messages: List[ChatMessageResponse])`
  - `KGContainer.ask_question_use_case`, `KGContainer.get_history_use_case` — provider `Factory`

- [ ] **Step 1: Tạo package test**

```bash
mkdir -p tests/features/knowledge_graph/application/use_cases
touch tests/features/knowledge_graph/application/__init__.py
touch tests/features/knowledge_graph/application/use_cases/__init__.py
```

- [ ] **Step 2: Viết UseCase test thất bại**

Tạo `tests/features/knowledge_graph/application/use_cases/test_ask_graph_question.py`:

```python
import pytest

from src.features.knowledge_graph.application.use_cases.ask_graph_question import (
    AskGraphQuestionCommand,
    AskGraphQuestionUseCase,
)
from src.features.knowledge_graph.domain.entities.chat_event import (
    CitationEvent,
    DoneEvent,
    ErrorEvent,
    TokenEvent,
)


class MockQuestionAnswerer:
    """Mock cho IGraphQuestionAnswerer — UseCase test không chạm LLM hay DB."""

    def __init__(self, events):
        self.events = events
        self.received_calls = []

    async def stream_answer(self, thread_id, question):
        self.received_calls.append((thread_id, question))
        for event in self.events:
            yield event

    async def get_history(self, thread_id):
        raise AssertionError("get_history không thuộc UseCase này")


@pytest.fixture
def valid_command() -> AskGraphQuestionCommand:
    return AskGraphQuestionCommand(thread_id="t-1", question="Kubeflow là gì?")


async def test_execute_forwards_every_event_in_order(valid_command):
    answerer = MockQuestionAnswerer(events=[
        TokenEvent(content="Kubeflow "),
        TokenEvent(content="là MLOps."),
        CitationEvent(query="MATCH (n) RETURN n", rows=[{"n": "Kubeflow"}]),
        DoneEvent(),
    ])
    use_case = AskGraphQuestionUseCase(question_answerer=answerer)

    events = [event async for event in use_case.execute(valid_command)]

    assert events == answerer.events


async def test_execute_passes_thread_id_and_question_from_command(valid_command):
    answerer = MockQuestionAnswerer(events=[DoneEvent()])
    use_case = AskGraphQuestionUseCase(question_answerer=answerer)

    [event async for event in use_case.execute(valid_command)]

    assert answerer.received_calls == [("t-1", "Kubeflow là gì?")]


async def test_execute_forwards_error_event_without_swallowing_it(valid_command):
    answerer = MockQuestionAnswerer(events=[ErrorEvent(message="Neo4j từ chối")])
    use_case = AskGraphQuestionUseCase(question_answerer=answerer)

    events = [event async for event in use_case.execute(valid_command)]

    assert events == [ErrorEvent(message="Neo4j từ chối")]
```

Tạo `tests/features/knowledge_graph/application/use_cases/test_get_chat_history.py`:

```python
import pytest

from src.features.knowledge_graph.application.use_cases.get_chat_history import (
    GetChatHistoryCommand,
    GetChatHistoryUseCase,
)
from src.features.knowledge_graph.domain.entities.chat_message import ChatMessage


class MockQuestionAnswerer:
    def __init__(self, messages):
        self.messages = messages
        self.received_thread_ids = []

    def stream_answer(self, thread_id, question):
        raise AssertionError("stream_answer không thuộc UseCase này")

    async def get_history(self, thread_id):
        self.received_thread_ids.append(thread_id)
        return self.messages


async def test_execute_returns_typed_chat_messages():
    answerer = MockQuestionAnswerer(messages=[
        ChatMessage(role="human", content="Kubeflow là gì?"),
        ChatMessage(role="ai", content="Là nền tảng MLOps."),
    ])
    use_case = GetChatHistoryUseCase(question_answerer=answerer)

    messages = await use_case.execute(GetChatHistoryCommand(thread_id="t-1"))

    assert all(isinstance(m, ChatMessage) for m in messages)
    assert [m.role for m in messages] == ["human", "ai"]
    assert answerer.received_thread_ids == ["t-1"]


async def test_execute_returns_empty_list_for_fresh_thread():
    answerer = MockQuestionAnswerer(messages=[])
    use_case = GetChatHistoryUseCase(question_answerer=answerer)

    messages = await use_case.execute(GetChatHistoryCommand(thread_id="brand-new"))

    assert messages == []


async def test_execute_takes_a_command_not_a_bare_string():
    """#1: bản cũ có `get_history(thread_id: str)` nằm chung class với
    `execute()` — hai UseCase nhồi vào một, và method thứ hai không có Command."""
    answerer = MockQuestionAnswerer(messages=[])
    use_case = GetChatHistoryUseCase(question_answerer=answerer)

    with pytest.raises(AttributeError):
        await use_case.execute("t-1")
```

- [ ] **Step 3: Chạy test để xác nhận FAIL**

Run: `uv run pytest tests/features/knowledge_graph/application/ -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src...ask_graph_question'`

- [ ] **Step 4: Tạo `ask_graph_question.py`**

```python
"""Use Case hỏi đáp trên Knowledge Graph."""
from dataclasses import dataclass
from typing import AsyncIterator

from src.core.logging import logger
from src.features.knowledge_graph.domain.entities.chat_event import ChatEvent
from src.features.knowledge_graph.domain.interfaces.graph_question_answerer import (
    IGraphQuestionAnswerer,
)


@dataclass
class AskGraphQuestionCommand:
    """Input payload cho Use Case hỏi đáp.

    Attributes:
        thread_id (str): Định danh phiên hội thoại, do client sinh và tái dùng.
        question (str): Câu hỏi tự nhiên cần tra cứu.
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
            ChatEvent: Event trả lời theo thứ tự dịch vụ phát ra.
        """
        logger.info(
            f"[AskGraphQuestion] thread={command.thread_id} question='{command.question}'"
        )
        async for event in self.question_answerer.stream_answer(
            command.thread_id, command.question
        ):
            yield event
```

- [ ] **Step 5: Tạo `get_chat_history.py`**

```python
"""Use Case lấy lại lịch sử hội thoại."""
from dataclasses import dataclass
from typing import List

from src.features.knowledge_graph.domain.entities.chat_message import ChatMessage
from src.features.knowledge_graph.domain.interfaces.graph_question_answerer import (
    IGraphQuestionAnswerer,
)


@dataclass
class GetChatHistoryCommand:
    """Input payload cho Use Case lấy lịch sử.

    Attributes:
        thread_id (str): Định danh phiên hội thoại cần lấy lại.
    """
    thread_id: str


@dataclass
class GetChatHistoryUseCase:
    """Boundary lấy lại lịch sử hội thoại đã lưu.

    Attributes:
        question_answerer (IGraphQuestionAnswerer): Dịch vụ giữ lịch sử.
    """
    question_answerer: IGraphQuestionAnswerer

    async def execute(self, command: GetChatHistoryCommand) -> List[ChatMessage]:
        """Trả toàn bộ lịch sử theo thread_id.

        Args:
            command (GetChatHistoryCommand): Payload từ controller.

        Returns:
            List[ChatMessage]: Lịch sử theo thứ tự thời gian.
        """
        return await self.question_answerer.get_history(command.thread_id)
```

- [ ] **Step 6: Xoá UseCase cũ**

```bash
git rm src/features/knowledge_graph/application/use_cases/chat_graph.py
```

Việc này sửa #2: `application/use_cases/chat_graph.py` trùng tên với `ai/agents/langgraph/chat_graph.py`, hai file khác layer cùng tên.

**Chưa xoá `graph_qa_service.py` ở đây** — `di_container.py` vẫn đang import nó cho tới Step 9. Xoá ở Step 11, sau khi container đã chuyển sang tên mới.

- [ ] **Step 7: Chạy UseCase test để xác nhận PASS**

Run: `uv run pytest tests/features/knowledge_graph/application/ -v`
Expected: PASS — 6 passed

- [ ] **Step 8: Cập nhật presenter — thêm response schema và hàm map wire**

Ghi đè `src/features/knowledge_graph/presentation/presenters/http_kg_presenter.py`:

```python
"""Pydantic schema và bộ chuyển đổi wire cho Knowledge Graph Chat API."""
from typing import Any, Dict, List

from pydantic import BaseModel, Field

from src.features.knowledge_graph.domain.entities.chat_event import (
    ChatEvent,
    CitationEvent,
    DoneEvent,
    ErrorEvent,
    TokenEvent,
)
from src.features.knowledge_graph.domain.entities.chat_message import ChatMessage


class ChatRequest(BaseModel):
    """Dữ liệu đầu vào cho endpoint chat."""
    thread_id: str = Field(description="Định danh phiên hội thoại, do client sinh ra và tái sử dụng")
    question: str = Field(description="Câu hỏi tự nhiên cần tra cứu trong Knowledge Graph")


class ChatMessageResponse(BaseModel):
    """Một tin nhắn trả về client."""
    role: str = Field(description='Vai người gửi: "human" hoặc "ai"')
    content: str = Field(description="Nội dung tin nhắn")


class ChatHistoryResponse(BaseModel):
    """Lịch sử hội thoại trả về client."""
    thread_id: str = Field(description="Định danh phiên hội thoại")
    messages: List[ChatMessageResponse] = Field(description="Lịch sử theo thứ tự thời gian")


def chat_event_to_wire(event: ChatEvent) -> Dict[str, Any]:
    """Chuyển typed domain event thành payload JSON cho SSE.

    Hình dạng wire giữ **đúng nguyên** hợp đồng hiện tại với `chat-ui` —
    `services/chat-ui/app.py` không phải sửa dòng nào.

    Args:
        event (ChatEvent): Event từ domain.

    Raises:
        ValueError: Nếu gặp loại event chưa được hỗ trợ.

    Returns:
        Dict[str, Any]: Payload sẵn sàng `json.dumps`.
    """
    if isinstance(event, TokenEvent):
        return {"type": "token", "content": event.content}
    if isinstance(event, CitationEvent):
        return {"type": "citation", "cypher_query": event.query, "query_result": event.rows}
    if isinstance(event, DoneEvent):
        return {"type": "done"}
    if isinstance(event, ErrorEvent):
        return {"type": "error", "message": event.message}
    raise ValueError(f"Loại ChatEvent chưa được hỗ trợ: {type(event).__name__}")


def to_history_response(thread_id: str, messages: List[ChatMessage]) -> ChatHistoryResponse:
    """Gói danh sách ChatMessage thành response schema.

    Args:
        thread_id (str): Định danh phiên hội thoại.
        messages (List[ChatMessage]): Lịch sử từ Use Case.

    Returns:
        ChatHistoryResponse: Response đã có kiểu.
    """
    return ChatHistoryResponse(
        thread_id=thread_id,
        messages=[ChatMessageResponse(role=m.role, content=m.content) for m in messages],
    )
```

- [ ] **Step 9: Cập nhật DI container**

Ghi đè `src/features/knowledge_graph/presentation/di_container.py`:

```python
"""Dependency Injection Container cho chat-service."""
from dependency_injector import containers, providers
from langchain.chat_models import init_chat_model

from src.core.config import settings
from src.features.knowledge_graph.ai.providers.langgraph_chat_service import (
    LangGraphChatService,
)
from src.features.knowledge_graph.application.use_cases.ask_graph_question import (
    AskGraphQuestionUseCase,
)
from src.features.knowledge_graph.application.use_cases.get_chat_history import (
    GetChatHistoryUseCase,
)
from src.features.knowledge_graph.infrastructure.repositories.neo4j_read_only_query_service import (
    Neo4jReadOnlyQueryService,
)
from src.features.knowledge_graph.infrastructure.repositories.neo4j_schema_provider import (
    Neo4jSchemaProvider,
)


class KGContainer(containers.DeclarativeContainer):
    """Container tiêm phụ thuộc cho chat-service."""

    # Infrastructure — `Neo4jGraph` chỉ còn xuất hiện bên trong Neo4jSchemaProvider
    read_only_query_service = providers.Singleton(Neo4jReadOnlyQueryService)
    schema_provider = providers.Singleton(Neo4jSchemaProvider)

    # AI providers
    chat_llm = providers.Singleton(init_chat_model, settings.LLM_MODEL, temperature=0.0)
    question_answerer = providers.Singleton(
        LangGraphChatService,
        llm=chat_llm,
        schema_provider=schema_provider,
        read_only_service=read_only_query_service,
    )

    # Use Cases — tạo mới mỗi request
    ask_question_use_case = providers.Factory(
        AskGraphQuestionUseCase,
        question_answerer=question_answerer,
    )
    get_history_use_case = providers.Factory(
        GetChatHistoryUseCase,
        question_answerer=question_answerer,
    )
```

- [ ] **Step 10: Cập nhật controller**

Ghi đè `src/features/knowledge_graph/presentation/controllers/http_kg_controller.py`:

```python
"""Router FastAPI cho Knowledge Graph Chat API."""
import json

from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse

from src.features.knowledge_graph.application.use_cases.ask_graph_question import (
    AskGraphQuestionCommand,
    AskGraphQuestionUseCase,
)
from src.features.knowledge_graph.application.use_cases.get_chat_history import (
    GetChatHistoryCommand,
    GetChatHistoryUseCase,
)
from src.features.knowledge_graph.presentation.di_container import KGContainer
from src.features.knowledge_graph.presentation.presenters.http_kg_presenter import (
    ChatHistoryResponse,
    ChatRequest,
    chat_event_to_wire,
    to_history_response,
)

router = APIRouter(prefix="/api/kg", tags=["Knowledge Graph Chat"])


@router.post("/chat", status_code=status.HTTP_200_OK)
@inject
async def chat_with_graph(
    request: ChatRequest,
    use_case: AskGraphQuestionUseCase = Depends(Provide[KGContainer.ask_question_use_case]),
):
    """Hỏi-đáp dạng streaming (SSE) trên Knowledge Graph, có nhớ hội thoại."""

    async def event_stream():
        command = AskGraphQuestionCommand(
            thread_id=request.thread_id, question=request.question
        )
        async for event in use_case.execute(command):
            payload = json.dumps(chat_event_to_wire(event), ensure_ascii=False)
            yield f"data: {payload}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get(
    "/history/{thread_id}",
    response_model=ChatHistoryResponse,
    status_code=status.HTTP_200_OK,
)
@inject
async def get_chat_history(
    thread_id: str,
    use_case: GetChatHistoryUseCase = Depends(Provide[KGContainer.get_history_use_case]),
):
    """Lấy lại lịch sử hội thoại theo thread_id từ checkpoint Mongo."""
    messages = await use_case.execute(GetChatHistoryCommand(thread_id=thread_id))
    return to_history_response(thread_id=thread_id, messages=messages)
```

- [ ] **Step 11: Xoá interface cũ — người import cuối cùng vừa được chuyển**

```bash
git rm src/features/knowledge_graph/domain/interfaces/graph_qa_service.py
```

Task 11 tạo `graph_question_answerer.py` nhưng cố ý giữ file cũ để không vỡ import. Cả hai người import (`application/use_cases/chat_graph.py` xoá ở Step 6, `di_container.py` viết lại ở Step 9) đã xong.

Run: `grep -rn "IGraphQAService\|graph_qa_service" src tests`
Expected: không có output (exit code 1)

- [ ] **Step 12: Cập nhật `src/main.py` (wiring không đổi tên module nên chỉ kiểm tra)**

Run: `uv run python -c "from src.main import app; print(sorted({r.path for r in app.router.routes}))"`
Expected: in ra list có `/api/kg/chat` và `/api/kg/history/{thread_id}`, không traceback

- [ ] **Step 13: Cập nhật controller test hiện có**

Ghi đè `tests/features/knowledge_graph/presentation/controllers/test_http_kg_controller_chat.py`. Điểm đổi: provider bị override giờ tên `question_answerer` (không phải `graph_qa_service`), và fake trả typed event thay vì dict.

```python
import json

from dependency_injector import providers
from fastapi.testclient import TestClient

from src.features.knowledge_graph.domain.entities.chat_event import (
    CitationEvent,
    DoneEvent,
    TokenEvent,
)
from src.features.knowledge_graph.domain.entities.chat_message import ChatMessage
from src.main import app, container


class FakeQuestionAnswerer:
    """Fake cho IGraphQuestionAnswerer — phát typed domain event."""

    async def stream_answer(self, thread_id, question):
        yield TokenEvent(content="Xin ")
        yield TokenEvent(content="chào.")
        yield CitationEvent(query="MATCH (n) RETURN n", rows=[{"n": 1}])
        yield DoneEvent()

    async def get_history(self, thread_id):
        return [
            ChatMessage(role="human", content="hi"),
            ChatMessage(role="ai", content="Xin chào."),
        ]


def test_chat_endpoint_streams_sse_events():
    container.question_answerer.override(providers.Object(FakeQuestionAnswerer()))
    client = TestClient(app)
    with client.stream(
        "POST", "/api/kg/chat", json={"thread_id": "t1", "question": "hi"}
    ) as response:
        body = "".join(response.iter_text())
    container.question_answerer.reset_override()

    events = [json.loads(line[len("data: "):]) for line in body.strip().split("\n\n")]
    assert events[0] == {"type": "token", "content": "Xin "}
    assert events[2] == {
        "type": "citation",
        "cypher_query": "MATCH (n) RETURN n",
        "query_result": [{"n": 1}],
    }
    assert events[-1] == {"type": "done"}


def test_history_endpoint_returns_persisted_messages():
    container.question_answerer.override(providers.Object(FakeQuestionAnswerer()))
    client = TestClient(app)
    response = client.get("/api/kg/history/t1")
    container.question_answerer.reset_override()

    assert response.status_code == 200
    assert response.json() == {
        "thread_id": "t1",
        "messages": [
            {"role": "human", "content": "hi"},
            {"role": "ai", "content": "Xin chào."},
        ],
    }
```

Thêm test khẳng định hình dạng wire không đổi:

```python
def test_sse_wire_shape_is_unchanged_so_chat_ui_needs_no_edit():
    """chat-ui đọc `event["type"]`, `event["content"]`, `event["cypher_query"]`,
    `event["query_result"]`, `event["message"]`. Hình dạng đó phải giữ nguyên."""
    from src.features.knowledge_graph.domain.entities.chat_event import (
        CitationEvent, DoneEvent, ErrorEvent, TokenEvent,
    )
    from src.features.knowledge_graph.presentation.presenters.http_kg_presenter import (
        chat_event_to_wire,
    )

    assert chat_event_to_wire(TokenEvent(content="x")) == {"type": "token", "content": "x"}
    assert chat_event_to_wire(CitationEvent(query="MATCH (n) RETURN n", rows=[{"a": 1}])) == {
        "type": "citation",
        "cypher_query": "MATCH (n) RETURN n",
        "query_result": [{"a": 1}],
    }
    assert chat_event_to_wire(DoneEvent()) == {"type": "done"}
    assert chat_event_to_wire(ErrorEvent(message="lỗi")) == {"type": "error", "message": "lỗi"}
```

- [ ] **Step 14: Chạy toàn bộ test không phải integration**

Run: `uv run pytest -m "not integration" -v --ignore=tests/features/knowledge_graph/ai/providers/test_langgraph_chat_service.py`
Expected: PASS

- [ ] **Step 15: Xác nhận `chat-ui` không bị chạm**

Run: `git status --short services/chat-ui` (từ root repo)
Expected: không có output — `chat-ui` không thay đổi dòng nào

- [ ] **Step 16: Commit**

```bash
git add -A src tests
git commit -m "refactor(chat): split ChatGraphUseCase into two use cases

- #1: execute() + get_history() were two use cases fused into one class,
  and get_history took a bare str with no Command. Now
  AskGraphQuestionUseCase and GetChatHistoryUseCase, each with its own
  Command.
- #2: deletes application/use_cases/chat_graph.py, which collided by name
  with ai/agents/langgraph/chat_graph.py.
- #14: adds ChatHistoryResponse; /history no longer returns a raw dict.
- Event -> JSON mapping moves to the presenter. The SSE wire shape is
  unchanged, so services/chat-ui needs no edit."
```

---

# PHẦN C — Dọn chung

### Task 13: Test hygiene — marker `integration` và chuyển test đặt sai chỗ

Sửa #17.

**Files:**
- Modify: `services/chat-service/pyproject.toml`
- Modify: `services/ingest-service/pyproject.toml`
- Move: `services/chat-service/tests/features/knowledge_graph/ai/providers/test_langgraph_chat_service.py` → `services/chat-service/tests/integration/test_langgraph_chat_service.py`
- Move: `services/chat-service/tests/features/knowledge_graph/infrastructure/repositories/test_neo4j_read_only_query_service.py` → `services/chat-service/tests/integration/test_neo4j_read_only_query_service.py`
- Create: `services/chat-service/tests/integration/__init__.py`

**Interfaces:**
- Consumes: không có.
- Produces: marker `integration` khai báo ở cả hai `pyproject.toml`.

- [ ] **Step 1: Khai báo marker trong `services/chat-service/pyproject.toml`**

Thay khối `[tool.pytest.ini_options]`:

```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
markers = [
    "integration: cần Neo4j và MongoDB thật đang chạy (docker compose up)",
]
```

- [ ] **Step 2: Khai báo marker trong `services/ingest-service/pyproject.toml`**

```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
markers = [
    "integration: cần Neo4j thật đang chạy (docker compose up)",
]
```

- [ ] **Step 3: Tạo thư mục integration và di chuyển test**

Từ `services/chat-service/`:

```bash
mkdir -p tests/integration
touch tests/integration/__init__.py
git mv tests/features/knowledge_graph/ai/providers/test_langgraph_chat_service.py tests/integration/test_langgraph_chat_service.py
git mv tests/features/knowledge_graph/infrastructure/repositories/test_neo4j_read_only_query_service.py tests/integration/test_neo4j_read_only_query_service.py
```

**KHÔNG di chuyển `test_neo4j_schema_provider.py`.** File đó (Task 9) chứa hai unit test không cần DB cộng một integration test. Chuyển cả file sang `tests/integration/` rồi gắn `pytestmark` cấp module sẽ đánh nhãn sai cho hai unit test kia, khiến chúng bị `pytest -m "not integration"` bỏ qua dù chúng chạy được ở mọi nơi. Giữ file ở chỗ hiện tại và dựa vào `@pytest.mark.integration` gắn cho từng hàm — đúng một hàm trong file đó có marker.

- [ ] **Step 4: Đánh marker cho toàn bộ test trong `tests/integration/`**

Thêm vào đầu **mỗi** file trong `tests/integration/`:

```python
import pytest

pytestmark = pytest.mark.integration
```

`pytestmark` ở cấp module áp marker cho mọi test trong file — không phải trang trí từng hàm.

Lý do cần: `test_langgraph_chat_service.py` dựng `Neo4jGraph(url=settings.NEO4J_URI, ...)` và `Neo4jReadOnlyQueryService()` thật ở dòng 17-19 và 48-50, và service mở kết nối Mongo thật trong `_ensure_agent`. Nó là integration test từ đầu, chỉ chưa được gắn nhãn — nên `uv run pytest` trên máy sạch fail vì lý do không liên quan tới code.

- [ ] **Step 5: Cập nhật `test_langgraph_chat_service.py` cho signature mới**

Thay hai chỗ dựng service (dòng ~19 và ~50) để dùng `Neo4jSchemaProvider` thay `Neo4jGraph`:

```python
from src.features.knowledge_graph.infrastructure.repositories.neo4j_schema_provider import (
    Neo4jSchemaProvider,
)

# ...
    service = LangGraphChatService(
        llm=llm,
        schema_provider=Neo4jSchemaProvider(),
        read_only_service=read_only_service,
    )
```

Và thay assertion về event dict bằng typed event:

```python
    events = [event async for event in service.stream_answer(thread_id, "test question")]

    types = [type(e).__name__ for e in events]
    assert types == ["TokenEvent"] * (len(types) - 2) + ["CitationEvent", "DoneEvent"]
    token_text = "".join(e.content for e in events if isinstance(e, TokenEvent))
    assert token_text == "Đây là câu trả lời test."

    history = await service.get_history(thread_id)
    assert [m.role for m in history] == ["human", "ai"]
    assert history[1].content == "Đây là câu trả lời test."
```

- [ ] **Step 6: Xác nhận test unit chạy sạch trên máy không có DB**

Từ `services/chat-service/`, đảm bảo Neo4j và Mongo **không** chạy, rồi:

Run: `uv run pytest -m "not integration" -v`
Expected: PASS, không có `PytestUnknownMarkWarning`, không có lỗi kết nối

- [ ] **Step 7: Tương tự cho ingest-service**

Từ `services/ingest-service/`:

Run: `uv run pytest -m "not integration" -v`
Expected: PASS

- [ ] **Step 8: Commit**

```bash
git add -A services/chat-service services/ingest-service
git commit -m "test: declare integration marker, move DB-dependent tests

#17: test_langgraph_chat_service.py constructed a real Neo4jGraph, a real
Neo4jReadOnlyQueryService and opened a real Mongo connection, while
sitting in the unit-test tree with no marker — so `uv run pytest` on a
clean machine failed for reasons unrelated to the code.

Integration tests now live in tests/integration/ with a module-level
pytestmark, and both pyproject.toml files declare the marker.
`pytest -m \"not integration\"` runs clean with no database."
```

---

### Task 14: Config hardening — bỏ credential mặc định (BREAKING CHANGE)

Sửa #9 và #10. **Để cuối vì đây là breaking change cho local dev.**

Phạm vi rộng hơn spec ghi ban đầu: `docker-compose.yml` cũng có fallback `:-password123` ở **bốn** chỗ. Nếu chỉ bỏ default trong `pydantic-settings` mà giữ fallback ở compose, service chạy trong Docker vẫn nhận `password123` — #9 chỉ được sửa một nửa.

**Files:**
- Modify: `services/ingest-service/src/core/config.py`
- Modify: `services/chat-service/src/core/config.py`
- Modify: `docker-compose.yml` (dòng 18, 30, 70, 102)
- Modify: `.env.example`
- Test: `services/chat-service/tests/core/test_config.py`
- Create: `services/ingest-service/tests/core/__init__.py`, `services/ingest-service/tests/core/test_config.py`

**Interfaces:**
- Consumes: không có.
- Produces: `AppSettings.NEO4J_PASSWORD: str` — **không có default**. `MONGODB_URI` bị xoá khỏi ingest-service.

- [ ] **Step 1: Đảm bảo `.env` trên máy dev có `NEO4J_PASSWORD` TRƯỚC khi sửa code**

Run (từ root repo): `grep -c "^NEO4J_PASSWORD=" .env`
Expected: `1`. Nếu là `0`, thêm dòng `NEO4J_PASSWORD=password123` vào `.env` ngay — nếu không, mọi lệnh `uv run` sau Step 3 sẽ fail lúc boot.

- [ ] **Step 2: Viết test thất bại cho config (chat-service)**

Ghi đè `services/chat-service/tests/core/test_config.py`:

```python
import pytest
from pydantic import ValidationError

from src.core.config import AppSettings, settings


def test_neo4j_password_has_no_default_so_missing_env_fails_at_boot(monkeypatch):
    """#9: default "password123" là credential trong source, và nó làm mất
    validation lúc khởi động — app boot "thành công" với password sai rồi chỉ
    lỗi lúc query đầu tiên."""
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)

    with pytest.raises(ValidationError):
        AppSettings(_env_file=None)


def test_settings_singleton_loads_password_from_environment():
    assert settings.NEO4J_PASSWORD
    assert settings.NEO4J_PASSWORD != ""


def test_llm_model_keeps_google_genai_prefix():
    """Thiếu tiền tố `google_genai:`, init_chat_model suy luận sang Vertex AI
    thay vì Gemini API và service lỗi lúc khởi động."""
    assert settings.LLM_MODEL.startswith("google_genai:")
```

- [ ] **Step 3: Chạy test để xác nhận FAIL**

Run (từ `services/chat-service/`): `uv run pytest tests/core/test_config.py -v`
Expected: FAIL — `test_neo4j_password_has_no_default_so_missing_env_fails_at_boot` fail vì `AppSettings` hiện có default nên không raise

- [ ] **Step 4: Sửa `services/chat-service/src/core/config.py`**

```python
"""Cấu hình ứng dụng — đọc từ .env qua pydantic-settings."""
import os

from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    """Biến môi trường được validate tự động khi khởi động.

    Attributes:
        NEO4J_URI (str): Connection string Neo4j (bolt).
        NEO4J_USERNAME (str): Tên đăng nhập Neo4j.
        NEO4J_PASSWORD (str): Mật khẩu Neo4j. KHÔNG có giá trị mặc định —
            thiếu biến này thì app fail ngay lúc boot thay vì lỗi mờ lúc
            query đầu tiên, và không có credential nào nằm trong source.
        MONGODB_URI (str): Connection string MongoDB cho checkpoint hội thoại.
        GOOGLE_API_KEY (str): API key Gemini.
        LLM_MODEL (str): Tên model, phải giữ tiền tố `google_genai:`.
        LOG_LEVEL (str): Mức log (INFO, DEBUG, ...).
    """
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USERNAME: str = "neo4j"
    NEO4J_PASSWORD: str
    MONGODB_URI: str = "mongodb://localhost:27017"

    # Provider: Gemini
    GOOGLE_API_KEY: str = ""
    LLM_MODEL: str = "google_genai:gemini-3.5-flash-lite"

    LOG_LEVEL: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = AppSettings()

# `init_chat_model` / `ChatGoogleGenerativeAI` đọc API key trực tiếp từ
# `os.environ["GOOGLE_API_KEY"]` (không nhận qua pydantic-settings). Khi chạy trong
# Docker, biến này đã có sẵn trong environment thật của container (docker-compose
# truyền vào) — trường hợp đó KHÔNG được ghi đè bằng giá trị rỗng từ settings. Khi
# chạy local (uvicorn trực tiếp), biến chỉ tồn tại trong `.env` nên cần đẩy nó vào
# `os.environ` một lần ở đây, trước khi bất kỳ chat model nào được khởi tạo.
if settings.GOOGLE_API_KEY and not os.environ.get("GOOGLE_API_KEY"):
    os.environ["GOOGLE_API_KEY"] = settings.GOOGLE_API_KEY
```

- [ ] **Step 5: Chạy test chat-service để xác nhận PASS**

Run: `uv run pytest tests/core/test_config.py -v`
Expected: PASS — 3 passed

- [ ] **Step 6: Sửa `services/ingest-service/src/core/config.py`**

Giống Step 4, nhưng **bỏ hẳn** `MONGODB_URI` (#10 — dead config, ingest-service không có dependency Mongo nào trong `pyproject.toml`):

```python
"""Cấu hình ứng dụng — đọc từ .env qua pydantic-settings."""
import os

from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    """Biến môi trường được validate tự động khi khởi động.

    Attributes:
        NEO4J_URI (str): Connection string Neo4j (bolt).
        NEO4J_USERNAME (str): Tên đăng nhập Neo4j.
        NEO4J_PASSWORD (str): Mật khẩu Neo4j. KHÔNG có giá trị mặc định.
        GOOGLE_API_KEY (str): API key Gemini.
        LLM_MODEL (str): Tên model, phải giữ tiền tố `google_genai:`.
        LOG_LEVEL (str): Mức log (INFO, DEBUG, ...).
    """
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USERNAME: str = "neo4j"
    NEO4J_PASSWORD: str

    # Provider: Gemini
    GOOGLE_API_KEY: str = ""
    LLM_MODEL: str = "google_genai:gemini-3.5-flash-lite"

    LOG_LEVEL: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = AppSettings()

# `init_chat_model` / `ChatGoogleGenerativeAI` đọc API key trực tiếp từ
# `os.environ["GOOGLE_API_KEY"]` (không nhận qua pydantic-settings). Khi chạy trong
# Docker, biến này đã có sẵn trong environment thật của container (docker-compose
# truyền vào) — trường hợp đó KHÔNG được ghi đè bằng giá trị rỗng từ settings. Khi
# chạy local (uvicorn trực tiếp), biến chỉ tồn tại trong `.env` nên cần đẩy nó vào
# `os.environ` một lần ở đây, trước khi bất kỳ chat model nào được khởi tạo.
if settings.GOOGLE_API_KEY and not os.environ.get("GOOGLE_API_KEY"):
    os.environ["GOOGLE_API_KEY"] = settings.GOOGLE_API_KEY
```

- [ ] **Step 7: Thêm test config cho ingest-service**

```bash
mkdir -p tests/core
touch tests/core/__init__.py
```

Tạo `services/ingest-service/tests/core/test_config.py`:

```python
import pytest
from pydantic import ValidationError

from src.core.config import AppSettings, settings


def test_neo4j_password_has_no_default_so_missing_env_fails_at_boot(monkeypatch):
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)

    with pytest.raises(ValidationError):
        AppSettings(_env_file=None)


def test_settings_singleton_loads_password_from_environment():
    assert settings.NEO4J_PASSWORD


def test_mongodb_uri_is_not_declared_because_ingest_service_has_no_mongo_dependency():
    """#10: MONGODB_URI là dead config — không dùng ở đâu trong src, và
    pyproject.toml của ingest-service không có dependency Mongo nào."""
    assert not hasattr(settings, "MONGODB_URI")
```

- [ ] **Step 8: Chạy test ingest-service**

Run (từ `services/ingest-service/`): `uv run pytest -m "not integration" -v`
Expected: PASS

- [ ] **Step 9: Xác nhận `MONGODB_URI` không còn ở ingest-service**

Run: `grep -rn "MONGODB_URI\|mongo" src --include="*.py" -i`
Expected: không có output (exit code 1)

- [ ] **Step 10: Bỏ fallback `password123` khỏi `docker-compose.yml`**

Sửa **bốn** chỗ, thay `${NEO4J_PASSWORD:-password123}` bằng `${NEO4J_PASSWORD:?NEO4J_PASSWORD chưa được đặt trong .env}`:

- Dòng 18: `- NEO4J_AUTH=${NEO4J_USERNAME:-neo4j}/${NEO4J_PASSWORD:?NEO4J_PASSWORD chưa được đặt trong .env}`
- Dòng 30: `test: ["CMD-SHELL", "cypher-shell -u ${NEO4J_USERNAME:-neo4j} -p ${NEO4J_PASSWORD:?NEO4J_PASSWORD chưa được đặt trong .env} 'RETURN 1' || exit 1"]`
- Dòng 70: `- NEO4J_PASSWORD=${NEO4J_PASSWORD:?NEO4J_PASSWORD chưa được đặt trong .env}`
- Dòng 102: `- NEO4J_PASSWORD=${NEO4J_PASSWORD:?NEO4J_PASSWORD chưa được đặt trong .env}`

Cú pháp `:?message` của Docker Compose khiến `docker compose up` **dừng ngay với thông điệp rõ ràng** khi biến không có, thay vì âm thầm dùng `password123` hay chuỗi rỗng. Đây là hành vi fail-loud đúng với tinh thần #9 — nếu chỉ bỏ default ở `config.py` mà giữ fallback ở compose, container vẫn nhận `password123` và #9 chỉ được sửa một nửa.

- [ ] **Step 11: Cập nhật `.env.example`**

Chuyển `NEO4J_PASSWORD` từ khối "có giá trị mặc định" lên khối "Bắt buộc", và bỏ giá trị gợi ý là mật khẩu thật:

```
# --- Bắt buộc (không có giá trị mặc định ở bất kỳ đâu) ---

# API key Gemini (Google AI Studio) — https://aistudio.google.com/apikey
GOOGLE_API_KEY=your_google_api_key_here

# Mật khẩu Neo4j. KHÔNG có default trong config.py hay docker-compose.yml:
# thiếu biến này thì `docker compose up` dừng ngay và `uv run` fail lúc boot.
NEO4J_PASSWORD=đặt_mật_khẩu_của_bạn

# --- Có giá trị mặc định trong docker-compose.yml, nên xem lại trước khi chạy thật ---

NEO4J_USERNAME=neo4j
```

Giữ nguyên phần còn lại của file. Xoá dòng `NEO4J_PASSWORD=password123` cũ ở khối dưới.

- [ ] **Step 12: Xác nhận compose fail loud khi thiếu biến**

Run (từ root repo):
```bash
env -u NEO4J_PASSWORD docker compose --env-file /dev/null config >/dev/null
```
Expected: lỗi có chứa `NEO4J_PASSWORD chưa được đặt trong .env`, exit code khác 0

- [ ] **Step 13: Xác nhận compose vẫn hợp lệ khi có `.env`**

Run: `docker compose config >/dev/null && echo "✓ compose hợp lệ"`
Expected: `✓ compose hợp lệ`

- [ ] **Step 14: Xác nhận không còn `password123` trong source được track**

Run: `git grep -n "password123"`
Expected: không có output (exit code 1)

- [ ] **Step 15: Commit**

```bash
git add -A services/chat-service/src/core services/chat-service/tests/core services/ingest-service/src/core services/ingest-service/tests/core docker-compose.yml .env.example
git commit -m "fix: NEO4J_PASSWORD has no default anywhere; drop dead MONGODB_URI

#9 (BREAKING for local dev): the default 'password123' was a credential
in source AND it defeated boot-time validation — the app started fine
with a wrong password and only failed at the first query. Removed from
both config.py files and from all four docker-compose.yml fallbacks,
which would otherwise have kept injecting it and left #9 half-fixed.
Compose now uses :? so it stops with a clear message.

#10: MONGODB_URI removed from ingest-service, which has no Mongo
dependency in pyproject.toml and never read the value."
```

---

### Task 15: Docstring sweep

Sửa #16 cho những file **không** được chạm ở Task 1–14.

**Files:**
- Modify: `services/ingest-service/src/features/knowledge_graph/domain/entities/graph_entity.py`
- Modify: `services/ingest-service/src/features/knowledge_graph/domain/interfaces/document_loader.py`
- Modify: `services/ingest-service/src/features/knowledge_graph/infrastructure/document_loaders/markdown_loader.py`
- Modify: `services/ingest-service/src/main.py`
- Modify: `services/chat-service/src/features/knowledge_graph/domain/interfaces/read_only_graph_query.py`
- Modify: `services/chat-service/src/features/knowledge_graph/infrastructure/repositories/neo4j_read_only_query_service.py`
- Modify: `services/chat-service/src/main.py`

**Interfaces:**
- Consumes: không có.
- Produces: không đổi signature nào — chỉ thêm docstring.

- [ ] **Step 1: Thêm `Attributes` cho `graph_entity.py` (ingest-service)**

```python
"""Domain entity mô tả Knowledge Graph và tài liệu nguồn."""
from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class NodeEntity:
    """Một thực thể (node) trong đồ thị.

    Attributes:
        id (str): Định danh thực thể, do LLM sinh ra từ văn bản.
        type (str): Loại thực thể, dùng làm label trong graph database.
        properties (Dict[str, Any]): Thuộc tính bổ sung, VD `description`.
    """
    id: str
    type: str
    properties: Dict[str, Any] = field(default_factory=dict)


@dataclass
class EdgeEntity:
    """Một mối quan hệ (edge) giữa hai thực thể.

    Attributes:
        source_id (str): ID thực thể nguồn, khớp với `NodeEntity.id`.
        target_id (str): ID thực thể đích, khớp với `NodeEntity.id`.
        type (str): Loại quan hệ, dùng làm relationship type.
        properties (Dict[str, Any]): Thuộc tính bổ sung.
    """
    source_id: str
    target_id: str
    type: str
    properties: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DocumentChunk:
    """Một đoạn văn bản sau khi băm, kèm metadata.

    Attributes:
        content (str): Nội dung văn bản.
        metadata (Dict[str, Any]): Metadata như header và `source_file`.
    """
    content: str
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class KnowledgeGraphEntity:
    """Tập hợp node và edge bóc tách được.

    Attributes:
        nodes (List[NodeEntity]): Các thực thể.
        edges (List[EdgeEntity]): Các mối quan hệ.
    """
    nodes: List[NodeEntity] = field(default_factory=list)
    edges: List[EdgeEntity] = field(default_factory=list)
```

- [ ] **Step 2: Bổ sung docstring cho `document_loader.py` (ingest-service)**

```python
"""Interface chuẩn cho việc tải và băm tài liệu."""
import abc
from typing import List

from src.features.knowledge_graph.domain.entities.graph_entity import DocumentChunk


class IDocumentLoader(abc.ABC):
    """Quy định chuẩn tải tài liệu và băm thành các chunk."""

    @abc.abstractmethod
    async def load_and_split(self, source_path: str) -> List[DocumentChunk]:
        """Tải tài liệu và băm thành các chunk.

        Args:
            source_path (str): Đường dẫn file đơn hoặc thư mục.

        Returns:
            List[DocumentChunk]: Các đoạn văn bản kèm metadata. Rỗng nếu không
                tìm thấy tài liệu nào phù hợp.
        """
        ...
```

- [ ] **Step 3: Bổ sung docstring cho `read_only_graph_query.py` (chat-service)**

```python
"""Interface chuẩn cho truy vấn chỉ-đọc trên Knowledge Graph."""
import abc
from typing import Any, Dict, List, Optional


class IReadOnlyGraphQuery(abc.ABC):
    """Quy định chuẩn thực thi truy vấn chỉ-đọc trên graph database."""

    @abc.abstractmethod
    async def run_read_query(
        self, query: str, parameters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Thực thi truy vấn trong read transaction.

        Args:
            query (str): Câu truy vấn. Người gọi chịu trách nhiệm đảm bảo đây
                là câu lệnh chỉ-đọc (dùng `CypherQuery` để có bảo đảm đó).
            parameters (Optional[Dict[str, Any]]): Tham số cho câu truy vấn.

        Raises:
            GraphQueryError: Khi database từ chối câu lệnh.

        Returns:
            List[Dict[str, Any]]: Các bản ghi kết quả.
        """
        ...
```

- [ ] **Step 4: Bổ sung docstring cho `markdown_loader.py` (ingest-service)**

Chỉ thay ba docstring, **không đổi một dòng logic nào**.

Module docstring (dòng đầu file, hiện chưa có):

```python
"""Tải và băm tài liệu Markdown bằng LangChain splitters."""
```

Docstring của `__init__`:

```python
    def __init__(self, chunk_size: int = 1000, chunk_overlap: int = 100) -> None:
        """Khởi tạo hai tầng splitter.

        Args:
            chunk_size (int): Số ký tự tối đa mỗi chunk sau khi sub-split.
            chunk_overlap (int): Số ký tự chồng lấp giữa hai chunk liền kề.
        """
```

Docstring của `load_and_split`:

```python
    async def load_and_split(self, source_path: str) -> List[DocumentChunk]:
        """Tải mọi file `.md` từ đường dẫn và băm nhỏ.

        Băm hai tầng: trước theo Markdown header (giữ ngữ cảnh mục), sau đó
        sub-split các đoạn còn quá dài. File đọc lỗi được log và bỏ qua, không
        làm dừng cả lượt.

        Args:
            source_path (str): Đường dẫn file đơn hoặc thư mục.

        Returns:
            List[DocumentChunk]: Các chunk kèm metadata, có thêm `source_file`.
                Rỗng nếu không tìm thấy file `.md` nào.
        """
```

- [ ] **Step 5: Bổ sung docstring cho `neo4j_read_only_query_service.py` (chat-service)**

Giữ nguyên class docstring hiện có (đoạn giải thích Neo4j Community Edition không có RBAC nên việc chặn ghi dựa vào access mode của transaction). Chỉ thêm ba docstring còn thiếu:

```python
    def __init__(self) -> None:
        """Khởi tạo driver Neo4j async dùng cấu hình tập trung."""
```

```python
    async def run_read_query(
        self, query: str, parameters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Thực thi truy vấn trong read transaction.

        Args:
            query (str): Câu truy vấn cần chạy.
            parameters (Optional[Dict[str, Any]]): Tham số cho câu truy vấn.

        Raises:
            GraphQueryError: Khi Neo4j từ chối câu lệnh — bao gồm cả trường hợp
                câu lệnh ghi bị chặn bởi access mode của read transaction
                (`Neo.ClientError.Statement.AccessMode`).

        Returns:
            List[Dict[str, Any]]: Các bản ghi kết quả đã chuyển sang dict.
        """
```

```python
    async def close(self) -> None:
        """Đóng driver và giải phóng connection pool."""
```

- [ ] **Step 6: Bổ sung docstring cho `services/ingest-service/src/main.py`**

```python
"""Điểm khởi động ứng dụng FastAPI cho ingest-service."""
```

```python
@app.get("/")
async def root():
    """Health check đơn giản, xác nhận service đang chạy."""
    return {"message": "Ingest Service đang chạy!"}
```

- [ ] **Step 7: Bổ sung docstring cho `services/chat-service/src/main.py`**

```python
"""Điểm khởi động ứng dụng FastAPI cho chat-service."""
```

```python
@app.get("/")
async def root():
    """Health check đơn giản, xác nhận service đang chạy."""
    return {"message": "Chat Service đang chạy!"}
```

- [ ] **Step 8: Chạy test cả hai service**

Run (từ `services/ingest-service/`): `uv run pytest -m "not integration" -v`
Run (từ `services/chat-service/`): `uv run pytest -m "not integration" -v`
Expected: PASS cả hai

- [ ] **Step 9: Commit**

```bash
git add -A services
git commit -m "docs: complete Vietnamese Google-style docstrings

#16: adds missing Args/Returns/Raises across files not already touched by
earlier tasks, and Attributes on the graph entities."
```

---

## Tổng kết findings và task xử lý

| # | Findings | Task |
|---|---|---|
| 1 | `ChatGraphUseCase` gộp hai UseCase | 12 |
| 2 | Trùng tên `chat_graph.py` giữa hai layer | 12 |
| 3 | `dict` thô làm hợp đồng xuyên layer | 1, 5, 8, 11 |
| 4 | Concrete type ở chỗ bắt buộc interface | 2, 4, 5, 9, 10, 11, 12 |
| 5 | **Bug** — extractor nuốt lỗi, thất bại im lặng | 2, 4 |
| 6 | **Bug** — node dò `getattr(repo, "graph", True)` | 4 |
| 7 | **Bug** — hai script chết (`TypeError`) | 6 |
| 8 | **Bug** — `RuntimeError` thô, I/O trong constructor | 3 |
| 9 | Credential mặc định `password123`, mất validation lúc boot | 14 |
| 10 | `MONGODB_URI` dead config ở ingest-service | 14 |
| 11 | Business rule chỉ-đọc là hàm rời ở Layer 5 | 7, 10 |
| 12 | Thiếu UseCase test và domain test | 1, 5, 7, 8, 12 |
| 13 | Exception chết do copy-paste | 1, 7 |
| 14 | Thiếu response schema, `/history` trả dict thô | 12 |
| 15 | `IGraphRepository.execute_query` không ai gọi | 3 |
| 16 | Docstring thiếu `Args`/`Returns`/`Raises` | 15 (+ mọi task chạm file) |
| 17 | Integration test không marker, đặt sai thư mục | 13 |
| 18 | **Bug** — `refresh_schema()` đồng bộ chặn event loop | 9, 10 |
| 19 | **Bug** — LLM-controlled label nội suy vào Cypher (injection) | 3 |
| 20 | `Neo4jGraph.query` đồng bộ chặn event loop | 3 |

Findings #19 và #20 được phát hiện **trong lúc viết plan**, chưa có trong spec — cần bổ sung vào spec khi review.

## Kiểm tra cuối cùng (sau Task 15)

- [ ] **Toàn bộ unit test xanh, không cần database**

Dừng Neo4j và Mongo, rồi từ mỗi service:

Run: `uv run pytest -m "not integration" -v`
Expected: PASS cả hai, không warning về marker

- [ ] **Integration test xanh khi có database**

Run (từ root): `docker compose up -d neo4j mongodb`, đợi healthcheck, rồi từ `services/chat-service/`:

Run: `uv run pytest -m integration -v`
Expected: PASS

- [ ] **Cả stack chạy được end-to-end**

Run (từ root): `docker compose up -d --build`
Sau đó mở `http://localhost:8501`, gửi một câu hỏi, xác nhận có token stream về và có step "Nguồn trích dẫn".
Expected: hoạt động như trước refactor — `chat-ui` không sửa dòng nào

- [ ] **Không còn dấu vết cũ**

Run (từ root):
```bash
git grep -n "password123" ; echo "---"
git grep -n "GeminiGraphExtractor\|IGraphQAService\|_assert_read_only" ; echo "---"
git grep -n "~"
```
Expected: cả ba đều không có output
