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


async def test_process_document_wraps_invalid_label_error_in_document_ingestion_error():
    """Một label do LLM sinh ra mà chuẩn hoá thành rỗng phải thành
    DocumentIngestionError, không lọt ra thành 500 trần."""
    from src.features.knowledge_graph.domain.exceptions import InvalidGraphLabelError

    class FailingRepo:
        async def save_graph(self, graph):
            raise InvalidGraphLabelError("```")

    service = LangGraphIngestionService(
        document_loader=FakeLoader([DocumentChunk(content="x")]),
        chunk_extractor=FakeExtractor(),
        graph_repository=FailingRepo(),
    )

    with pytest.raises(DocumentIngestionError):
        await service.process_document("/tmp/docs")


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
