import json
from dependency_injector.wiring import inject, Provide
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from src.features.knowledge_graph.application.use_cases.ingest_documents import IngestDocumentsCommand, IngestDocumentsUseCase
from src.features.knowledge_graph.application.use_cases.chat_graph import ChatGraphCommand, ChatGraphUseCase
from src.features.knowledge_graph.domain.exceptions import DocumentIngestionError
from src.features.knowledge_graph.presentation.presenters.http_kg_presenter import (
    IngestRequest, IngestResponse, ChatRequest
)
from src.features.knowledge_graph.presentation.di_container import KGContainer

router = APIRouter(prefix="/api/kg", tags=["Knowledge Graph"])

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

@router.post("/chat", status_code=status.HTTP_200_OK)
@inject
async def chat_with_graph(
    request: ChatRequest,
    use_case: ChatGraphUseCase = Depends(Provide[KGContainer.chat_use_case])
):
    """Endpoint hỏi-đáp dạng streaming (SSE) trên Knowledge Graph, có nhớ hội thoại theo thread_id."""
    async def event_stream():
        async for event in use_case.execute(ChatGraphCommand(thread_id=request.thread_id, question=request.question)):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")

@router.get("/history/{thread_id}", status_code=status.HTTP_200_OK)
@inject
async def get_chat_history(
    thread_id: str,
    use_case: ChatGraphUseCase = Depends(Provide[KGContainer.chat_use_case])
):
    """Endpoint lấy lại lịch sử hội thoại theo thread_id từ checkpoint Mongo."""
    messages = await use_case.get_history(thread_id)
    return {"thread_id": thread_id, "messages": messages}
