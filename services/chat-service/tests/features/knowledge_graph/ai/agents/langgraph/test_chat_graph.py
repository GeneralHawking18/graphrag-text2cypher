import pytest
from langchain_core.messages import AIMessage, HumanMessage, AIMessageChunk
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from src.features.knowledge_graph.ai.agents.langgraph.chat_graph import create_chat_graph_agent
from src.features.knowledge_graph.ai.agents.langgraph.retry_policy import (
    MAX_CYPHER_ATTEMPTS,
)
from src.features.knowledge_graph.domain.exceptions import GraphQueryError


class FakeReadOnlyService:
    def __init__(self, rows):
        self.rows = rows
        self.received_queries = []

    async def run_read_query(self, query, parameters=None):
        self.received_queries.append(query)
        return self.rows


class RejectingThenWorkingService:
    """Neo4j từ chối lần gọi đầu, rồi trả về dòng ở các lần sau.

    Bắt chước đúng ca thật đã đo được: LLM sinh một câu không chạy được (thiếu ngoặc quanh
    node đích), Neo4j từ chối, lần sinh thứ hai ra câu đúng cú pháp và có dữ liệu.
    """

    def __init__(self, rows):
        self.rows = rows
        self.received_queries = []

    async def run_read_query(self, query, parameters=None):
        self.received_queries.append(query)
        if len(self.received_queries) == 1:
            raise GraphQueryError(
                "Invalid input 'china' {neo4j_code: Neo.ClientError.Statement.SyntaxError}"
            )
        return self.rows


class AlwaysRejectingService:
    """Neo4j từ chối MỌI lần gọi — ca thật sự hỏng, không phải ca hồi phục được."""

    def __init__(self):
        self.received_queries = []

    async def run_read_query(self, query, parameters=None):
        self.received_queries.append(query)
        raise GraphQueryError(
            "Type mismatch: expected Relationship but was List<Relationship>"
        )


class EmptyThenRejectingService:
    """Lần 1 CHẠY ĐƯỢC mà trả 0 dòng, lần 2 bị Neo4j TỪ CHỐI.

    Chuỗi thất bại HỖN HỢP — hai loại thất bại khác nhau trong cùng một lượt hỏi. Không có
    fake nào trước đây trộn chúng, và đúng lỗ đó để lọt đường "0 dòng rồi bị từ chối".
    """

    def __init__(self):
        self.received_queries = []

    async def run_read_query(self, query, parameters=None):
        self.received_queries.append(query)
        if len(self.received_queries) == 1:
            return []
        raise GraphQueryError(
            "Invalid input 'china' {neo4j_code: Neo.ClientError.Statement.SyntaxError}"
        )


class RejectingThenEmptyService:
    """Lần 1 bị Neo4j TỪ CHỐI, lần 2 chạy được nhưng trả 0 dòng.

    Chuỗi hỗn hợp theo chiều ngược lại `EmptyThenRejectingService`.
    """

    def __init__(self):
        self.received_queries = []

    async def run_read_query(self, query, parameters=None):
        self.received_queries.append(query)
        if len(self.received_queries) == 1:
            raise GraphQueryError(
                "Invalid input 'o' {neo4j_code: Neo.ClientError.Statement.SyntaxError}"
            )
        return []


class FakeSchemaProvider:
    """Thay `Neo4jGraph` — graph builder chỉ được biết interface."""

    async def get_schema(self):
        return "(:Technology)-[:BUILT_ON]->(:Technology)"


async def test_chat_graph_streams_only_synthesize_answer_tokens():
    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content="MATCH (n) RETURN n"),          # generate_cypher
        AIMessageChunk(content="Kubeflow chạy trên Kubernetes."),  # synthesize_answer
    ]))
    read_only_service = FakeReadOnlyService(rows=[{"n": "Kubeflow"}])
    agent = create_chat_graph_agent(llm=llm, schema_provider=FakeSchemaProvider(), read_only_service=read_only_service)

    node_tokens = {}
    async for chunk, meta in agent.astream(
        {"messages": [HumanMessage(content="Kubeflow chạy trên gì?")]},
        {"configurable": {"thread_id": "test-thread-1"}},
        stream_mode="messages",
    ):
        if chunk.content:
            node_tokens.setdefault(meta.get("langgraph_node"), []).append(chunk.content)

    assert set(node_tokens.keys()) == {"synthesize_answer"}
    assert "".join(node_tokens["synthesize_answer"]) == "Kubeflow chạy trên Kubernetes."
    assert read_only_service.received_queries == ["MATCH (n) RETURN n"]


