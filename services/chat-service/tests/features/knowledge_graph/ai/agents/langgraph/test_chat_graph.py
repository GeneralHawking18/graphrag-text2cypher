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
