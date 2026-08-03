"""Use Case nạp tài liệu và bóc tách Knowledge Graph."""
from dataclasses import dataclass

from src.core.logging import logger
from src.features.knowledge_graph.domain.entities.ingestion_result import IngestionResult
from src.features.knowledge_graph.domain.interfaces.ingestion_service import IIngestionService


@dataclass
class IngestDocumentsCommand:
    """Input payload cho Use Case nạp tài liệu.

    Attributes:
        source_path (str): Đường dẫn file hoặc thư mục chứa tài liệu.
    """
    source_path: str


@dataclass
class IngestDocumentsUseCase:
    """Boundary giữa HTTP và dịch vụ nạp tài liệu.

    Attributes:
        ingestion_service (IIngestionService): Dịch vụ nạp và bóc tách.
    """
    ingestion_service: IIngestionService

    async def execute(self, command: IngestDocumentsCommand) -> IngestionResult:
        """Chuyển tiếp yêu cầu nạp tài liệu sang dịch vụ.

        Args:
            command (IngestDocumentsCommand): Payload từ controller.

        Raises:
            DocumentIngestionError: Khi nạp hoặc bóc tách thất bại.

        Returns:
            IngestionResult: Số node/edge đã nạp và số chunk lỗi.
        """
        logger.info(f"[IngestDocuments] Bắt đầu xử lý: {command.source_path}")
        result = await self.ingestion_service.process_document(command.source_path)
        logger.info(
            f"[IngestDocuments] Hoàn thành: {result.nodes_count} nodes, "
            f"{result.edges_count} edges, {result.failed_chunks} chunk lỗi."
        )
        return result
