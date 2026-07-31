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
        ("Người dùng", "Người_dùng"),
        ("Kiến trúc dữ liệu", "Kiến_trúc_dữ_liệu"),
    ],
)
def test_sanitize_label_strips_everything_that_could_break_out_of_backticks(raw, expected):
    """Bug #19: node.type do LLM sinh ra và được nội suy thẳng vào label Cypher.
    Một backtick trong đó thoát khỏi dấu nháy và cho phép chèn Cypher tuỳ ý."""
    assert Neo4jGraphMapper.sanitize_label(raw) == expected


def test_sanitize_label_keeps_diacritics_so_distinct_vietnamese_types_do_not_collide():
    """Whitelist ASCII biến cả "Kiến trúc" và "Kiên trúc" thành "Ki_n_tr_c", gộp
    hai loại thực thể khác nhau vào cùng một label. Tài liệu nguồn là tiếng Việt
    nên đây là lỗi dữ liệu thật, không phải chuyện thẩm mỹ."""
    assert Neo4jGraphMapper.sanitize_label("Kiến trúc") != Neo4jGraphMapper.sanitize_label("Kiên trúc")


def test_sanitize_label_still_strips_backtick_even_though_it_keeps_unicode():
    """Nới whitelist sang Unicode không được làm giảm an toàn: backtick không phải
    word character nên vẫn bị loại."""
    assert "`" not in Neo4jGraphMapper.sanitize_label("Tech`Injection")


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


def test_edge_statements_use_sanitized_relation():
    """Nhánh edge phải được bảo vệ y như nhánh node — cùng payload thoát backtick."""
    graph = KnowledgeGraphEntity(
        nodes=[],
        edges=[EdgeEntity(
            source_id="A", target_id="B",
            type="REL`]->(x) DETACH DELETE (n)-[:Y", properties={},
        )],
    )

    cypher, _ = Neo4jGraphMapper.edge_statements(graph)[0]

    assert "DETACH DELETE (n)" not in cypher
    assert cypher.count("`") == 2
