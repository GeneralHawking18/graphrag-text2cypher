"""Typed domain exceptions cho Knowledge Graph feature (ingest-service)."""


class DocumentIngestionError(Exception):
    """Raise khi luồng nạp tài liệu thất bại ở mức tổng thể."""

    def __init__(self, message: str) -> None:
        """Khởi tạo exception.

        Args:
            message (str): Mô tả nguyên nhân thất bại.
        """
        super().__init__(f"Lỗi nạp tài liệu: {message}")
        self.message = message


class GraphExtractionError(Exception):
    """Raise khi LLM không bóc tách được đồ thị từ văn bản."""

    def __init__(self, message: str) -> None:
        """Khởi tạo exception.

        Args:
            message (str): Mô tả nguyên nhân thất bại.
        """
        super().__init__(f"Lỗi bóc tách đồ thị: {message}")
        self.message = message


class GraphRepositoryNotConnectedError(Exception):
    """Raise khi không kết nối được tới graph database."""

    def __init__(self, message: str) -> None:
        """Khởi tạo exception.

        Args:
            message (str): Mô tả nguyên nhân không kết nối được.
        """
        super().__init__(f"Không kết nối được graph database: {message}")
        self.message = message
