"""Entity mô tả kết quả một lượt nạp tài liệu."""
from dataclasses import dataclass


@dataclass
class IngestionResult:
    """Kết quả một lượt nạp tài liệu vào Knowledge Graph.

    Attributes:
        source_path (str): Đường dẫn file hoặc thư mục đã xử lý.
        nodes_count (int): Số node đã nạp vào graph database.
        edges_count (int): Số edge đã nạp vào graph database.
        failed_chunks (int): Số chunk bóc tách thất bại. Lớn hơn 0 nghĩa là
            kết quả chỉ thành công một phần — người gọi phải thấy con số này.
    """
    source_path: str
    nodes_count: int
    edges_count: int
    failed_chunks: int
