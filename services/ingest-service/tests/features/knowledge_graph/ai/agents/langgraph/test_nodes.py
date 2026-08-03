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


async def test_extract_knowledge_node_preserves_root_cause_when_every_chunk_fails():
    """Thông điệp gốc phải còn trong exception, không bị thay bằng lời tổng quát —
    nếu không, người vận hành mất manh mối thật (hết quota, sai key, timeout)."""
    extractor = FakeExtractor([
        GraphExtractionError("429 quota exceeded"),
        GraphExtractionError("429 quota exceeded"),
    ])
    state = {"chunks": [DocumentChunk(content="x"), DocumentChunk(content="y")]}

    with pytest.raises(GraphExtractionError) as exc_info:
        await extract_knowledge_node(state, extractor=extractor)

    assert "429 quota exceeded" in str(exc_info.value)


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
