"""Hiện thực IIngestionService bằng LangGraph workflow."""
from src.core.logging import logger
from src.features.knowledge_graph.ai.agents.langgraph.graph import (
    create_knowledge_graph_agent,
)
from src.features.knowledge_graph.domain.entities.ingestion_result import IngestionResult
from src.features.knowledge_graph.domain.exceptions import (
    DocumentIngestionError,
    GraphExtractionError,
    GraphRepositoryNotConnectedError,
    InvalidGraphLabelError,
)
from src.features.knowledge_graph.domain.interfaces.chunk_extractor import IChunkExtractor
from src.features.knowledge_graph.domain.interfaces.document_loader import IDocumentLoader
from src.features.knowledge_graph.domain.interfaces.graph_repository import IGraphRepository
from src.features.knowledge_graph.domain.interfaces.ingestion_service import IIngestionService


class LangGraphIngestionService(IIngestionService):
    """Điều phối luồng nạp tài liệu bằng LangGraph workflow."""

    def __init__(
        self,
        document_loader: IDocumentLoader,
        chunk_extractor: IChunkExtractor,
        graph_repository: IGraphRepository,
    ) -> None:
        """Dựng workflow với các dependency đã tiêm.

        Args:
            document_loader (IDocumentLoader): Interface tải và băm tài liệu.
            chunk_extractor (IChunkExtractor): Interface bóc tách từng chunk.
            graph_repository (IGraphRepository): Interface lưu đồ thị.
        """
        self.agent = create_knowledge_graph_agent(
            loader=document_loader,
            extractor=chunk_extractor,
            repo=graph_repository,
        )

    async def process_document(self, source_path: str) -> IngestionResult:
        """Chạy workflow và gói kết quả thành entity có kiểu.

        Args:
            source_path (str): Đường dẫn cần nạp.

        Raises:
            DocumentIngestionError: Khi bóc tách hoặc lưu thất bại. Bắt đủ **cả ba**
                domain exception có thể nổi lên từ workflow — thiếu
                `InvalidGraphLabelError` thì một label do LLM sinh ra mà chuẩn hoá
                thành rỗng sẽ lọt ra thành 500 trần, tệ hơn cả `except Exception`
                cũ. Lỗi ngoài ba loại đó vẫn propagate nguyên trạng để không che
                lỗi lập trình.

        Returns:
            IngestionResult: Số node/edge đã nạp và số chunk lỗi.
        """
        initial_state = {
            "source_path": source_path,
            "chunks": [],
            "extracted_nodes": [],
            "extracted_edges": [],
            "failed_chunks": 0,
            "status": "started",
        }
        try:
            final_state = await self.agent.ainvoke(initial_state)
        except (
            GraphExtractionError,
            GraphRepositoryNotConnectedError,
            InvalidGraphLabelError,
        ) as e:
            logger.error(f"[LangGraphIngestionService] Lỗi khi xử lý tài liệu: {e}")
            raise DocumentIngestionError(str(e)) from e

        return IngestionResult(
            source_path=source_path,
            nodes_count=len(final_state.get("extracted_nodes", [])),
            edges_count=len(final_state.get("extracted_edges", [])),
            failed_chunks=final_state.get("failed_chunks", 0),
        )
