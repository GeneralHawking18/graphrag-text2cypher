from dependency_injector import containers, providers
from langchain.chat_models import init_chat_model
from langchain_neo4j import Neo4jGraph
from src.core.config import settings
from src.features.knowledge_graph.application.use_cases.ingest_documents import IngestDocumentsUseCase
from src.features.knowledge_graph.application.use_cases.chat_graph import ChatGraphUseCase
from src.features.knowledge_graph.ai.providers.langgraph_chat_service import LangGraphChatService
from src.features.knowledge_graph.ai.providers.langgraph_ingestion_service import LangGraphIngestionService
from src.features.knowledge_graph.infrastructure.document_loaders.markdown_loader import LocalMarkdownLoader
from src.features.knowledge_graph.ai.providers.llm_extractor import GeminiGraphExtractor
from src.features.knowledge_graph.infrastructure.repositories.neo4j_repository import Neo4jGraphRepository
from src.features.knowledge_graph.infrastructure.repositories.neo4j_read_only_query_service import (
    Neo4jReadOnlyQueryService,
)

class KGContainer(containers.DeclarativeContainer):
    """Container tiêm phụ thuộc cho Feature Knowledge Graph."""

    # Infrastructure
    document_loader = providers.Singleton(LocalMarkdownLoader)
    graph_repository = providers.Singleton(Neo4jGraphRepository)
    read_only_query_service = providers.Singleton(Neo4jReadOnlyQueryService)

    # AI Services & Extractors
    graph_extractor = providers.Singleton(GeminiGraphExtractor)
    chat_llm = providers.Singleton(init_chat_model, settings.LLM_MODEL, temperature=0.0)
    qa_graph = providers.Singleton(
        Neo4jGraph,
        url=settings.NEO4J_URI,
        username=settings.NEO4J_USERNAME,
        password=settings.NEO4J_PASSWORD,
    )
    graph_qa_service = providers.Singleton(
        LangGraphChatService,
        llm=chat_llm,
        qa_graph=qa_graph,
        read_only_service=read_only_query_service,
    )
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
