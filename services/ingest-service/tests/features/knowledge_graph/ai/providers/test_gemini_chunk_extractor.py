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


async def test_extract_raises_typed_error_when_structured_output_returns_none():
    """`with_structured_output` trả None khi model không phát ra tool call.
    Không được để `AttributeError` thô thoát ra."""
    chain = FakeChain(result=None)
    extractor = _extractor_with_chain(chain)

    with pytest.raises(GraphExtractionError):
        await extractor.extract(DocumentChunk(content="bất kỳ"))


async def test_extract_raises_typed_error_when_llm_payload_has_wrong_shape():
    """Lỗi hình dạng dữ liệu cũng phải thành GraphExtractionError, không phải lỗi thô."""

    class Malformed:
        nodes = [object()]   # thiếu .id / .type / .description
        edges = []

    chain = FakeChain(result=Malformed())
    extractor = _extractor_with_chain(chain)

    with pytest.raises(GraphExtractionError):
        await extractor.extract(DocumentChunk(content="bất kỳ"))
