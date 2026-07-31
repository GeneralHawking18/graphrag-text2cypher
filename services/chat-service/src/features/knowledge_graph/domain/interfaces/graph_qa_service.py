"""Interface chuẩn cho dịch vụ hỏi đáp đồ thị (Graph QA Service)."""
import abc
from typing import Any, AsyncIterator, Dict, List


class IGraphQAService(abc.ABC):
    """Quy định chuẩn giao tiếp với dịch vụ QA streaming, có nhớ hội thoại trên Knowledge Graph."""

    @abc.abstractmethod
    def stream_answer(self, thread_id: str, question: str) -> AsyncIterator[Dict[str, Any]]:
        """Trả lời câu hỏi dạng streaming. Mỗi event có "type": "token" | "citation" | "done" | "error"."""
        ...

    @abc.abstractmethod
    async def get_history(self, thread_id: str) -> List[Dict[str, Any]]:
        """Lấy lại toàn bộ lịch sử hội thoại đã lưu theo thread_id."""
        ...
