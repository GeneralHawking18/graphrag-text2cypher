"""Interface chuẩn cho dịch vụ nạp tài liệu."""
import abc

from src.features.knowledge_graph.domain.entities.ingestion_result import IngestionResult


class IIngestionService(abc.ABC):
    """Quy định chuẩn giao tiếp với dịch vụ nạp và bóc tách Knowledge Graph."""

    @abc.abstractmethod
    async def process_document(self, source_path: str) -> IngestionResult:
        """Thực hiện luồng xử lý tài liệu.

        Args:
            source_path (str): Đường dẫn file hoặc thư mục cần nạp.

        Raises:
            DocumentIngestionError: Khi luồng nạp thất bại.

        Returns:
            IngestionResult: Số node/edge đã nạp và số chunk lỗi.
        """
        ...
