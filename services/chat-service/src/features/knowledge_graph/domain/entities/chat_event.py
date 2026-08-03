"""Typed event cho luồng hỏi đáp streaming trên Knowledge Graph.

Thay cho `dict` thô làm hợp đồng xuyên layer. Việc serialize sang JSON cho SSE thuộc
trách nhiệm của Presentation — domain không biết hình dạng wire.
"""
from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class TokenEvent:
    """Một mảnh câu trả lời đang được stream về client.

    Attributes:
        content (str): Đoạn văn bản, luôn là chuỗi phẳng.
    """
    content: str


@dataclass
class CitationEvent:
    """Nguồn trích dẫn cho câu trả lời.

    Attributes:
        query (str): Câu truy vấn đã chạy, dưới dạng chuỗi thuần. Cố ý KHÔNG dùng
            `CypherQuery` ở đây: domain event không nên mang tên ngôn ngữ truy vấn của
            một vendor cụ thể, vì đó là chỗ rò rỉ hạ tầng.
        rows (List[Dict[str, Any]]): Kết quả thô trả về từ database.
    """
    query: str
    rows: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class DoneEvent:
    """Báo hiệu lượt trả lời đã kết thúc bình thường."""


@dataclass
class ErrorEvent:
    """Lỗi xảy ra trong lượt trả lời.

    Attributes:
        message (str): Thông điệp an toàn để hiển thị cho người dùng.
    """
    message: str


ChatEvent = TokenEvent | CitationEvent | DoneEvent | ErrorEvent
