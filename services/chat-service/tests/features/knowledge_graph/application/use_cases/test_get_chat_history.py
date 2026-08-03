from src.features.knowledge_graph.application.use_cases.get_chat_history import (
    GetChatHistoryCommand,
    GetChatHistoryUseCase,
)
from src.features.knowledge_graph.domain.entities.chat_message import ChatMessage


class MockQuestionAnswerer:
    def __init__(self, messages):
        self.messages = messages
        self.received_thread_ids = []

    def stream_answer(self, thread_id, question):
        raise AssertionError("stream_answer không thuộc UseCase này")

    async def get_history(self, thread_id):
        self.received_thread_ids.append(thread_id)
        return self.messages


async def test_execute_returns_typed_chat_messages():
    answerer = MockQuestionAnswerer(messages=[
        ChatMessage(role="human", content="Kubeflow là gì?"),
        ChatMessage(role="ai", content="Là nền tảng MLOps."),
    ])
    use_case = GetChatHistoryUseCase(question_answerer=answerer)

    messages = await use_case.execute(GetChatHistoryCommand(thread_id="t-1"))

    assert all(isinstance(m, ChatMessage) for m in messages)
    assert [m.role for m in messages] == ["human", "ai"]
    assert answerer.received_thread_ids == ["t-1"]


async def test_execute_returns_empty_list_for_fresh_thread():
    """Thread mới chưa có lịch sử là trường hợp bình thường, không phải lỗi —
    `chat-ui` gọi endpoint này mỗi lần mở phiên."""
    answerer = MockQuestionAnswerer(messages=[])
    use_case = GetChatHistoryUseCase(question_answerer=answerer)

    messages = await use_case.execute(GetChatHistoryCommand(thread_id="brand-new"))

    assert messages == []
