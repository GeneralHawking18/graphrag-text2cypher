import pytest
from langchain_core.messages import HumanMessage, AIMessage, AIMessageChunk
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from src.features.knowledge_graph.ai.agents.langgraph.chat_nodes import (
    CYPHER_RETRY_HUMAN_PROMPT,
    CYPHER_SYSTEM_PROMPT,
    MAX_CYPHER_ATTEMPTS,
    condense_question_node, generate_cypher_node, _extract_cypher, execute_cypher_node,
    route_after_execute, synthesize_answer_node,
)
from src.features.knowledge_graph.domain.entities.cypher_query import CypherQuery
from src.features.knowledge_graph.domain.exceptions import GraphQueryError


async def test_condense_question_skips_llm_when_no_history():
    state = {"messages": [HumanMessage(content="Kubeflow là gì?")]}
    result = await condense_question_node(state, llm=None)
    assert result["standalone_question"] == "Kubeflow là gì?"


# --- Ngân sách thử lại phải được reset mỗi lượt hỏi.
# `attempt_count` và `failed_cypher` nằm trong state, và state được checkpointer lưu
# XUYÊN LƯỢT. Không reset thì lượt 2 khởi động với `attempt_count` đã bằng
# MAX_CYPHER_ATTEMPTS từ lượt 1, nên vòng thử lại chết im lặng kể từ lượt thứ hai —
# đúng loại bug mà test một lượt không bao giờ phát hiện được.


async def test_condense_question_resets_retry_budget_when_no_history():
    state = {"messages": [HumanMessage(content="Kubeflow là gì?")]}
    result = await condense_question_node(state, llm=None)
    assert result["attempt_count"] == 0
    assert result["failed_cypher"] == ""


async def test_condense_question_resets_retry_budget_on_followup_turn():
    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content="Kubeflow chạy trên nền tảng nào?"),
    ]))
    state = {
        "messages": [
            HumanMessage(content="Kubeflow là gì?"),
            AIMessage(content="Kubeflow là 1 nền tảng MLOps trên Kubernetes."),
            HumanMessage(content="còn cái đó thì sao?"),
        ],
        "attempt_count": MAX_CYPHER_ATTEMPTS,
        "failed_cypher": "MATCH (n:Sai {id: 'X'}) RETURN n",
    }
    result = await condense_question_node(state, llm=llm)
    assert result["attempt_count"] == 0
    assert result["failed_cypher"] == ""


async def test_condense_question_rewrites_followup_with_history():
    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content="Kubeflow chạy trên nền tảng nào?"),
    ]))
    state = {
        "messages": [
            HumanMessage(content="Kubeflow là gì?"),
            AIMessage(content="Kubeflow là 1 nền tảng MLOps trên Kubernetes."),
            HumanMessage(content="còn cái đó thì sao?"),
        ]
    }
    result = await condense_question_node(state, llm=llm)
    assert result["standalone_question"] == "Kubeflow chạy trên nền tảng nào?"


def test_extract_cypher_strips_markdown_fence():
    raw = "```cypher\nMATCH (n) RETURN n\n```"
    assert _extract_cypher(raw) == "MATCH (n) RETURN n"


def test_extract_cypher_passthrough_when_no_fence():
    assert _extract_cypher("MATCH (n) RETURN n") == "MATCH (n) RETURN n"


class FakeSchemaProvider:
    """Thay `Neo4jGraph` — node chỉ được biết interface `IGraphSchemaProvider`."""

    def __init__(self):
        self.schema_calls = 0

    async def get_schema(self):
        self.schema_calls += 1
        return "(:Technology)-[:BUILT_ON]->(:Technology)"


async def test_generate_cypher_node_uses_schema_and_standalone_question():
    llm = GenericFakeChatModel(messages=iter([AIMessageChunk(content="```cypher\nMATCH (n) RETURN n\n```")]))
    schema_provider = FakeSchemaProvider()
    state = {"standalone_question": "Kubeflow chạy trên nền tảng nào?"}

    result = await generate_cypher_node(state, llm=llm, schema_provider=schema_provider)

    assert result["cypher_query"] == CypherQuery(text="MATCH (n) RETURN n")
    assert result["attempt_count"] == 1
    assert schema_provider.schema_calls == 1


def test_cypher_system_prompt_forbids_the_two_failure_modes_seen_in_production():
    """Prompt phải nói thẳng hai điều LLM đã làm sai trên Neo4j thật.

    Đây không phải test "prompt chứa từ khoá cho vui": cả hai luật này được thêm sau khi
    quan sát LLM sinh `(t:Technology {id:'Ray Serve'})` (sai label, đúng phải là Library)
    và `RETURN count(f) > 0` (biến 0 dòng thành một dòng `false`). Xoá luật khỏi prompt
    thì test đỏ, nên không ai xoá được mà không thấy.
    """
    assert "count(...) > 0" in CYPHER_SYSTEM_PROMPT
    assert "KHÔNG KÈM LABEL" in CYPHER_SYSTEM_PROMPT
    # Ngoặc nhọn trong prompt phải được escape thành `{{ }}`, vì ChatPromptTemplate coi
    # `{...}` là biến. Thiếu escape thì `{id: "X"}` gây KeyError lúc render.
    assert '{{id: "X"}}' in CYPHER_SYSTEM_PROMPT


