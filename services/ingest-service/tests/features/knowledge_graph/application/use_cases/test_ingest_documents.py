import pytest

from src.features.knowledge_graph.application.use_cases.ingest_documents import (
    IngestDocumentsCommand,
    IngestDocumentsUseCase,
)
from src.features.knowledge_graph.domain.entities.ingestion_result import IngestionResult
from src.features.knowledge_graph.domain.exceptions import DocumentIngestionError


class MockIngestionService:
    """Mock cho IIngestionService — UseCase test không được chạm LLM hay DB."""

    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.received_paths = []

    async def process_document(self, source_path):
        self.received_paths.append(source_path)
        if self.error is not None:
            raise self.error
        return self.result


@pytest.fixture
def valid_command() -> IngestDocumentsCommand:
    return IngestDocumentsCommand(source_path="/tmp/docs")


async def test_execute_when_service_succeeds_should_return_typed_result(valid_command):
    service = MockIngestionService(result=IngestionResult(
        source_path="/tmp/docs", nodes_count=5, edges_count=3, failed_chunks=0,
    ))
    use_case = IngestDocumentsUseCase(ingestion_service=service)

    result = await use_case.execute(valid_command)

    assert isinstance(result, IngestionResult)
    assert result.nodes_count == 5
    assert result.edges_count == 3
    assert service.received_paths == ["/tmp/docs"]


async def test_execute_should_pass_source_path_from_command_unchanged(valid_command):
    service = MockIngestionService(result=IngestionResult(
        source_path="/tmp/docs", nodes_count=0, edges_count=0, failed_chunks=0,
    ))
    use_case = IngestDocumentsUseCase(ingestion_service=service)

    await use_case.execute(valid_command)

    assert service.received_paths == ["/tmp/docs"]


async def test_execute_when_service_fails_should_propagate_domain_exception(valid_command):
    service = MockIngestionService(error=DocumentIngestionError("neo4j down"))
    use_case = IngestDocumentsUseCase(ingestion_service=service)

    with pytest.raises(DocumentIngestionError):
        await use_case.execute(valid_command)


async def test_execute_surfaces_failed_chunks_to_caller(valid_command):
    """Thất bại một phần phải đi hết lên tới người gọi, không bị làm phẳng."""
    service = MockIngestionService(result=IngestionResult(
        source_path="/tmp/docs", nodes_count=2, edges_count=1, failed_chunks=4,
    ))
    use_case = IngestDocumentsUseCase(ingestion_service=service)

    result = await use_case.execute(valid_command)

    assert result.failed_chunks == 4