async def test_chat_graph_does_not_retry_when_first_query_returns_rows():
    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content="MATCH (n) RETURN n"),
        AIMessageChunk(content="Kubeflow chạy trên Kubernetes."),
    ]))
    read_only_service = FakeReadOnlyService(rows=[{"n": "Kubeflow"}])
    agent = create_chat_graph_agent(
        llm=llm, schema_provider=FakeSchemaProvider(), read_only_service=read_only_service
    )

    await agent.ainvoke(
        {"messages": [HumanMessage(content="Kubeflow chạy trên gì?")]},
        {"configurable": {"thread_id": "no-retry"}},
    )

    assert len(read_only_service.received_queries) == 1


async def test_chat_graph_retries_exactly_once_when_query_returns_no_rows():
    """0 dòng phải được thử lại một lần, rồi dừng.

    Đây là hành vi thay thế cho luồng thẳng cũ: trước đây query rỗng đi thẳng sang
    `synthesize_answer`, nên một câu Cypher sai là mất luôn câu trả lời, không có cơ hội
    thứ hai.
    """
    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content="MATCH (t:Sai {id: 'Ray Serve'}) RETURN t"),
        AIMessageChunk(content="MATCH (t {id: 'Ray Serve'})-[r]-(b) RETURN type(r)"),
        AIMessageChunk(content="Không tìm thấy thông tin."),
    ]))
    read_only_service = FakeReadOnlyService(rows=[])
    agent = create_chat_graph_agent(
        llm=llm, schema_provider=FakeSchemaProvider(), read_only_service=read_only_service
    )

    await agent.ainvoke(
        {"messages": [HumanMessage(content="Ray Serve có hỗ trợ PyTorch không?")]},
        {"configurable": {"thread_id": "retry-once"}},
    )

    assert read_only_service.received_queries == [
        "MATCH (t:Sai {id: 'Ray Serve'}) RETURN t",
        "MATCH (t {id: 'Ray Serve'})-[r]-(b) RETURN type(r)",
    ]


async def test_chat_graph_recovers_from_a_cypher_neo4j_refuses_to_run():
    """Cypher không chạy được phải được cứu bởi vòng thử lại, trên graph THẬT đã compile.

    Đây là bằng chứng duy nhất cho toàn bộ bản sửa này, và nó phải chạy qua graph thật vì
    lỗi cần sửa nằm ở CHỖ NỐI, không nằm trong một node: `execute_cypher_node` để
    `GraphQueryError` bay lên, nên `add_conditional_edges` của `execute_cypher` không bao
    giờ chạy và `decide_after_execute` không bao giờ được gọi. Test ở mức node không thấy
    được điều đó — chỉ graph đã compile mới thấy.

    Trước bản sửa: `ainvoke` ném `GraphQueryError`, `LangGraphChatService` bắt và phát
    `ErrorEvent`, người dùng nhận chuỗi lỗi Neo4j thô, KHÔNG có lần thử thứ hai. Sau bản
    sửa: lượt hỏi kết thúc bằng một `AIMessage` thật, và service được gọi đúng hai lần.
    """
    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content='MATCH (n {id: "Ray Tune"})-[r]-china RETURN n'),  # bị từ chối
        AIMessageChunk(content='MATCH (n {id: "Ray Tune"})-[r]-(m) RETURN n, type(r), m'),
        AIMessageChunk(content="Ray Tune dùng để tinh chỉnh siêu tham số."),
    ]))
    read_only_service = RejectingThenWorkingService(rows=[{"m": "Hyperparameter Tuning"}])
    agent = create_chat_graph_agent(
        llm=llm, schema_provider=FakeSchemaProvider(), read_only_service=read_only_service
    )

    final_state = await agent.ainvoke(
        {"messages": [HumanMessage(content="Ray Tune dùng để làm gì?")]},
        {"configurable": {"thread_id": "recover-from-rejection"}},
    )

    assert len(read_only_service.received_queries) == 2
    last_message = final_state["messages"][-1]
    assert isinstance(last_message, AIMessage)
    assert last_message.text == "Ray Tune dùng để tinh chỉnh siêu tham số."


