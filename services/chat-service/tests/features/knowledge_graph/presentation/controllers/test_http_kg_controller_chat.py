import json

from dependency_injector import providers
from fastapi.testclient import TestClient

from src.features.knowledge_graph.domain.entities.chat_event import (
    CitationEvent,
    DoneEvent,
    ErrorEvent,
    TokenEvent,
)
from src.features.knowledge_graph.domain.entities.chat_message import ChatMessage
from src.features.knowledge_graph.presentation.presenters.http_kg_presenter import (
    chat_event_to_wire,
)
from src.main import app, container


class FakeQuestionAnswerer:
    """Fake cho IGraphQuestionAnswerer — phát typed domain event."""

    async def stream_answer(self, thread_id, question):
        yield TokenEvent(content="Xin ")
        yield TokenEvent(content="chào.")
        yield CitationEvent(query="MATCH (n) RETURN n", rows=[{"n": 1}])
        yield DoneEvent()

    async def get_history(self, thread_id):
        return [
            ChatMessage(role="human", content="hi"),
            ChatMessage(role="ai", content="Xin chào."),
        ]


def test_chat_endpoint_streams_sse_events():
    container.question_answerer.override(providers.Object(FakeQuestionAnswerer()))
    client = TestClient(app)
    with client.stream(
        "POST", "/api/kg/chat", json={"thread_id": "t1", "question": "hi"}
    ) as response:
        body = "".join(response.iter_text())
    container.question_answerer.reset_override()

    events = [json.loads(line[len("data: "):]) for line in body.strip().split("\n\n")]
    assert events[0] == {"type": "token", "content": "Xin "}
    assert events[2] == {
        "type": "citation",
        "cypher_query": "MATCH (n) RETURN n",
        "query_result": [{"n": 1}],
    }
    assert events[-1] == {"type": "done"}


def test_history_endpoint_returns_persisted_messages():
    container.question_answerer.override(providers.Object(FakeQuestionAnswerer()))
    client = TestClient(app)
    response = client.get("/api/kg/history/t1")
    container.question_answerer.reset_override()

    assert response.status_code == 200
    assert response.json() == {
        "thread_id": "t1",
        "messages": [
            {"role": "human", "content": "hi"},
            {"role": "ai", "content": "Xin chào."},
        ],
    }


def test_sse_wire_shape_is_unchanged_so_chat_ui_needs_no_edit():
    """`chat-ui/app.py` đọc `event["type"]`, `["content"]`, `["cypher_query"]`,
    `["query_result"]`, `["message"]`. Hình dạng đó phải giữ nguyên sau refactor,
    nếu không UI vỡ mà test service vẫn xanh."""
    assert chat_event_to_wire(TokenEvent(content="x")) == {"type": "token", "content": "x"}
    assert chat_event_to_wire(CitationEvent(query="MATCH (n) RETURN n", rows=[{"a": 1}])) == {
        "type": "citation",
        "cypher_query": "MATCH (n) RETURN n",
        "query_result": [{"a": 1}],
    }
    assert chat_event_to_wire(DoneEvent()) == {"type": "done"}
    assert chat_event_to_wire(ErrorEvent(message="lỗi")) == {"type": "error", "message": "lỗi"}
