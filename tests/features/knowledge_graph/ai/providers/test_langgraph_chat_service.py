from langchain_core.messages import AIMessageChunk
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from src.features.knowledge_graph.ai.providers.langgraph_chat_service import LangGraphChatService
from src.features.knowledge_graph.infrastructure.repositories.neo4j_read_only_query_service import (
    Neo4jReadOnlyQueryService,
)
from langchain_neo4j import Neo4jGraph
from src.core.config import settings
import uuid


async def test_stream_answer_yields_token_citation_done_and_persists_history():
    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content="RETURN 1 AS value"),
        AIMessageChunk(content="Đây là câu trả lời test."),
    ]))
    qa_graph = Neo4jGraph(url=settings.NEO4J_URI, username=settings.NEO4J_USERNAME, password=settings.NEO4J_PASSWORD)
    read_only_service = Neo4jReadOnlyQueryService()
    service = LangGraphChatService(llm=llm, qa_graph=qa_graph, read_only_service=read_only_service)
    thread_id = f"test-{uuid.uuid4()}"

    events = [event async for event in service.stream_answer(thread_id, "test question")]

    types = [e["type"] for e in events]
    assert types == ["token"] * (len(types) - 2) + ["citation", "done"]
    assert "".join(e["content"] for e in events if e["type"] == "token") == "Đây là câu trả lời test."

    history = await service.get_history(thread_id)
    assert [h["role"] for h in history] == ["human", "ai"]
    assert history[1]["content"] == "Đây là câu trả lời test."

    await read_only_service.close()
