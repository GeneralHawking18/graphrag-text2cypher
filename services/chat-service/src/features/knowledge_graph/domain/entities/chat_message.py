"""Entity mô tả một tin nhắn trong lịch sử hội thoại."""
from dataclasses import dataclass


@dataclass
class ChatMessage:
    """Một tin nhắn đã lưu trong lịch sử hội thoại.

    Attributes:
        role (str): Vai của người gửi — "human" hoặc "ai".
        content (str): Nội dung dạng chuỗi phẳng. Phải luôn là chuỗi, kể cả khi
            message gốc được lưu với content dạng list content-block (phản hồi của
            Gemini) — dùng `.text` chứ không phải `.content` khi chuyển đổi.
    """
    role: str
    content: str
