import abc
from typing import List
from src.features.knowledge_graph.domain.entities.graph_entity import KnowledgeGraphEntity

class IGraphRepository(abc.ABC):
    """Interface cho Repository giao tiếp với cơ sở dữ liệu đồ thị (Neo4j)."""

    @abc.abstractmethod
    async def save_graph(self, graph: KnowledgeGraphEntity) -> None:
        """Lưu KnowledgeGraphEntity xuống DB (Merge nodes & edges)."""
        pass

    @abc.abstractmethod
    async def execute_query(self, query: str, parameters: dict = None) -> List[dict]:
        """Thực thi một câu lệnh truy vấn đồ thị (VD: Cypher) tuỳ ý."""
        pass
