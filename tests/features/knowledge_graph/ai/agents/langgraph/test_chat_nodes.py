import pytest
from langchain_core.messages import HumanMessage, AIMessage, AIMessageChunk
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from src.features.knowledge_graph.ai.agents.langgraph.chat_nodes import (
    condense_question_node, generate_cypher_node, _extract_cypher, execute_cypher_node, synthesize_answer_node,
)
from src.features.knowledge_graph.domain.exceptions import GraphQueryError


async def test_condense_question_skips_llm_when_no_history():
    state = {"messages": [HumanMessage(content="Kubeflow là gì?")]}
    result = await condense_question_node(state, llm=None)
    assert result == {"standalone_question": "Kubeflow là gì?"}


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
    assert result == {"standalone_question": "Kubeflow chạy trên nền tảng nào?"}


def test_extract_cypher_strips_markdown_fence():
    raw = "```cypher\nMATCH (n) RETURN n\n```"
    assert _extract_cypher(raw) == "MATCH (n) RETURN n"


def test_extract_cypher_passthrough_when_no_fence():
    assert _extract_cypher("MATCH (n) RETURN n") == "MATCH (n) RETURN n"


class FakeQaGraph:
    schema = "(:Technology)-[:BUILT_ON]->(:Technology)"
    refresh_called = False

    def refresh_schema(self):
        self.refresh_called = True


async def test_generate_cypher_node_uses_schema_and_standalone_question():
    llm = GenericFakeChatModel(messages=iter([AIMessageChunk(content="```cypher\nMATCH (n) RETURN n\n```")]))
    graph = FakeQaGraph()
    state = {"standalone_question": "Kubeflow chạy trên nền tảng nào?"}
    result = await generate_cypher_node(state, llm=llm, graph=graph)
    assert result == {"cypher_query": "MATCH (n) RETURN n"}
    assert graph.refresh_called is True


class FakeReadOnlyService:
    def __init__(self, rows):
        self.rows = rows
        self.received_queries = []

    async def run_read_query(self, query, parameters=None):
        self.received_queries.append(query)
        return self.rows


async def test_execute_cypher_node_passes_through_read_query():
    service = FakeReadOnlyService(rows=[{"n": "Kubeflow"}])
    state = {"cypher_query": "MATCH (n) RETURN n"}
    result = await execute_cypher_node(state, read_only_service=service)
    assert result == {"query_result": [{"n": "Kubeflow"}]}
    assert service.received_queries == ["MATCH (n) RETURN n"]


@pytest.mark.parametrize("keyword", ["CREATE", "MERGE", "DELETE", "SET", "REMOVE", "DROP"])
async def test_execute_cypher_node_blocks_write_keywords_before_calling_service(keyword):
    service = FakeReadOnlyService(rows=[])
    state = {"cypher_query": f"{keyword} (n:Test) RETURN n"}
    with pytest.raises(GraphQueryError):
        await execute_cypher_node(state, read_only_service=service)
    assert service.received_queries == []


async def test_synthesize_answer_node_returns_ai_message():
    llm = GenericFakeChatModel(messages=iter([AIMessageChunk(content="Kubeflow chạy trên Kubernetes.")]))
    state = {"standalone_question": "Kubeflow chạy trên gì?", "query_result": [{"platform": "Kubernetes"}]}
    result = await synthesize_answer_node(state, llm=llm)
    assert len(result["messages"]) == 1
    assert isinstance(result["messages"][0], AIMessage)
    assert result["messages"][0].content == "Kubeflow chạy trên Kubernetes."
