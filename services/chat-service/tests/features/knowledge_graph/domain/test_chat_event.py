from src.features.knowledge_graph.domain.entities.chat_event import (
    CitationEvent,
    DoneEvent,
    ErrorEvent,
    TokenEvent,
)
from src.features.knowledge_graph.domain.entities.chat_message import ChatMessage


def test_token_event_carries_a_plain_string_chunk():
    event = TokenEvent(content="Kubeflow")

    assert event.content == "Kubeflow"


def test_citation_event_carries_query_as_plain_string_not_a_vendor_type():
    """Domain event không mang type `CypherQuery`. Nếu đổi hạ tầng lưu trữ thì khái
    niệm "nguồn trích dẫn" vẫn còn nghĩa, chỉ nội dung `query` thay đổi."""
    event = CitationEvent(query="MATCH (n) RETURN n", rows=[{"n": "Kubeflow"}])

    assert isinstance(event.query, str)
    assert event.rows == [{"n": "Kubeflow"}]


def test_citation_event_defaults_to_empty_result_set():
    """Kết quả rỗng là hợp lệ — câu hỏi không tìm thấy gì khác với câu hỏi lỗi."""
    event = CitationEvent(query="MATCH (n) RETURN n")

    assert event.rows == []


def test_citation_events_do_not_share_their_default_rows_list():
    """`default_factory=list` chứ không phải `= []`: nếu dùng mutable default thì mọi
    instance chia sẻ CÙNG một list và append vào một cái sẽ làm bẩn cái khác."""
    first = CitationEvent(query="A")
    second = CitationEvent(query="B")

    first.rows.append({"x": 1})

    assert second.rows == []


def test_done_event_needs_no_payload():
    assert DoneEvent() == DoneEvent()


def test_error_event_carries_a_message():
    event = ErrorEvent(message="Neo4j từ chối câu lệnh")

    assert event.message == "Neo4j từ chối câu lệnh"


def test_events_of_different_types_are_never_equal():
    """Controller phân nhánh theo loại event, nên hai loại khác nhau không được bằng
    nhau dù cùng rỗng."""
    assert DoneEvent() != ErrorEvent(message="")


def test_chat_message_holds_role_and_flat_string_content():
    message = ChatMessage(role="human", content="Kubeflow là gì?")

    assert message.role == "human"
    assert message.content == "Kubeflow là gì?"
