from pydantic import BaseModel, Field

class IngestRequest(BaseModel):
    source_path: str = Field(description="Đường dẫn file hoặc thư mục chứa các file .md")

class IngestResponse(BaseModel):
    source_path: str
    nodes_count: int
    edges_count: int
    status: str

class ChatRequest(BaseModel):
    thread_id: str = Field(description="Định danh phiên hội thoại, do client sinh ra và tái sử dụng")
    question: str = Field(description="Câu hỏi tự nhiên cần tra cứu trong Knowledge Graph")
