import pytest
from src.features.knowledge_graph.infrastructure.repositories.neo4j_read_only_query_service import (
    Neo4jReadOnlyQueryService,
)
from src.features.knowledge_graph.domain.exceptions import GraphQueryError

pytestmark = pytest.mark.integration

# Test này cần Neo4j đang chạy tại settings.NEO4J_URI.


async def test_read_query_succeeds():
    service = Neo4jReadOnlyQueryService()
    try:
        result = await service.run_read_query("RETURN 1 AS value")
        assert result == [{"value": 1}]
    finally:
        await service.close()


async def test_write_query_is_rejected_by_neo4j_server():
    service = Neo4jReadOnlyQueryService()
    try:
        with pytest.raises(GraphQueryError):
            await service.run_read_query("CREATE (n:PlanVerificationNode) RETURN n")
    finally:
        await service.close()
