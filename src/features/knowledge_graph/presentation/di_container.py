from dependency_injector import containers, providers
from src.features.knowledge_graph.application.use_cases.ingest_documents import IngestDocumentsUseCase
from src.features.knowledge_graph.application.use_cases.chat_graph import ChatGraphUseCase
from src.features.knowledge_graph.ai.providers.langchain_graph_qa_service import LangchainGraphQAService
from src.features.knowledge_graph.ai.providers.langgraph_ingestion_service import LangGraphIngestionService
from src.features.knowledge_graph.infrastructure.document_loaders.markdown_loader import LocalMarkdownLoader
from src.features.knowledge_graph.ai.providers.llm_extractor import GeminiGraphExtractor
from src.features.knowledge_graph.infrastructure.repositories.neo4j_repository import Neo4jGraphRepository

class KGContainer(containers.DeclarativeContainer):
    """Container tiêm phụ thuộc cho Feature Knowledge Graph."""

    # Infrastructure
    document_loader = providers.Singleton(LocalMarkdownLoader)
    graph_repository = providers.Singleton(Neo4jGraphRepository)

    # AI Services & Extractors
    graph_extractor = providers.Singleton(GeminiGraphExtractor)
    graph_qa_service = providers.Singleton(LangchainGraphQAService)
    ingestion_service = providers.Singleton(
        LangGraphIngestionService,
        document_loader=document_loader,
        graph_extractor=graph_extractor,
        graph_repository=graph_repository,
    )

    # Use Cases
    ingest_use_case = providers.Factory(
        IngestDocumentsUseCase,
        ingestion_service=ingestion_service
    )
    chat_use_case = providers.Factory(
        ChatGraphUseCase,
        graph_qa_service=graph_qa_service
    )
