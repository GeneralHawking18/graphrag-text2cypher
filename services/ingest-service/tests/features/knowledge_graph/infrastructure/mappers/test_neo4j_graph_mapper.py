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
    assert "MERGE (n:Entity {id: $id})" in cypher
    assert "SET n += $properties" in cypher
    assert "SET n:`Technology`" in cypher
    assert params == {
        "id": "Kubeflow",
        "properties": {"description": "MLOps"},
        "source_file": None,
    }


def test_node_merge_keys_on_id_alone_so_one_entity_cannot_split_into_two_nodes():
    """Lỗi dữ liệu thật đã quan sát được trên graph đã dựng.

    Câu MERGE cũ là `MERGE (n:\\`{label}\\` {id: $id})`, tức danh tính node là CẶP
    (label, id). Tài liệu nguồn tả TensorFlow hai lần ở hai chunk khác nhau — một lần
    như "Technology", một lần như "Framework" — nên graph có HAI node cùng tên
    "TensorFlow".

    Hậu quả lan sang cạnh: `_EDGE_MERGE` lại MATCH theo `id` KHÔNG kèm label, nên nó
    khớp cả hai node và tạo hai cạnh trùng (`Ray Serve -SERVES-> TensorFlow` xuất hiện
    2 lần, `TensorFlow Serving -SUPPORTS-> TensorFlow` cũng 2 lần).

    Gốc lỗi là sự BẤT ĐỐI XỨNG: node định danh bằng (label, id), cạnh định danh bằng
    id. Sửa bằng cách chọn một: `id` là danh tính, label là thứ cộng thêm.
    """
    graph = KnowledgeGraphEntity(
        nodes=[
            NodeEntity(id="TensorFlow", type="Technology", properties={}),
            NodeEntity(id="TensorFlow", type="Framework", properties={}),
        ],
        edges=[],
    )

    statements = Neo4jGraphMapper.node_statements(graph)

    merge_clauses = {cypher.strip().splitlines()[0].strip() for cypher, _ in statements}
    assert merge_clauses == {"MERGE (n:Entity {id: $id})"}, (
        "Hai node cùng id phải MERGE vào cùng một node; label không được nằm trong "
        "khoá MERGE."
    )
    assert [params["id"] for _, params in statements] == ["TensorFlow", "TensorFlow"]


def test_edge_statements_match_endpoints_on_the_entity_label():
    """Cạnh phải tìm đầu mút qua `:Entity` — cùng khoá với node, và có index.

    MATCH không label buộc Neo4j quét toàn bộ node. `:Entity` có ràng buộc UNIQUE nên
    Neo4j tạo index cho nó, và đây là label duy nhất luôn đúng với mọi thực thể.
    """
    graph = KnowledgeGraphEntity(
        nodes=[],
        edges=[EdgeEntity(source_id="A", target_id="B", type="REL", properties={})],
    )

    cypher, _ = Neo4jGraphMapper.edge_statements(graph)[0]

    assert "MATCH (source:Entity {id: $source_id})" in cypher
    assert "MATCH (target:Entity {id: $target_id})" in cypher


def test_node_statements_accumulate_source_files_instead_of_overwriting():
    """Xuất xứ phải GỘP, vì cùng một thực thể xuất hiện trong nhiều tài liệu.

    Bộ tài liệu thật có 23 file và các khái niệm như "Model Serving" hay "Ray" xuất
    hiện ở hàng chục chỗ. Nếu xuất xứ nằm trong `properties`, `SET n += $properties`
    ghi đè và node chỉ còn dấu vết của file cuối cùng được nạp — tức không thể truy
    ngược một sự thật về tài liệu nào nói ra nó.
    """
    graph = KnowledgeGraphEntity(
        nodes=[NodeEntity(id="Ray", type="Ecosystem", properties={}, source_file="a.md")],
        edges=[],
    )

    cypher, params = Neo4jGraphMapper.node_statements(graph)[0]

    assert params["source_file"] == "a.md"
    assert "source_files" in cypher
    # Phải cộng vào danh sách cũ, không được gán thẳng.
    assert "coalesce(n.source_files, [])" in cypher
    # Và phải idempotent: nạp lại cùng file không được nhân đôi phần tử.
    assert "IN coalesce(n.source_files, [])" in cypher


def test_node_statements_leave_source_files_untouched_when_source_unknown():
    """`source_file=None` không được biến `source_files` thành [null]."""
    graph = KnowledgeGraphEntity(
        nodes=[NodeEntity(id="X", type="Concept", properties={})],
        edges=[],
    )

    cypher, params = Neo4jGraphMapper.node_statements(graph)[0]

    assert params["source_file"] is None
    assert "$source_file IS NULL" in cypher


def test_edge_statements_carry_source_file_too():
    """Quan hệ cũng cần xuất xứ: một quan hệ sai cần truy được về tài liệu đã sinh ra nó."""
    graph = KnowledgeGraphEntity(
        nodes=[],
        edges=[EdgeEntity(source_id="A", target_id="B", type="REL", source_file="b.md")],
    )

    cypher, params = Neo4jGraphMapper.edge_statements(graph)[0]

    assert params["source_file"] == "b.md"
    assert "coalesce(r.source_files, [])" in cypher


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
        "source_file": None,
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
