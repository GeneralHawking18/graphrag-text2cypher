import json
from fastapi.testclient import TestClient
from dependency_injector import providers
from src.main import app, container


class FakeChatGraphService:
    async def stream_answer(self, thread_id, question):
        yield {"type": "token", "content": "Xin "}
        yield {"type": "token", "content": "chào."}
        yield {"type": "citation", "cypher_query": "MATCH (n) RETURN n", "query_result": [{"n": 1}]}
        yield {"type": "done"}

    async def get_history(self, thread_id):
        return [{"role": "human", "content": "hi"}, {"role": "ai", "content": "Xin chào."}]


def test_chat_endpoint_streams_sse_events():
    container.graph_qa_service.override(providers.Object(FakeChatGraphService()))
    client = TestClient(app)
    with client.stream("POST", "/api/kg/chat", json={"thread_id": "t1", "question": "hi"}) as response:
        body = "".join(response.iter_text())
    container.graph_qa_service.reset_override()

    events = [json.loads(line[len("data: "):]) for line in body.strip().split("\n\n")]
    assert events[0] == {"type": "token", "content": "Xin "}
    assert events[-1] == {"type": "done"}


def test_history_endpoint_returns_persisted_messages():
    container.graph_qa_service.override(providers.Object(FakeChatGraphService()))
    client = TestClient(app)
    response = client.get("/api/kg/history/t1")
    container.graph_qa_service.reset_override()

    assert response.status_code == 200
    assert response.json() == {
        "thread_id": "t1",
        "messages": [{"role": "human", "content": "hi"}, {"role": "ai", "content": "Xin chào."}],
    }
