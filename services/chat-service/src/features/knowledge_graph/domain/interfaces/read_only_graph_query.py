"""Interface chuẩn cho truy vấn chỉ-đọc trên Knowledge Graph."""
import abc
from typing import Any, Dict, List, Optional


class IReadOnlyGraphQuery(abc.ABC):
    """Interface cho truy vấn Cypher chỉ-đọc trên Knowledge Graph (dùng bởi chat pipeline)."""

    @abc.abstractmethod
    async def run_read_query(self, query: str, parameters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Thực thi truy vấn trong read transaction.

        Args:
            query (str): Câu truy vấn cần chạy. Dùng `CypherQuery` để có bảo đảm rằng
                nó đã qua bộ lọc chỉ-đọc ở tầng ứng dụng.
            parameters (Optional[Dict[str, Any]]): Tham số cho câu truy vấn.

        Raises:
            GraphQueryError: Khi database từ chối câu lệnh — bao gồm cả trường hợp
                câu lệnh ghi bị chặn bởi access mode của read transaction.

        Returns:
            List[Dict[str, Any]]: Các bản ghi kết quả.
        """
        ...
