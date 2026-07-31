from dataclasses import dataclass
from typing import Any, AsyncIterator, Dict, List
from src.features.knowledge_graph.domain.interfaces.graph_qa_service import IGraphQAService

@dataclass
class ChatGraphUseCase:
    """Use Case hỏi đáp tự nhiên, streaming và có nhớ hội thoại trên sơ đồ tri thức Neo4j."""

    graph_qa_service: IGraphQAService

    def stream_answer(self, thread_id: str, question: str) -> AsyncIterator[Dict[str, Any]]:
        return self.graph_qa_service.stream_answer(thread_id, question)

    async def get_history(self, thread_id: str) -> List[Dict[str, Any]]:
        return await self.graph_qa_service.get_history(thread_id)
