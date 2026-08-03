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


class InvalidGraphLabelError(Exception):
    """Raise khi label hoặc relation type không còn ký tự hợp lệ sau khi chuẩn hoá."""

    def __init__(self, raw_label: str) -> None:
        """Khởi tạo exception.

        Args:
            raw_label (str): Giá trị thô do LLM sinh ra, không chuẩn hoá được.
        """
        super().__init__(f"Label không hợp lệ sau khi chuẩn hoá: {raw_label!r}")
        self.raw_label = raw_label
