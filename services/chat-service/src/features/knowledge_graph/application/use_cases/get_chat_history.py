"""Use Case lấy lại lịch sử hội thoại."""
from dataclasses import dataclass
from typing import List

from src.features.knowledge_graph.domain.entities.chat_message import ChatMessage
from src.features.knowledge_graph.domain.interfaces.graph_question_answerer import (
    IGraphQuestionAnswerer,
)


@dataclass
class GetChatHistoryCommand:
    """Input payload cho Use Case lấy lịch sử.

    Attributes:
        thread_id (str): Định danh phiên hội thoại cần lấy lại.
    """
    thread_id: str


@dataclass
class GetChatHistoryUseCase:
    """Boundary lấy lại lịch sử hội thoại đã lưu.

    Tách khỏi `AskGraphQuestionUseCase` vì đây là hai ca sử dụng khác nhau. Trước đây
    chúng nằm chung một class, và method thứ hai còn nhận `str` thô thay vì Command.

    Attributes:
        question_answerer (IGraphQuestionAnswerer): Dịch vụ giữ lịch sử.
    """
    question_answerer: IGraphQuestionAnswerer

    async def execute(self, command: GetChatHistoryCommand) -> List[ChatMessage]:
        """Trả toàn bộ lịch sử theo thread_id.

        Args:
            command (GetChatHistoryCommand): Payload từ controller.

        Returns:
            List[ChatMessage]: Lịch sử theo thứ tự thời gian.
        """
        return await self.question_answerer.get_history(command.thread_id)
