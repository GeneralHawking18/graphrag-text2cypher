import uuid
from dependency_injector.wiring import inject, Provide
from fastapi import APIRouter, Depends, HTTPException, status
from src.features.knowledge_graph.application.use_cases.ingest_documents import IngestDocumentsCommand, IngestDocumentsUseCase
from src.features.knowledge_graph.application.use_cases.chat_graph import ChatGraphUseCase
from src.features.knowledge_graph.domain.exceptions import DocumentIngestionError
from src.features.knowledge_graph.presentation.presenters.http_kg_presenter import (
    IngestRequest, IngestResponse, ChatRequest, ChatResponse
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

@router.post("/chat", response_model=ChatResponse, status_code=status.HTTP_200_OK)
@inject
async def chat_with_graph(
    request: ChatRequest,
    use_case: ChatGraphUseCase = Depends(Provide[KGContainer.chat_use_case])
):
    """Endpoint truy vấn sơ đồ tri thức Neo4j bằng câu hỏi tự nhiên.

    NOTE: đây là bản tạm thời gom (drain) luồng token thành một câu trả lời đầy đủ để giữ
    tương thích với `ChatResponse` hiện có. Task 8 sẽ thay endpoint này bằng một endpoint
    SSE thực sự streaming, dùng trực tiếp `use_case.stream_answer`.
    """
    thread_id = str(uuid.uuid4())
    tokens = []
    async for event in use_case.stream_answer(thread_id, request.question):
        if event["type"] == "token":
            tokens.append(event["content"])
        elif event["type"] == "error":
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=event["message"])
    return ChatResponse(question=request.question, answer="".join(tokens))
