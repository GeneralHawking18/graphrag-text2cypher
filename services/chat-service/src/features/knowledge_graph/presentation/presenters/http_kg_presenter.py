"""Pydantic schema và bộ chuyển đổi wire cho Knowledge Graph Chat API."""
from typing import Any, Dict, List

from pydantic import BaseModel, Field

from src.features.knowledge_graph.domain.entities.chat_event import (
    ChatEvent,
    CitationEvent,
    DoneEvent,
    ErrorEvent,
    TokenEvent,
)
from src.features.knowledge_graph.domain.entities.chat_message import ChatMessage


class ChatRequest(BaseModel):
    """Dữ liệu đầu vào cho endpoint chat."""
    thread_id: str = Field(description="Định danh phiên hội thoại, do client sinh ra và tái sử dụng")
    question: str = Field(description="Câu hỏi tự nhiên cần tra cứu trong Knowledge Graph")


class ChatMessageResponse(BaseModel):
    """Một tin nhắn trả về client."""
    role: str = Field(description='Vai người gửi: "human" hoặc "ai"')
    content: str = Field(description="Nội dung tin nhắn")


class ChatHistoryResponse(BaseModel):
    """Lịch sử hội thoại trả về client."""
    thread_id: str = Field(description="Định danh phiên hội thoại")
    messages: List[ChatMessageResponse] = Field(description="Lịch sử theo thứ tự thời gian")


def chat_event_to_wire(event: ChatEvent) -> Dict[str, Any]:
    """Chuyển typed domain event thành payload JSON cho SSE.

    Hình dạng wire giữ **đúng nguyên** hợp đồng hiện tại với `chat-ui`, nên
    `services/chat-ui/app.py` không phải sửa dòng nào. Đây là chỗ duy nhất biết đến
    hình dạng đó — domain không biết gì về wire.

    Args:
        event (ChatEvent): Event từ domain.

    Raises:
        ValueError: Nếu gặp loại event chưa được hỗ trợ. Fail loud thay vì bỏ qua im
            lặng, vì một event bị bỏ rơi sẽ làm client treo chờ mãi.

    Returns:
        Dict[str, Any]: Payload sẵn sàng `json.dumps`.
    """
    if isinstance(event, TokenEvent):
        return {"type": "token", "content": event.content}
    if isinstance(event, CitationEvent):
        return {"type": "citation", "cypher_query": event.query, "query_result": event.rows}
    if isinstance(event, DoneEvent):
        return {"type": "done"}
    if isinstance(event, ErrorEvent):
        return {"type": "error", "message": event.message}
    raise ValueError(f"Loại ChatEvent chưa được hỗ trợ: {type(event).__name__}")


def to_history_response(thread_id: str, messages: List[ChatMessage]) -> ChatHistoryResponse:
    """Gói danh sách ChatMessage thành response schema.

    Args:
        thread_id (str): Định danh phiên hội thoại.
        messages (List[ChatMessage]): Lịch sử từ Use Case.

    Returns:
        ChatHistoryResponse: Response đã có kiểu.
    """
    return ChatHistoryResponse(
        thread_id=thread_id,
        messages=[ChatMessageResponse(role=m.role, content=m.content) for m in messages],
    )
