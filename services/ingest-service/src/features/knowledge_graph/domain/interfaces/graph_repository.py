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
