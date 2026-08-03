"""Typed domain exceptions cho Knowledge Graph feature (chat-service)."""


class GraphQueryError(Exception):
    """Raise khi truy vấn Knowledge Graph thất bại hoặc bị từ chối."""

    def __init__(self, message: str) -> None:
        """Khởi tạo exception.

        Args:
            message (str): Mô tả nguyên nhân thất bại.
        """
        super().__init__(f"Lỗi truy vấn đồ thị: {message}")
        self.message = message
