"""Implementation of IIngestionService using LangGraph."""
from src.features.knowledge_graph.ai.agents.langgraph.graph import create_knowledge_graph_agent
from src.features.knowledge_graph.domain.interfaces.ingestion_service import IIngestionService
from src.features.knowledge_graph.domain.exceptions import DocumentIngestionError
from src.core.logging import logger


class LangGraphIngestionService(IIngestionService):
    """Langgraph adapter cho Ingestion Service."""
    
    def __init__(self) -> None:
        self.agent = create_knowledge_graph_agent()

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
            
            nodes_count = len(final_state.get("extracted_nodes", []))
            edges_count = len(final_state.get("extracted_edges", []))
            
            return {
                "source_path": source_path,
                "nodes_count": nodes_count,
                "edges_count": edges_count,
                "status": final_state.get("status", "completed")
            }

        except Exception as e:
            logger.error(f"[LangGraphIngestionService] Lỗi khi xử lý tài liệu: {e}")
            raise DocumentIngestionError(str(e)) from e
