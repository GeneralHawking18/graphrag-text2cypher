"""Interface chuẩn cho dịch vụ nạp tài liệu (Ingestion Service)."""
import abc

class IIngestionService(abc.ABC):
    """Quy định chuẩn giao tiếp với dịch vụ nạp và trích xuất Knowledge Graph."""

    @abc.abstractmethod
    async def process_document(self, source_path: str) -> dict:
        """Thực hiện luồng xử lý tài liệu.
        
        Args:
            source_path (str): Đường dẫn tới tài liệu.
            
        Returns:
            dict: Thông tin kết quả nạp (số lượng node, edge, status, etc).
            
        Raises:
            DocumentIngestionError: Nếu có lỗi trong quá trình xử lý.
        """
        ...
