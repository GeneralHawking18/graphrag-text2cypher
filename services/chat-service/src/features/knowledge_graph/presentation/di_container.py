"""Dependency Injection Container cho chat-service."""
from dependency_injector import containers, providers
from langchain.chat_models import init_chat_model

from src.core.config import settings
from src.features.knowledge_graph.ai.providers.langgraph_chat_service import (
    LangGraphChatService,
)
from src.features.knowledge_graph.application.use_cases.ask_graph_question import (
    AskGraphQuestionUseCase,
)
from src.features.knowledge_graph.application.use_cases.get_chat_history import (
    GetChatHistoryUseCase,
)
from src.features.knowledge_graph.infrastructure.repositories.neo4j_read_only_query_service import (
    Neo4jReadOnlyQueryService,
)
from src.features.knowledge_graph.infrastructure.repositories.neo4j_schema_provider import (
    Neo4jSchemaProvider,
)


class KGContainer(containers.DeclarativeContainer):
    """Container tiêm phụ thuộc cho chat-service.

    `Neo4jGraph` giờ chỉ còn xuất hiện bên trong `Neo4jSchemaProvider` — trước đây nó
    được dựng thẳng ở đây và truyền xuyên xuống layer AI.
    """

    # Infrastructure — Singleton vì giữ connection pool, tạo một lần cho cả process
    read_only_query_service = providers.Singleton(Neo4jReadOnlyQueryService)
    schema_provider = providers.Singleton(Neo4jSchemaProvider)

    # AI providers
    chat_llm = providers.Singleton(init_chat_model, settings.LLM_MODEL, temperature=0.0)
    question_answerer = providers.Singleton(
        LangGraphChatService,
        llm=chat_llm,
        schema_provider=schema_provider,
        read_only_service=read_only_query_service,
    )

    # Use Cases — Factory vì tạo mới mỗi request, không giữ state giữa các lượt
    ask_question_use_case = providers.Factory(
        AskGraphQuestionUseCase,
        question_answerer=question_answerer,
    )
    get_history_use_case = providers.Factory(
        GetChatHistoryUseCase,
        question_answerer=question_answerer,
    )
