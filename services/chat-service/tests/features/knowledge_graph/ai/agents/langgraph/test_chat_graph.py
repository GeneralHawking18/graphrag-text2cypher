from langchain_core.messages import HumanMessage, AIMessageChunk
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from src.features.knowledge_graph.ai.agents.langgraph.chat_graph import create_chat_graph_agent


class FakeReadOnlyService:
    def __init__(self, rows):
        self.rows = rows
        self.received_queries = []

    async def run_read_query(self, query, parameters=None):
        self.received_queries.append(query)
        return self.rows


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
