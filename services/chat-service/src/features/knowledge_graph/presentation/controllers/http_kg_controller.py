"""Router FastAPI cho Knowledge Graph Chat API."""
import json

from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse

from src.features.knowledge_graph.application.use_cases.ask_graph_question import (
    AskGraphQuestionCommand,
    AskGraphQuestionUseCase,
)
from src.features.knowledge_graph.application.use_cases.get_chat_history import (
    GetChatHistoryCommand,
    GetChatHistoryUseCase,
)
from src.features.knowledge_graph.presentation.di_container import KGContainer
from src.features.knowledge_graph.presentation.presenters.http_kg_presenter import (
    ChatHistoryResponse,
    ChatRequest,
    chat_event_to_wire,
    to_history_response,
)

router = APIRouter(prefix="/api/kg", tags=["Knowledge Graph Chat"])


@router.post("/chat", status_code=status.HTTP_200_OK)
@inject
async def chat_with_graph(
    request: ChatRequest,
    use_case: AskGraphQuestionUseCase = Depends(Provide[KGContainer.ask_question_use_case]),
):
    """Hỏi-đáp dạng streaming (SSE) trên Knowledge Graph, có nhớ hội thoại.

    Args:
        request (ChatRequest): `thread_id` và câu hỏi.
        use_case (AskGraphQuestionUseCase): Use case được DI container tiêm vào.

    Returns:
        StreamingResponse: Chuỗi SSE, mỗi dòng `data: {...}` là một event đã serialize.
    """

    async def event_stream():
        """Sinh từng dòng SSE từ typed event của domain."""
        command = AskGraphQuestionCommand(
            thread_id=request.thread_id, question=request.question
        )
        async for event in use_case.execute(command):
            payload = json.dumps(chat_event_to_wire(event), ensure_ascii=False)
            yield f"data: {payload}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get(
    "/history/{thread_id}",
    response_model=ChatHistoryResponse,
    status_code=status.HTTP_200_OK,
)
@inject
async def get_chat_history(
    thread_id: str,
    use_case: GetChatHistoryUseCase = Depends(Provide[KGContainer.get_history_use_case]),
):
    """Lấy lại lịch sử hội thoại theo thread_id từ checkpoint Mongo.

    Args:
        thread_id (str): Định danh phiên hội thoại lấy từ đường dẫn URL.
        use_case (GetChatHistoryUseCase): Use case được DI container tiêm vào.

    Returns:
        ChatHistoryResponse: Lịch sử theo thứ tự thời gian. Rỗng nếu thread mới.
    """
    messages = await use_case.execute(GetChatHistoryCommand(thread_id=thread_id))
    return to_history_response(thread_id=thread_id, messages=messages)
