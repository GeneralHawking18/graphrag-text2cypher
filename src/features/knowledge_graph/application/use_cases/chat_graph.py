from dataclasses import dataclass
from src.core.logging import logger
from src.features.knowledge_graph.domain.interfaces.graph_qa_service import IGraphQAService
from src.features.knowledge_graph.domain.exceptions import GraphQueryError

@dataclass
class ChatGraphCommand:
    """Input payload cho UseCase hỏi đáp đồ thị."""
    question: str

@dataclass
class ChatGraphUseCase:
    """Use Case hỏi đáp tự nhiên dựa trên sơ đồ tri thức Neo4j."""

    graph_qa_service: IGraphQAService

    async def execute(self, command: ChatGraphCommand) -> str:
        logger.info(f"[ChatGraphUseCase] Xử lý câu hỏi: '{command.question}'")
        result = await self.graph_qa_service.ask_question(command.question)
        return result
