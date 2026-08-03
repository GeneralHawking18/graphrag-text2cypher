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


class SlowSyncGraph:
    """Giả lập `Neo4jGraph` với `refresh_schema()` là I/O đồng bộ chậm."""

    schema = "(:Technology)-[:BUILT_ON]->(:Technology)"

    def refresh_schema(self):
        time.sleep(0.2)


async def test_get_schema_does_not_block_the_event_loop():
    """Bản cũ gọi `graph.refresh_schema()` — I/O đồng bộ — ngay trong async node, chặn
    toàn bộ event loop mỗi lượt chat, kể cả các request khác đang chạy.

    Test chứng minh loop vẫn chạy được task khác trong lúc chờ schema: nếu bị chặn thì
    `ticker` không tick được lần nào trong 0.2 giây đó.
    """
    ticks = []

    provider = Neo4jSchemaProvider.__new__(Neo4jSchemaProvider)
    provider._graph = SlowSyncGraph()

    async def ticker():
        for _ in range(10):
            ticks.append(1)
            await asyncio.sleep(0.01)

    schema, _ = await asyncio.gather(provider.get_schema(), ticker())

    assert schema == "(:Technology)-[:BUILT_ON]->(:Technology)"
    assert len(ticks) == 10


async def test_get_schema_actually_refreshes_before_reading():
    """Đọc `.schema` mà không refresh trước sẽ trả về schema cũ, nên LLM sinh Cypher
    dựa trên đồ thị lỗi thời sau mỗi lần ingest."""
    calls = []

    class RecordingGraph:
        schema = "(:A)-[:R]->(:B)"

        def refresh_schema(self):
            calls.append("refresh")

    provider = Neo4jSchemaProvider.__new__(Neo4jSchemaProvider)
    provider._graph = RecordingGraph()

    await provider.get_schema()

    assert calls == ["refresh"]
