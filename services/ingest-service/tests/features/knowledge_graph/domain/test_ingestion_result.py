from src.features.knowledge_graph.domain.entities.ingestion_result import IngestionResult


def test_ingestion_result_holds_counts_and_source_path():
    result = IngestionResult(
        source_path="/tmp/docs",
        nodes_count=12,
        edges_count=7,
        failed_chunks=0,
    )

    assert result.source_path == "/tmp/docs"
    assert result.nodes_count == 12
    assert result.edges_count == 7
    assert result.failed_chunks == 0


def test_ingestion_result_surfaces_failed_chunks_so_partial_failure_is_never_silent():
    result = IngestionResult(
        source_path="/tmp/docs",
        nodes_count=3,
        edges_count=1,
        failed_chunks=5,
    )

    assert result.failed_chunks == 5
