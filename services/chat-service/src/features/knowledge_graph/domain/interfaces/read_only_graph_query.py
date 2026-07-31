import abc
from typing import Any, Dict, List, Optional


class IReadOnlyGraphQuery(abc.ABC):
    """Interface cho truy vấn Cypher chỉ-đọc trên Knowledge Graph (dùng bởi chat pipeline)."""

    @abc.abstractmethod
    async def run_read_query(self, query: str, parameters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Thực thi câu Cypher trong read transaction. Raises GraphQueryError nếu là câu lệnh ghi."""
        ...
