"""Implementation of IIngestionService using LangGraph."""
from src.features.knowledge_graph.ai.agents.langgraph.graph import create_knowledge_graph_agent
from src.features.knowledge_graph.domain.interfaces.document_loader import IDocumentLoader
from src.features.knowledge_graph.domain.interfaces.graph_repository import IGraphRepository
from src.features.knowledge_graph.domain.interfaces.ingestion_service import IIngestionService
from src.features.knowledge_graph.domain.exceptions import DocumentIngestionError
from src.features.knowledge_graph.ai.providers.llm_extractor import GeminiGraphExtractor
from src.core.logging import logger


class LangGraphIngestionService(IIngestionService):
    """Langgraph adapter cho Ingestion Service."""

    def __init__(
        self,
        document_loader: IDocumentLoader,
        graph_extractor: GeminiGraphExtractor,
        graph_repository: IGraphRepository,
    ) -> None:
        self.agent = create_knowledge_graph_agent(document_loader, graph_extractor, graph_repository)

    async def process_document(self, source_path: str) -> dict:
        """Thực hiện luồng trích xuất bằng agent langgraph."""
        try:
            initial_state = {
                "source_path": source_path,
                "chunks": [],
                "extracted_nodes": [],
                "extracted_edges": [],
                "status": "started"
            }
            final_state = await self.agent.ainvoke(initial_state)
            return {
                "source_path": source_path,
                "nodes_count": len(final_state.get("extracted_nodes", [])),
                "edges_count": len(final_state.get("extracted_edges", [])),
                "status": final_state.get("status", "completed")
            }
        except Exception as e:
            logger.error(f"[LangGraphIngestionService] Lỗi khi xử lý tài liệu: {e}")
            raise DocumentIngestionError(str(e)) from e
