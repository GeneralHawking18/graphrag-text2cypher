import asyncio
import time

from src.features.knowledge_graph.domain.interfaces.graph_schema_provider import (
    IGraphSchemaProvider,
)
from src.features.knowledge_graph.infrastructure.repositories.neo4j_schema_provider import (
    Neo4jSchemaProvider,
)


def test_neo4j_schema_provider_implements_the_domain_interface():
    assert issubclass(Neo4jSchemaProvider, IGraphSchemaProvider)


class FakeGraph:
    """Giả lập `Neo4jGraph.query` cho ba truy vấn metadata."""

    def __init__(self, labels, rel_types, prop_keys, delay: float = 0.0):
        self.labels = labels
        self.rel_types = rel_types
        self.prop_keys = prop_keys
        self.delay = delay
        self.queries = []

    def query(self, query, params=None):
        self.queries.append(query)
        if self.delay:
            time.sleep(self.delay)
        if "db.labels" in query:
            return [{"label": x} for x in self.labels]
        if "db.relationshipTypes" in query:
            return [{"relationshipType": x} for x in self.rel_types]
        if "db.propertyKeys" in query:
            return [{"propertyKey": x} for x in self.prop_keys]
        raise AssertionError(f"Truy vấn không mong đợi: {query}")


def _provider(graph) -> Neo4jSchemaProvider:
    p = Neo4jSchemaProvider.__new__(Neo4jSchemaProvider)
    p._graph = graph
    return p


async def test_get_schema_lists_labels_relationship_types_and_properties():
    graph = FakeGraph(
        labels=["Concept", "Entity", "Framework"],
        rel_types=["BUILT_ON", "USES"],
        prop_keys=["description", "id", "source_files"],
    )

    schema = await _provider(graph).get_schema()

    assert "Concept" in schema and "Framework" in schema
    assert "BUILT_ON" in schema and "USES" in schema
    assert "description" in schema and "id" in schema


async def test_get_schema_hides_the_internal_entity_label():
    """`:Entity` là khoá danh tính do ingest gắn, không phải khái niệm nghiệp vụ.

    Để nó lọt vào schema gây hai hại: LLM sinh Cypher lọc theo một label vô nghĩa, và
    schema mặc định của `Neo4jGraph` liệt kê MỌI quan hệ hai lần — một lần với label
    thật, một lần với `:Entity` — làm phình đúng phần tốn token nhất.
    """
    graph = FakeGraph(labels=["Entity", "Concept"], rel_types=["USES"], prop_keys=["id"])

    schema = await _provider(graph).get_schema()

    assert "Entity" not in schema
    assert "Concept" in schema


async def test_get_schema_stays_small_when_the_graph_has_many_relationship_types():
    """Kích thước schema phải tăng theo SỐ LOẠI, không theo số TỔ HỢP.

    Đồ thị thật (878 node, 912 quan hệ, 177 loại quan hệ, 24 label) làm
    `Neo4jGraph.schema` phình lên 2.282 dòng / ~21.300 token, vượt hạn mức token đầu
    vào mỗi phút của một số model và khiến mỗi lượt chat mất 36 giây chỉ để đọc schema.
    Ba danh sách phẳng thì 177 loại chỉ tốn 177 cái tên, không phải 177 x 24 dòng.
    """
    graph = FakeGraph(
        labels=[f"Label{i}" for i in range(24)],
        rel_types=[f"REL_TYPE_{i}" for i in range(177)],
        prop_keys=["description", "id", "source_files"],
    )

    schema = await _provider(graph).get_schema()

    assert len(schema) < 6000, f"schema phình lên {len(schema)} ký tự"
    assert schema.count("\n") < 20, "schema phải là danh sách phẳng, không phải từng dòng tổ hợp"
    assert "REL_TYPE_176" in schema, "vẫn phải liệt kê đủ tên loại quan hệ"


async def test_get_schema_uses_metadata_procedures_not_a_data_scan():
    """Phải đọc metadata, không quét dữ liệu — thời gian không được phụ thuộc số node."""
    graph = FakeGraph(labels=["Concept"], rel_types=["USES"], prop_keys=["id"])

    await _provider(graph).get_schema()

    assert len(graph.queries) == 3
    assert all("MATCH" not in q for q in graph.queries)


async def test_get_schema_does_not_block_the_event_loop():
    """Bản cũ gọi I/O đồng bộ ngay trong async node, chặn toàn bộ event loop mỗi lượt
    chat, kể cả các request khác đang chạy.

    Test chứng minh loop vẫn chạy task khác trong lúc chờ: nếu bị chặn thì `ticker`
    không tick được lần nào.
    """
    ticks = []
    graph = FakeGraph(labels=["Concept"], rel_types=["USES"], prop_keys=["id"], delay=0.2)

    async def ticker():
        for _ in range(10):
            ticks.append(1)
            await asyncio.sleep(0.01)

    schema, _ = await asyncio.gather(_provider(graph).get_schema(), ticker())

    assert "Concept" in schema
    assert len(ticks) == 10
