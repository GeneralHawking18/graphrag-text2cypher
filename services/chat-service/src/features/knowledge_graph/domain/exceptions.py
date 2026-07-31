"""Typed domain exceptions cho Knowledge Graph feature."""

class GraphQueryError(Exception):
    """Raise khi có lỗi trong quá trình truy vấn Knowledge Graph."""
    def __init__(self, message: str) -> None:
        super().__init__(f"Lỗi truy vấn đồ thị: {message}")
        self.message = message

class DocumentIngestionError(Exception):
    """Raise khi có lỗi trong quá trình nạp và trích xuất tài liệu."""
    def __init__(self, message: str) -> None:
        super().__init__(f"Lỗi nạp tài liệu: {message}")
        self.message = message
