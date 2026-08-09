from src.features.knowledge_graph.ai.agents.langgraph.nodes.execute_cypher import (
    execute_cypher_node,
)
from src.features.knowledge_graph.domain.entities.cypher_query import CypherQuery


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


async def test_execute_cypher_node_clears_failed_cypher_when_rows_present():
    """Truy vấn thành công phải XOÁ câu thất bại cũ, không phải bỏ qua key.

    Bỏ qua thì sau một lần thử lại thành công, state vẫn mang câu sai của lần trước.
    """
    service = FakeReadOnlyService(rows=[{"n": "Kubeflow"}])
    state = {"cypher_query": CypherQuery(text="MATCH (n) RETURN n")}
    result = await execute_cypher_node(state, read_only_service=service)
    assert result["failed_cypher"] == ""


async def test_execute_cypher_node_records_failed_cypher_when_no_rows():
    service = FakeReadOnlyService(rows=[])
    state = {"cypher_query": CypherQuery(text="MATCH (n:Sai {id: 'X'}) RETURN n")}
    result = await execute_cypher_node(state, read_only_service=service)
    assert result["query_result"] == []
    assert result["failed_cypher"] == "MATCH (n:Sai {id: 'X'}) RETURN n"
