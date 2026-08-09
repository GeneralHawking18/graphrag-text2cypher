"""Node viết lại câu hỏi hiện tại thành câu hỏi độc lập ngữ cảnh."""
from typing import Any, Dict

from langchain_core.language_models import BaseChatModel
from langchain_core.prompts import ChatPromptTemplate
from langgraph.constants import TAG_NOSTREAM

from src.core.logging import logger
from src.features.knowledge_graph.ai.agents.langgraph.chat_state import ChatGraphState
from src.features.knowledge_graph.ai.agents.langgraph.retry_policy import fresh_budget

CONDENSE_SYSTEM_PROMPT = (
    "Bạn viết lại câu hỏi hiện tại của người dùng thành một câu hỏi độc lập, đầy đủ ngữ cảnh, "
    "không phụ thuộc vào lịch sử hội thoại phía trên. Nếu câu hỏi hiện tại đã rõ ràng và không "
    "cần ngữ cảnh, trả về nguyên văn câu hỏi đó. Chỉ trả về câu hỏi, không giải thích thêm."
)


async def condense_question_node(state: ChatGraphState, llm: BaseChatModel) -> Dict[str, Any]:
    """Node 1: Viết lại câu hỏi hiện tại thành câu hỏi độc lập.

    Đây là node đầu của mỗi lượt, nên cũng là chỗ reset ngân sách thử lại — xem
    `retry_policy.fresh_budget` để biết vì sao việc reset là bắt buộc.

    Args:
        state (ChatGraphState): State hiện tại, cần `messages`.
        llm (BaseChatModel): Model dùng để viết lại. Gắn `TAG_NOSTREAM` để output của
            bước này không bị stream ra client — chỉ node cuối được stream.

    Returns:
        Dict[str, Any]: Cập nhật `standalone_question` và ngân sách thử lại mới.
    """
    messages = state["messages"]
    current_question = messages[-1].text

    if len(messages) <= 1:
        return {"standalone_question": current_question, **fresh_budget()}

    history_text = "\n".join(f"{m.type}: {m.text}" for m in messages[:-1])
    prompt = ChatPromptTemplate.from_messages([
        ("system", CONDENSE_SYSTEM_PROMPT),
        ("human", "Lịch sử hội thoại:\n{history}\n\nCâu hỏi hiện tại: {question}"),
    ])
    chain = prompt | llm.with_config(tags=[TAG_NOSTREAM])
    result = await chain.ainvoke({"history": history_text, "question": current_question})
    logger.info(f"[condense_question] '{current_question}' -> '{result.text}'")
    return {"standalone_question": result.text, **fresh_budget()}
