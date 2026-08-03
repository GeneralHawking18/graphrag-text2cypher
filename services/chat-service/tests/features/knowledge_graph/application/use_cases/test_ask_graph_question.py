import pytest

from src.features.knowledge_graph.application.use_cases.ask_graph_question import (
    AskGraphQuestionCommand,
    AskGraphQuestionUseCase,
)
from src.features.knowledge_graph.domain.entities.chat_event import (
    CitationEvent,
    DoneEvent,
    ErrorEvent,
    TokenEvent,
)


class MockQuestionAnswerer:
    """Mock cho IGraphQuestionAnswerer — UseCase test không chạm LLM hay DB."""

    def __init__(self, events):
        self.events = events
        self.received_calls = []

    async def stream_answer(self, thread_id, question):
        self.received_calls.append((thread_id, question))
        for event in self.events:
            yield event

    async def get_history(self, thread_id):
        raise AssertionError("get_history không thuộc UseCase này")


@pytest.fixture
def valid_command() -> AskGraphQuestionCommand:
    return AskGraphQuestionCommand(thread_id="t-1", question="Kubeflow là gì?")


async def test_execute_forwards_every_event_in_order(valid_command):
    answerer = MockQuestionAnswerer(events=[
        TokenEvent(content="Kubeflow "),
        TokenEvent(content="là MLOps."),
        CitationEvent(query="MATCH (n) RETURN n", rows=[{"n": "Kubeflow"}]),
        DoneEvent(),
    ])
    use_case = AskGraphQuestionUseCase(question_answerer=answerer)

    events = [event async for event in use_case.execute(valid_command)]

    assert events == answerer.events


async def test_execute_passes_thread_id_and_question_from_command(valid_command):
    answerer = MockQuestionAnswerer(events=[DoneEvent()])
    use_case = AskGraphQuestionUseCase(question_answerer=answerer)

    [event async for event in use_case.execute(valid_command)]

    assert answerer.received_calls == [("t-1", "Kubeflow là gì?")]


async def test_execute_forwards_error_event_without_swallowing_it(valid_command):
    """UseCase không được nuốt ErrorEvent — client cần biết lượt trả lời đã thất bại."""
    answerer = MockQuestionAnswerer(events=[ErrorEvent(message="Neo4j từ chối")])
    use_case = AskGraphQuestionUseCase(question_answerer=answerer)

    events = [event async for event in use_case.execute(valid_command)]

    assert events == [ErrorEvent(message="Neo4j từ chối")]


async def test_execute_streams_lazily_rather_than_buffering(valid_command):
    """Phải yield từng event ngay khi có, không gom hết rồi mới trả — nếu buffer thì
    người dùng ngồi chờ toàn bộ câu trả lời thay vì thấy chữ hiện dần."""
    answerer = MockQuestionAnswerer(events=[TokenEvent(content=str(i)) for i in range(3)])
    use_case = AskGraphQuestionUseCase(question_answerer=answerer)

    seen = []
    async for event in use_case.execute(valid_command):
        seen.append(event.content)
        if len(seen) == 2:
            break

    assert seen == ["0", "1"]
