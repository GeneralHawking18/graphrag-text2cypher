"""Hiện thực IGraphSchemaProvider bằng langchain_neo4j.Neo4jGraph."""
import asyncio

from langchain_neo4j import Neo4jGraph

from src.core.config import settings
from src.features.knowledge_graph.domain.interfaces.graph_schema_provider import (
    IGraphSchemaProvider,
)


class Neo4jSchemaProvider(IGraphSchemaProvider):
    """Bọc `Neo4jGraph` để client hạ tầng không lọt ra AI layer.

    Layer 5 (AI) được phép biết LangChain/LangGraph — đó là lý do nó tồn tại. Nhưng
    nó không được phép biết DB client. Trước đây `Neo4jGraph` xuất hiện thẳng trong
    signature của `create_chat_graph_agent` và `LangGraphChatService.__init__`.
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

        `Neo4jGraph.refresh_schema()` là I/O **đồng bộ**. Gọi trực tiếp trong một
        coroutine sẽ chặn event loop — kể cả các request khác đang chạy song song —
        trong suốt thời gian chờ Neo4j. `asyncio.to_thread` đẩy việc đó ra thread pool.

        Returns:
            str: Mô tả schema dạng văn bản.
        """
        await asyncio.to_thread(self._graph.refresh_schema)
        return self._graph.schema