def test_retry_prompt_offers_a_second_lever_when_pattern_is_already_relaxed():
    """Prompt thử lại phải có đường đi khi pattern đã nới hết mức.

    Quan sát thật: câu hỏi "Ray có liên quan gì tới Anyscale?" sinh ra một câu vốn đã bỏ
    label và đã dùng `-[r]-`, nên lời khuyên "hãy nới lỏng pattern" không còn nghĩa gì —
    LLM sinh lại y nguyên câu cũ và lượt thử lại thành vô ích. Lỗi thật nằm ở TÊN: đồ thị
    có "Ray Serve" và "Ray Ecosystem", không có node nào tên đúng "Ray". Khớp gần đúng
    bằng CONTAINS tìm ra đáp án (`Ray Ecosystem -DEVELOPED_BY-> Anyscale`).
    """
    assert "CONTAINS" in CYPHER_RETRY_HUMAN_PROMPT
    assert "{failed_cypher}" in CYPHER_RETRY_HUMAN_PROMPT


async def test_generate_cypher_node_feeds_failed_query_back_on_retry():
    """Lượt thử lại phải cho LLM biết câu nào vừa trả rỗng.

    Không có thông tin này thì LLM sinh lại đúng câu sai cũ — quan sát thật: chạy 3 lần
    độc lập, cả 3 lần đều ra cùng một pattern sai. Thử lại mà không kèm phản hồi thì chỉ
    tốn thêm một lượt gọi LLM.
    """
    captured = {}
    failed = "MATCH (t:Technology {id: 'Ray Serve'}) RETURN count(t) > 0"

    class RecordingLLM(GenericFakeChatModel):
        async def ainvoke(self, input, config=None, **kwargs):
            # Đọc nội dung message thật, KHÔNG dùng `str(input)`: repr escape dấu nháy
            # thành `\'` nên phép so chuỗi trượt dù prompt hoàn toàn đúng.
            captured["contents"] = [m.content for m in input.to_messages()]
            return await super().ainvoke(input, config, **kwargs)

    llm = RecordingLLM(messages=iter([AIMessageChunk(content="MATCH (n) RETURN n")]))
    state = {
        "standalone_question": "Ray Serve có hỗ trợ PyTorch không?",
        "attempt_count": 1,
        "failed_cypher": failed,
    }

    result = await generate_cypher_node(state, llm=llm, schema_provider=FakeSchemaProvider())

    human_content = captured["contents"][-1]
    assert failed in human_content
    assert "Ray Serve có hỗ trợ PyTorch không?" in human_content
    assert result["attempt_count"] == 2


async def test_generate_cypher_node_omits_retry_instructions_on_first_attempt():
    """Lượt đầu không được nhận lời khuyên chữa lỗi — chưa có lỗi nào để chữa."""
    captured = {}

    class RecordingLLM(GenericFakeChatModel):
        async def ainvoke(self, input, config=None, **kwargs):
            captured["contents"] = [m.content for m in input.to_messages()]
            return await super().ainvoke(input, config, **kwargs)

    llm = RecordingLLM(messages=iter([AIMessageChunk(content="MATCH (n) RETURN n")]))
    state = {"standalone_question": "Kubeflow chạy trên nền tảng nào?"}

    await generate_cypher_node(state, llm=llm, schema_provider=FakeSchemaProvider())

    assert captured["contents"][-1] == "Kubeflow chạy trên nền tảng nào?"


class FakeReadOnlyService:
    def __init__(self, rows):
        self.rows = rows
        self.received_queries = []

    async def run_read_query(self, query, parameters=None):
        self.received_queries.append(query)
        return self.rows


async def test_execute_cypher_node_passes_through_read_query():
    service = FakeReadOnlyService(rows=[{"n": "Kubeflow"}])
    state = {"cypher_query": CypherQuery(text="MATCH (n) RETURN n")}
    result = await execute_cypher_node(state, read_only_service=service)
    assert result["query_result"] == [{"n": "Kubeflow"}]
    assert service.received_queries == ["MATCH (n) RETURN n"]


async def test_execute_cypher_node_does_not_mark_failure_when_rows_present():
    service = FakeReadOnlyService(rows=[{"n": "Kubeflow"}])
    state = {"cypher_query": CypherQuery(text="MATCH (n) RETURN n")}
    result = await execute_cypher_node(state, read_only_service=service)
    assert "failed_cypher" not in result


