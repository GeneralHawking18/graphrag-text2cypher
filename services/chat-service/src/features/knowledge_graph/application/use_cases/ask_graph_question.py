"""Use Case hỏi đáp trên Knowledge Graph."""
from dataclasses import dataclass
from typing import AsyncIterator

from src.core.logging import logger
from src.features.knowledge_graph.domain.entities.chat_event import ChatEvent
from src.features.knowledge_graph.domain.interfaces.graph_question_answerer import (
    IGraphQuestionAnswerer,
)


@dataclass
class AskGraphQuestionCommand:
    """Input payload cho Use Case hỏi đáp.

    Attributes:
        thread_id (str): Định danh phiên hội thoại, do client sinh và tái dùng.
        question (str): Câu hỏi tự nhiên cần tra cứu.
    """
    thread_id: str
    question: str


@dataclass
class AskGraphQuestionUseCase:
    """Boundary giữa HTTP và dịch vụ hỏi đáp đồ thị.

    Attributes:
        question_answerer (IGraphQuestionAnswerer): Dịch vụ trả lời streaming.
    """
    question_answerer: IGraphQuestionAnswerer

    async def execute(self, command: AskGraphQuestionCommand) -> AsyncIterator[ChatEvent]:
        """Chuyển tiếp luồng event từ dịch vụ trả lời.

        Args:
            command (AskGraphQuestionCommand): Payload từ controller.

        Yields:
            ChatEvent: Event trả lời theo thứ tự dịch vụ phát ra.
        """
        logger.info(
            f"[AskGraphQuestion] thread={command.thread_id} question='{command.question}'"
        )
        async for event in self.question_answerer.stream_answer(
            command.thread_id, command.question
        ):
            yield event
