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
