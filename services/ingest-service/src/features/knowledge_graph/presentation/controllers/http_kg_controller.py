"""Router FastAPI cho Knowledge Graph Ingestion API."""
from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Depends, HTTPException, status

from src.features.knowledge_graph.application.use_cases.ingest_documents import (
    IngestDocumentsCommand,
    IngestDocumentsUseCase,
)
from src.features.knowledge_graph.domain.exceptions import DocumentIngestionError
from src.features.knowledge_graph.presentation.di_container import KGContainer
from src.features.knowledge_graph.presentation.presenters.http_kg_presenter import (
    IngestRequest,
    IngestResponse,
)

router = APIRouter(prefix="/api/kg", tags=["Knowledge Graph Ingestion"])


@router.post("/ingest", response_model=IngestResponse, status_code=status.HTTP_200_OK)
@inject
async def ingest_documents(
    request: IngestRequest,
    use_case: IngestDocumentsUseCase = Depends(Provide[KGContainer.ingest_use_case]),
):
    """Kích hoạt luồng bóc tách Knowledge Graph từ tài liệu Markdown.

    Args:
        request (IngestRequest): Đường dẫn tài liệu cần nạp.
        use_case (IngestDocumentsUseCase): Use case được DI container tiêm vào.

    Raises:
        HTTPException: 500 khi nạp thất bại.

    Returns:
        IngestResponse: Số node/edge đã nạp, số chunk lỗi, và trạng thái.
    """
    try:
        result = await use_case.execute(
            IngestDocumentsCommand(source_path=request.source_path)
        )
    except DocumentIngestionError as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
        )

    return IngestResponse(
        source_path=result.source_path,
        nodes_count=result.nodes_count,
        edges_count=result.edges_count,
        failed_chunks=result.failed_chunks,
        status="completed" if result.failed_chunks == 0 else "completed_with_failures",
    )
