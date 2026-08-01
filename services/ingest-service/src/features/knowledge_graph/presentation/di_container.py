"""Dependency Injection Container cho ingest-service."""
from dependency_injector import containers, providers

from src.features.knowledge_graph.ai.providers.gemini_chunk_extractor import (
    GeminiChunkExtractor,
)
from src.features.knowledge_graph.ai.providers.langgraph_ingestion_service import (
    LangGraphIngestionService,
)
from src.features.knowledge_graph.application.use_cases.ingest_documents import (
    IngestDocumentsUseCase,
)
from src.features.knowledge_graph.infrastructure.document_loaders.markdown_loader import (
    LocalMarkdownLoader,
)
from src.features.knowledge_graph.infrastructure.repositories.neo4j_repository import (
    Neo4jGraphRepository,
)


class KGContainer(containers.DeclarativeContainer):
    """Container tiêm phụ thuộc cho ingest-service."""

    # Infrastructure — tạo một lần cho cả process
    document_loader = providers.Singleton(LocalMarkdownLoader)
    graph_repository = providers.Singleton(Neo4jGraphRepository)

    # AI providers
    chunk_extractor = providers.Singleton(GeminiChunkExtractor)

    ingestion_service = providers.Singleton(
        LangGraphIngestionService,
        document_loader=document_loader,
        chunk_extractor=chunk_extractor,
        graph_repository=graph_repository,
    )

    # Use Cases — tạo mới mỗi request
    ingest_use_case = providers.Factory(
        IngestDocumentsUseCase,
        ingestion_service=ingestion_service,
    )