async def test_chat_graph_raises_when_every_attempt_is_refused_by_neo4j():
    """Hỏng ở MỌI lần thử thì phải ném ra ngoài, không được im lặng trả lời "không tìm thấy".

    Nuốt lỗi ở lần cuối sẽ khiến `synthesize_answer` nói "không tìm thấy thông tin phù hợp"
    cho một câu truy vấn HỎNG — nói dối về nguyên nhân, và che mất lỗi thật khỏi người vận
    hành. Ném ra ngoài để `LangGraphChatService` phát `ErrorEvent` trung thực.

    Số lần gọi phải đúng `MAX_CYPHER_ATTEMPTS`: đây là thứ chứng minh hai phép kiểm ngân
    sách (`has_retry_budget` trong node và trong `decide_after_execute`) đọc cùng một
    ngưỡng. Lệch nhau thì con số này lệch theo.
    """
    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content='MATCH (n {id: "Ray Tune"})-[r]-+(m) RETURN type(r)'),
        AIMessageChunk(content='MATCH (n {id: "Ray Tune"})-[r]-+(m) RETURN type(r)'),
    ]))
    read_only_service = AlwaysRejectingService()
    agent = create_chat_graph_agent(
        llm=llm, schema_provider=FakeSchemaProvider(), read_only_service=read_only_service
    )

    with pytest.raises(GraphQueryError):
        await agent.ainvoke(
            {"messages": [HumanMessage(content="Ray Tune dùng để làm gì?")]},
            {"configurable": {"thread_id": "rejected-every-time"}},
        )

    assert len(read_only_service.received_queries) == MAX_CYPHER_ATTEMPTS


async def test_chat_graph_answers_honestly_when_no_rows_then_rejection():
    """0 dòng RỒI bị từ chối: trả lời "không tìm thấy", KHÔNG ném lỗi thô ra ngoài.

    Đây là ca hỗn hợp mà cả ba test thất bại phía trên đều bỏ sót (chúng chỉ trộn một loại
    thất bại với thành công, hoặc lặp lại đúng một loại). Diễn biến: lần 1 CHẠY ĐƯỢC và trả
    0 dòng — tức đồ thị đã được hỏi thật và trả lời rằng nó không có dữ liệu; vòng thử lại
    sinh ra một câu Cypher bị Neo4j TỪ CHỐI; ngân sách hết ngay sau đó.

    Ném lại ở đây là sai về NỘI DUNG, không chỉ sai về hình thức: người dùng nhận
    `Lỗi truy vấn đồ thị: Invalid input 'china' ...` cho một câu hỏi mà sự thật đã được đo
    ở lần 1 là đồ thị KHÔNG CÓ DỮ LIỆU. Câu Cypher thứ hai hỏng chỉ nói rằng lần cứu thứ
    hai thất bại, nó không xoá được sự thật lần 1 đã cho biết.

    Vì vậy điều kiện ném lại là "KHÔNG lần thử nào trong lượt này từng chạy được", không
    phải "lần cuối bị từ chối" — xem `retry_policy.should_report_rejection`. Ở đây đã có
    một lần chạy được, nên node trả 0 dòng và `synthesize_answer` nói "không tìm thấy" một
    cách trung thực.

    Test phải chạy qua graph THẬT đã compile: phép phân biệt chỉ có ý nghĩa khi
    `attempt_count`/`failure_reason` được LangGraph merge qua từng node đúng như lúc chạy
    thật. Một state dựng tay ở mức node không chứng minh được chuỗi đó.
    """
    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content="MATCH (t:Sai {id: 'Ray Tune'}) RETURN t"),  # chạy được, 0 dòng
        AIMessageChunk(content='MATCH (n {id: "Ray Tune"})-[r]-china RETURN n'),  # bị từ chối
        AIMessageChunk(content="Không tìm thấy thông tin phù hợp trong Knowledge Graph."),
    ]))
    read_only_service = EmptyThenRejectingService()
    agent = create_chat_graph_agent(
        llm=llm, schema_provider=FakeSchemaProvider(), read_only_service=read_only_service
    )

    final_state = await agent.ainvoke(
        {"messages": [HumanMessage(content="Ray Tune dùng để làm gì?")]},
        {"configurable": {"thread_id": "empty-then-rejected"}},
    )

    assert len(read_only_service.received_queries) == 2
    last_message = final_state["messages"][-1]
    assert isinstance(last_message, AIMessage)
    assert last_message.text == "Không tìm thấy thông tin phù hợp trong Knowledge Graph."


