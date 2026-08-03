"""Pydantic schema cho Knowledge Graph Ingestion API."""
from pydantic import BaseModel, Field


class IngestRequest(BaseModel):
    """Dữ liệu đầu vào từ client."""
    source_path: str = Field(description="Đường dẫn file hoặc thư mục chứa các file .md")


class IngestResponse(BaseModel):
    """Kết quả nạp tài liệu trả về client."""
    source_path: str = Field(description="Đường dẫn đã xử lý")
    nodes_count: int = Field(description="Số node đã nạp vào graph")
    edges_count: int = Field(description="Số edge đã nạp vào graph")
    failed_chunks: int = Field(
        description="Số chunk bóc tách thất bại. Lớn hơn 0 nghĩa là kết quả chỉ thành công một phần"
    )
    status: str = Field(description="Trạng thái luồng xử lý")
