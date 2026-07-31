from dataclasses import dataclass
from src.core.logging import logger
from src.features.knowledge_graph.domain.interfaces.ingestion_service import IIngestionService

@dataclass
class IngestDocumentsCommand:
    """Input payload cho UseCase nạp tài liệu."""
    source_path: str

@dataclass
class IngestDocumentsUseCase:
    """Use Case điều phối luồng nạp tài liệu và trích xuất Knowledge Graph (Thin Orchestrator)."""

    ingestion_service: IIngestionService

    async def execute(self, command: IngestDocumentsCommand) -> dict:
        logger.info(f"[IngestDocumentsUseCase] Bắt đầu xử lý tài liệu từ: {command.source_path}")
        result = await self.ingestion_service.process_document(command.source_path)
        logger.info(f"[IngestDocumentsUseCase] Hoàn thành: Trích xuất được {result['nodes_count']} nodes và {result['edges_count']} edges.")
        return result