async def test_chat_graph_answers_honestly_when_rejection_then_no_rows():
    """Bị từ chối RỒI 0 dòng: cũng trả lời "không tìm thấy", cũng không ném.

    Chiều ngược lại của test phía trên, và là ca hỗn hợp thứ hai. Diễn biến: lần 1 bị Neo4j
    TỪ CHỐI nên đi vào vòng thử lại; lần 2 chạy được và trả 0 dòng, tức lần này đồ thị đã
    thật sự được hỏi và không có dữ liệu.

    Hành vi này đã đúng từ trước bản sửa ca hỗn hợp thứ nhất: `record_outcome` xoá
    `failure_reason` ở CẢ HAI nhánh, nên trạng thái "bị từ chối" của lần 1 không sống sót,
    và `decide_after_execute` thấy 0 dòng với ngân sách đã cạn nên cho `GIVE_UP`. Test này
    tồn tại để CHỐT điều đó: phép phân biệt mới trong `should_report_rejection` đọc
    `failure_reason`, nên một bản sửa cẩu thả (ví dụ ghi lý do từ chối vào state ở nhánh
    không ném, hoặc bỏ việc xoá lý do khi câu lệnh chạy được) sẽ biến lượt này thành ném
    lỗi thô — chính là hồi quy mà không có test nào khác bắt được.
    """
    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content='MATCH (n {id: "Ray Tune"})-[r]-o RETURN n'),  # bị từ chối
        AIMessageChunk(content="MATCH (t:Sai {id: 'Ray Tune'}) RETURN t"),  # chạy được, 0 dòng
        AIMessageChunk(content="Không tìm thấy thông tin phù hợp trong Knowledge Graph."),
    ]))
    read_only_service = RejectingThenEmptyService()
    agent = create_chat_graph_agent(
        llm=llm, schema_provider=FakeSchemaProvider(), read_only_service=read_only_service
    )

    final_state = await agent.ainvoke(
        {"messages": [HumanMessage(content="Ray Tune dùng để làm gì?")]},
        {"configurable": {"thread_id": "rejected-then-empty"}},
    )

    assert len(read_only_service.received_queries) == 2
    last_message = final_state["messages"][-1]
    assert isinstance(last_message, AIMessage)
    assert last_message.text == "Không tìm thấy thông tin phù hợp trong Knowledge Graph."


async def test_chat_graph_retry_budget_resets_each_turn():
    """Lượt 2 phải có lại đủ ngân sách thử lại như lượt 1.

    `attempt_count` sống trong state, và checkpointer lưu state xuyên lượt. Thiếu bước
    reset ở `condense_question` thì lượt 2 vào với ngân sách đã cạn: tổng số query là 3
    thay vì 4, và mọi lượt từ thứ hai trở đi mất khả năng thử lại.
    """
    from langgraph.checkpoint.memory import MemorySaver

    llm = GenericFakeChatModel(messages=iter([
        # lượt 1: không có lịch sử nên condense bị bỏ qua
        AIMessageChunk(content="MATCH (a) RETURN a"),
        AIMessageChunk(content="MATCH (b) RETURN b"),
        AIMessageChunk(content="Không tìm thấy thông tin."),
        # lượt 2: có lịch sử nên condense chạy
        AIMessageChunk(content="Ray Serve có hỗ trợ PyTorch không?"),
        AIMessageChunk(content="MATCH (c) RETURN c"),
        AIMessageChunk(content="MATCH (d) RETURN d"),
        AIMessageChunk(content="Vẫn không tìm thấy."),
    ]))
    read_only_service = FakeReadOnlyService(rows=[])
    agent = create_chat_graph_agent(
        llm=llm,
        schema_provider=FakeSchemaProvider(),
        read_only_service=read_only_service,
        checkpointer=MemorySaver(),
    )
    config = {"configurable": {"thread_id": "retry-reset"}}

    await agent.ainvoke({"messages": [HumanMessage(content="câu hỏi 1")]}, config)
    await agent.ainvoke({"messages": [HumanMessage(content="còn cái đó thì sao?")]}, config)

    assert read_only_service.received_queries == [
        "MATCH (a) RETURN a",
        "MATCH (b) RETURN b",
        "MATCH (c) RETURN c",
        "MATCH (d) RETURN d",
    ]


async def test_chat_graph_persists_memory_across_turns_with_checkpointer():
    from langgraph.checkpoint.memory import MemorySaver

    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content="MATCH (n) RETURN n"),
        AIMessageChunk(content="Kubeflow chạy trên Kubernetes."),
        AIMessageChunk(content="Kubeflow chạy trên nền tảng nào?"),  # condense_question ở lượt 2
        AIMessageChunk(content="MATCH (n) RETURN n"),
        AIMessageChunk(content="Đã trả lời ở trên rồi: Kubernetes."),
    ]))
    read_only_service = FakeReadOnlyService(rows=[{"n": "Kubeflow"}])
    checkpointer = MemorySaver()
    agent = create_chat_graph_agent(
        llm=llm, schema_provider=FakeSchemaProvider(), read_only_service=read_only_service, checkpointer=checkpointer
    )
    config = {"configurable": {"thread_id": "test-thread-2"}}

    await agent.ainvoke({"messages": [HumanMessage(content="Kubeflow chạy trên gì?")]}, config)
    await agent.ainvoke({"messages": [HumanMessage(content="còn cái đó thì sao?")]}, config)

    state = await agent.aget_state(config)
    assert len(state.values["messages"]) == 4  # 2 human + 2 ai
