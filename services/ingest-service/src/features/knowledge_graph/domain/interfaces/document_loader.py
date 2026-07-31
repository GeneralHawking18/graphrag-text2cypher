import abc
from typing import List
from src.features.knowledge_graph.domain.entities.graph_entity import DocumentChunk

class IDocumentLoader(abc.ABC):
    """Interface cho việc tải và băm văn bản (Document Ingestion)."""

    @abc.abstractmethod
    async def load_and_split(self, source_path: str) -> List[DocumentChunk]:
        """Tải tài liệu từ thư mục/file và trả về danh sách các chunks."""
        pass
