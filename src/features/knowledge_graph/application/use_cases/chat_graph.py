from dataclasses import dataclass
from typing import Any, AsyncIterator, Dict, List
from src.core.logging import logger
from src.features.knowledge_graph.domain.interfaces.graph_qa_service import IGraphQAService

@dataclass
class ChatGraphCommand:
    """Input payload cho UseCase hỏi đáp đồ thị."""
    thread_id: str
    question: str

@dataclass
class ChatGraphUseCase:
    """Use Case hỏi đáp tự nhiên, streaming và có nhớ hội thoại trên sơ đồ tri thức Neo4j."""

    graph_qa_service: IGraphQAService

    async def execute(self, command: ChatGraphCommand) -> AsyncIterator[Dict[str, Any]]:
        logger.info(f"[ChatGraphUseCase] thread={command.thread_id} question='{command.question}'")
        async for event in self.graph_qa_service.stream_answer(command.thread_id, command.question):
            yield event

    async def get_history(self, thread_id: str) -> List[Dict[str, Any]]:
        return await self.graph_qa_service.get_history(thread_id)
