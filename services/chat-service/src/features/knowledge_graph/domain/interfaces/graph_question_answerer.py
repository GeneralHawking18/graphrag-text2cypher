"""Interface chuẩn cho dịch vụ hỏi đáp trên Knowledge Graph."""
import abc
from typing import AsyncIterator, List

from src.features.knowledge_graph.domain.entities.chat_event import ChatEvent
from src.features.knowledge_graph.domain.entities.chat_message import ChatMessage


class IGraphQuestionAnswerer(abc.ABC):
    """Dịch vụ hỏi đáp streaming, có nhớ hội thoại, trên Knowledge Graph.

    Tên tránh viết tắt "QA" vì nó mơ hồ — Question Answering hay Quality Assurance.
    Giữ chữ "Graph" vì đồ thị là domain concept của feature này, không phải chi tiết
    vendor; tên vendor chỉ xuất hiện ở tên implementation.
    """

    @abc.abstractmethod
    def stream_answer(self, thread_id: str, question: str) -> AsyncIterator[ChatEvent]:
        """Trả lời câu hỏi dạng streaming.

        Args:
            thread_id (str): Định danh phiên hội thoại.
            question (str): Câu hỏi tự nhiên của người dùng.

        Yields:
            ChatEvent: `TokenEvent` nhiều lần, rồi `CitationEvent`, rồi `DoneEvent`.
                Hoặc `ErrorEvent` nếu thất bại.
        """
        ...

    @abc.abstractmethod
    async def get_history(self, thread_id: str) -> List[ChatMessage]:
        """Lấy lại toàn bộ lịch sử hội thoại đã lưu.

        Args:
            thread_id (str): Định danh phiên hội thoại.

        Returns:
            List[ChatMessage]: Lịch sử theo thứ tự thời gian.
        """
        ...
