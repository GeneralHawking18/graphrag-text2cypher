import pytest
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel, GenericFakeChatModel
from src.features.knowledge_graph.ai.providers.langgraph_chat_service import LangGraphChatService
from src.features.knowledge_graph.infrastructure.repositories.neo4j_read_only_query_service import (
    Neo4jReadOnlyQueryService,
)
from src.features.knowledge_graph.domain.entities.chat_event import (
    CitationEvent,
    DoneEvent,
    TokenEvent,
)
from src.features.knowledge_graph.infrastructure.repositories.neo4j_schema_provider import (
    Neo4jSchemaProvider,
)
import uuid

pytestmark = pytest.mark.integration


async def test_stream_answer_yields_token_citation_done_and_persists_history():
    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content="RETURN 1 AS value"),
        AIMessageChunk(content="Đây là câu trả lời test."),
    ]))
    read_only_service = Neo4jReadOnlyQueryService()
    service = LangGraphChatService(
        llm=llm,
        schema_provider=Neo4jSchemaProvider(),
        read_only_service=read_only_service,
    )
    thread_id = f"test-{uuid.uuid4()}"

    events = [event async for event in service.stream_answer(thread_id, "test question")]

    types = [type(e).__name__ for e in events]
    assert types == ["TokenEvent"] * (len(types) - 2) + ["CitationEvent", "DoneEvent"]
    token_text = "".join(e.content for e in events if isinstance(e, TokenEvent))
    assert token_text == "Đây là câu trả lời test."

    history = await service.get_history(thread_id)
    assert [m.role for m in history] == ["human", "ai"]
    assert history[1].content == "Đây là câu trả lời test."

    await read_only_service.close()


async def test_stream_answer_flattens_list_shaped_content_from_real_gemini_style_response():
    """Regression: `google_genai:gemini-*` responses have LIST-shaped `.content`
    (content blocks), not a plain string. `FakeMessagesListChatModel` (unlike
    `GenericFakeChatModel`, whose `_stream` hard-rejects non-string content) faithfully
    replays such a response through `.astream(..., stream_mode="messages")`, exercising
    the exact `chunk.text` / `m.text` accessors this service relies on."""
    llm = FakeMessagesListChatModel(responses=[
        AIMessage(content=[{"type": "text", "text": "RETURN 1 AS value", "extras": {}}], id="cypher-msg"),
        AIMessage(
            content=[{"type": "text", "text": "Đây là câu trả lời test (list-shaped).", "extras": {}}],
            id="answer-msg",
        ),
    ])
    read_only_service = Neo4jReadOnlyQueryService()
    service = LangGraphChatService(
        llm=llm,
        schema_provider=Neo4jSchemaProvider(),
        read_only_service=read_only_service,
    )
    thread_id = f"test-{uuid.uuid4()}"

    events = [event async for event in service.stream_answer(thread_id, "test question")]

    types = [type(e).__name__ for e in events]
    assert types == ["TokenEvent"] * (len(types) - 2) + ["CitationEvent", "DoneEvent"]
    token_content = "".join(e.content for e in events if isinstance(e, TokenEvent))
    assert token_content == "Đây là câu trả lời test (list-shaped)."
    assert all(isinstance(e.content, str) for e in events if isinstance(e, TokenEvent))

    history = await service.get_history(thread_id)
    assert [m.role for m in history] == ["human", "ai"]
    assert history[1].content == "Đây là câu trả lời test (list-shaped)."
    assert isinstance(history[1].content, str)

    await read_only_service.close()
