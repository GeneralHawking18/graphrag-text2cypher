from pydantic import BaseModel, Field

class ChatRequest(BaseModel):
    thread_id: str = Field(description="Định danh phiên hội thoại, do client sinh ra và tái sử dụng")
    question: str = Field(description="Câu hỏi tự nhiên cần tra cứu trong Knowledge Graph")
