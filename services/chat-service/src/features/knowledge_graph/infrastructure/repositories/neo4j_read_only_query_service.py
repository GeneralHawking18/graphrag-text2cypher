"""Hiện thực IReadOnlyGraphQuery bằng driver Neo4j gốc."""
from typing import Any, Dict, List, Optional
from neo4j import AsyncGraphDatabase, RoutingControl
from neo4j.exceptions import ClientError
from src.core.config import settings
from src.core.logging import logger
from src.features.knowledge_graph.domain.interfaces.read_only_graph_query import IReadOnlyGraphQuery
from src.features.knowledge_graph.domain.exceptions import GraphQueryError


class Neo4jReadOnlyQueryService(IReadOnlyGraphQuery):
    """Thực thi Cypher chỉ-đọc bằng driver Neo4j gốc (RoutingControl.READ).

    Neo4j 5.20 Community Edition không có RBAC/tài khoản riêng, nên việc chặn ghi
    dựa vào access mode của transaction — Neo4j server tự từ chối câu lệnh ghi khi
    chạy trong read transaction (Neo.ClientError.Statement.AccessMode), bất kể edition.
    """

    def __init__(self) -> None:
        """Khởi tạo driver Neo4j async dùng cấu hình tập trung."""
        self._driver = AsyncGraphDatabase.driver(
            settings.NEO4J_URI,
            auth=(settings.NEO4J_USERNAME, settings.NEO4J_PASSWORD),
        )

    async def run_read_query(self, query: str, parameters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Thực thi truy vấn trong read transaction.

        Args:
            query (str): Câu truy vấn cần chạy.
            parameters (Optional[Dict[str, Any]]): Tham số cho câu truy vấn.

        Raises:
            GraphQueryError: Khi Neo4j từ chối câu lệnh, gồm cả trường hợp câu lệnh
                ghi bị chặn bởi access mode (`Neo.ClientError.Statement.AccessMode`).

        Returns:
            List[Dict[str, Any]]: Các bản ghi kết quả đã chuyển sang dict.
        """
        try:
            records, _, _ = await self._driver.execute_query(
                query, parameters_=parameters or {}, routing_=RoutingControl.READ
            )
            return [r.data() for r in records]
        except ClientError as e:
            logger.error(f"[Neo4jReadOnlyQueryService] Neo4j từ chối câu lệnh: {e}")
            raise GraphQueryError(f"Neo4j từ chối câu lệnh: {e}") from e

    async def close(self) -> None:
        """Đóng driver và giải phóng connection pool."""
        await self._driver.close()
