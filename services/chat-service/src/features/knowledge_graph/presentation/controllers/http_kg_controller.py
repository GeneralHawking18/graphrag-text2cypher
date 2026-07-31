import json
from dependency_injector.wiring import inject, Provide
from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse
from src.features.knowledge_graph.application.use_cases.chat_graph import ChatGraphCommand, ChatGraphUseCase
from src.features.knowledge_graph.presentation.presenters.http_kg_presenter import ChatRequest
from src.features.knowledge_graph.presentation.di_container import KGContainer

router = APIRouter(prefix="/api/kg", tags=["Knowledge Graph Chat"])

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
