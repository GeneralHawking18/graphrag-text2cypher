import pytest

from src.features.knowledge_graph.domain.entities.graph_entity import (
    EdgeEntity,
    KnowledgeGraphEntity,
    NodeEntity,
)
from src.features.knowledge_graph.domain.exceptions import InvalidGraphLabelError
from src.features.knowledge_graph.infrastructure.mappers.neo4j_graph_mapper import (
    Neo4jGraphMapper,
)


def test_node_statements_produce_merge_cypher_with_parameterised_id_and_properties():
    graph = KnowledgeGraphEntity(
        nodes=[NodeEntity(id="Kubeflow", type="Technology", properties={"description": "MLOps"})],
        edges=[],
    )

    statements = Neo4jGraphMapper.node_statements(graph)

    assert len(statements) == 1
    cypher, params = statements[0]
    assert "MERGE (n:`Technology` {id: $id})" in cypher
    assert "SET n += $properties" in cypher
    assert params == {"id": "Kubeflow", "properties": {"description": "MLOps"}}


def test_edge_statements_produce_merge_cypher_with_parameterised_endpoints():
    graph = KnowledgeGraphEntity(
        nodes=[],
        edges=[EdgeEntity(
            source_id="Kubeflow",
            target_id="Kubernetes",
            type="BUILT_ON",
            properties={"description": "chạy trên"},
        )],
    )

    statements = Neo4jGraphMapper.edge_statements(graph)

    assert len(statements) == 1
    cypher, params = statements[0]
    assert "MERGE (source)-[r:`BUILT_ON`]->(target)" in cypher
    assert params == {
        "source_id": "Kubeflow",
        "target_id": "Kubernetes",
        "properties": {"description": "chạy trên"},
    }


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Technology", "Technology"),
        ("Model Serving", "Model_Serving"),
        ("Tech-Stack", "Tech_Stack"),
        ("Tech`) DETACH DELETE (n", "Tech_DETACH_DELETE_n"),
        ("Người dùng", "Ng_i_d_ng"),
    ],
)
def test_sanitize_label_strips_everything_that_could_break_out_of_backticks(raw, expected):
    """Bug #19: node.type do LLM sinh ra và được nội suy thẳng vào label Cypher.
    Một backtick trong đó thoát khỏi dấu nháy và cho phép chèn Cypher tuỳ ý."""
    assert Neo4jGraphMapper.sanitize_label(raw) == expected


def test_sanitize_label_rejects_value_that_becomes_empty():
    """Phải là typed domain exception, không phải `ValueError` thô — đó là
    chính quy tắc mà refactor này đang thực thi."""
    with pytest.raises(InvalidGraphLabelError):
        Neo4jGraphMapper.sanitize_label("```")


def test_node_statements_use_sanitized_label():
    graph = KnowledgeGraphEntity(
        nodes=[NodeEntity(id="X", type="Tech`) DETACH DELETE (n", properties={})],
        edges=[],
    )

    cypher, _ = Neo4jGraphMapper.node_statements(graph)[0]

    assert "`Tech_DETACH_DELETE_n`" in cypher
    assert "DETACH DELETE (n" not in cypher