async def test_execute_cypher_node_records_failed_cypher_when_no_rows():
    service = FakeReadOnlyService(rows=[])
    state = {"cypher_query": CypherQuery(text="MATCH (n:Sai {id: 'X'}) RETURN n")}
    result = await execute_cypher_node(state, read_only_service=service)
    assert result["query_result"] == []
    assert result["failed_cypher"] == "MATCH (n:Sai {id: 'X'}) RETURN n"


# --- Nhánh rẽ sau khi chạy query.


def test_route_goes_to_synthesize_when_rows_present():
    state = {"query_result": [{"n": "Kubeflow"}], "attempt_count": 1}
    assert route_after_execute(state) == "synthesize_answer"


def test_route_retries_when_no_rows_and_budget_left():
    state = {"query_result": [], "attempt_count": 1}
    assert route_after_execute(state) == "generate_cypher"


def test_route_gives_up_when_attempts_exhausted():
    """Không có chặn này thì câu hỏi thật sự không có đáp án sẽ lặp vô hạn.

    Mỗi lần thử lại đều trả 0 dòng, nên điều kiện quay lại luôn đúng. LangGraph có
    `recursion_limit` mặc định 25 sẽ chặn, nhưng nó NÉM EXCEPTION — người dùng nhận lỗi
    500 thay vì câu "không tìm thấy", tệ hơn cả trước khi thêm vòng thử lại.
    """
    state = {"query_result": [], "attempt_count": MAX_CYPHER_ATTEMPTS}
    assert route_after_execute(state) == "synthesize_answer"


def test_route_gives_up_when_attempt_count_missing():
    """State thiếu `attempt_count` không được rơi vào vòng lặp."""
    assert route_after_execute({"query_result": [{"n": 1}]}) == "synthesize_answer"








async def test_synthesize_answer_node_returns_ai_message():
    llm = GenericFakeChatModel(messages=iter([AIMessageChunk(content="Kubeflow chạy trên Kubernetes.")]))
    state = {"standalone_question": "Kubeflow chạy trên gì?", "query_result": [{"platform": "Kubernetes"}]}
    result = await synthesize_answer_node(state, llm=llm)
    assert len(result["messages"]) == 1
    assert isinstance(result["messages"][0], AIMessage)
    assert result["messages"][0].content == "Kubeflow chạy trên Kubernetes."


# --- Regression: real Gemini responses (`google_genai:gemini-*`) come back with
# LIST-shaped `.content` (content blocks, e.g. `[{"type": "text", "text": "...", ...}]`),
# not a plain string. Every node must flatten via `.text`, not read `.content` directly,
# or it silently produces lists where strings are expected (broken regex matches, broken
# history text, list-typed payloads sent to clients). These tests use plain `AIMessage`s
# (not chunks) with list content, so they fail loudly if a node regresses to `.content`.


def _list_shaped(text: str) -> list:
    return [{"type": "text", "text": text, "extras": {}}]


async def test_condense_question_flattens_list_shaped_content():
    llm = GenericFakeChatModel(messages=iter([
        AIMessage(content=_list_shaped("Kubeflow chạy trên nền tảng nào?"), id="condense-1"),
    ]))
    state = {
        "messages": [
            HumanMessage(content="Kubeflow là gì?"),
            AIMessage(content="Kubeflow là 1 nền tảng MLOps trên Kubernetes."),
            HumanMessage(content="còn cái đó thì sao?"),
        ]
    }
    result = await condense_question_node(state, llm=llm)
    assert result["standalone_question"] == "Kubeflow chạy trên nền tảng nào?"
    assert isinstance(result["standalone_question"], str)


async def test_generate_cypher_node_extracts_cypher_from_list_shaped_content():
    llm = GenericFakeChatModel(messages=iter([
        AIMessage(content=_list_shaped("```cypher\nMATCH (n) RETURN n\n```"), id="cypher-1"),
    ]))
    state = {"standalone_question": "Kubeflow chạy trên nền tảng nào?"}

    result = await generate_cypher_node(state, llm=llm, schema_provider=FakeSchemaProvider())

    assert result["cypher_query"] == CypherQuery(text="MATCH (n) RETURN n")
    assert isinstance(result["cypher_query"].text, str)


async def test_synthesize_answer_node_flattens_list_shaped_content_to_plain_string():
    llm = GenericFakeChatModel(messages=iter([
        AIMessage(content=_list_shaped("Kubeflow chạy trên Kubernetes."), id="answer-1"),
    ]))
    state = {"standalone_question": "Kubeflow chạy trên gì?", "query_result": [{"platform": "Kubernetes"}]}
    result = await synthesize_answer_node(state, llm=llm)
    message = result["messages"][0]
    assert message.content == "Kubeflow chạy trên Kubernetes."
    assert isinstance(message.content, str)
    # `id` must survive verbatim — LangGraph's streaming dedupe is keyed on message.id;
    # losing it double-emits the whole answer to the client.
    assert message.id == "answer-1"
