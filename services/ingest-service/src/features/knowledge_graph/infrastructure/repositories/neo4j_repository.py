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
        """Dựng client Neo4j, tạo ràng buộc danh tính, rồi cache lại.

        Raises:
            GraphRepositoryNotConnectedError: Khi không dựng được client, hoặc khi
                graph đang có `id` trùng nên không tạo được ràng buộc UNIQUE.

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
            self._ensure_entity_id_unique(self._graph)
        return self._graph

    @staticmethod
    def _ensure_entity_id_unique(client: Neo4jGraph) -> None:
        """Tạo ràng buộc `Entity.id` là duy nhất, idempotent.

        Đặt ở đây thay vì một script migration làm tay, vì đây là bất biến mà mapper
        DỰA VÀO: `_NODE_MERGE` coi `id` là danh tính. Nếu ràng buộc không tồn tại, một
        lỗi ở tầng khác vẫn có thể sinh ra hai node cùng `id` mà không ai biết —
        chính lỗi vừa phải sửa.

        Ràng buộc cũng tạo index, nên `MATCH (n:Entity {id: ...})` không còn quét
        toàn bộ node.

        Args:
            client (Neo4jGraph): Client đã kết nối.

        Raises:
            GraphRepositoryNotConnectedError: Khi graph đang có `id` trùng. Fail loud
                là đúng: nạp tiếp lên một graph đã hỏng danh tính chỉ làm hỏng thêm.
        """
        try:
            client.query(
                "CREATE CONSTRAINT entity_id_unique IF NOT EXISTS "
                "FOR (n:Entity) REQUIRE n.id IS UNIQUE"
            )
        except Exception as e:
            raise GraphRepositoryNotConnectedError(
                "Không tạo được ràng buộc UNIQUE trên Entity.id. Nguyên nhân thường gặp: "
                "graph đang chứa nhiều node cùng `id` từ lần nạp trước (phiên bản cũ định "
                "danh node bằng cặp (label, id)). Hãy dọn graph rồi nạp lại. "
                f"Lỗi gốc: {e}"
            ) from e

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
