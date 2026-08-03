"""Interface chuẩn cho việc tải và băm tài liệu."""
import abc
from typing import List
from src.features.knowledge_graph.domain.entities.graph_entity import DocumentChunk

class IDocumentLoader(abc.ABC):
    """Interface cho việc tải và băm văn bản (Document Ingestion)."""

    @abc.abstractmethod
    async def load_and_split(self, source_path: str) -> List[DocumentChunk]:
        """Tải tài liệu và băm thành các chunk.

        Args:
            source_path (str): Đường dẫn file đơn hoặc thư mục.

        Returns:
            List[DocumentChunk]: Các đoạn văn bản kèm metadata. Rỗng nếu không tìm
                thấy tài liệu nào phù hợp.
        """
        ...
