from dependency_injector.wiring import inject, Provide
from fastapi import APIRouter, Depends, HTTPException, status
from src.features.knowledge_graph.application.use_cases.ingest_documents import IngestDocumentsCommand, IngestDocumentsUseCase
from src.features.knowledge_graph.domain.exceptions import DocumentIngestionError
from src.features.knowledge_graph.presentation.presenters.http_kg_presenter import IngestRequest, IngestResponse
from src.features.knowledge_graph.presentation.di_container import KGContainer

router = APIRouter(prefix="/api/kg", tags=["Knowledge Graph Ingestion"])


@router.post("/ingest", response_model=IngestResponse, status_code=status.HTTP_200_OK)
@inject
async def ingest_documents(
    request: IngestRequest,
    use_case: IngestDocumentsUseCase = Depends(Provide[KGContainer.ingest_use_case])
):
    """Endpoint kích hoạt luồng LangGraph bóc tách Knowledge Graph từ tài liệu Markdown."""
    try:
        res = await use_case.execute(IngestDocumentsCommand(source_path=request.source_path))
        return IngestResponse(
            source_path=res["source_path"],
            nodes_count=res["nodes_count"],
            edges_count=res["edges_count"],
            status=res["status"]
        )
    except DocumentIngestionError as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
