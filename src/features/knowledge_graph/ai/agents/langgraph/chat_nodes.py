from typing import Any, Dict
from langchain_core.language_models import BaseChatModel
from langchain_core.prompts import ChatPromptTemplate
from src.core.logging import logger
from src.features.knowledge_graph.ai.agents.langgraph.chat_state import ChatGraphState

CONDENSE_SYSTEM_PROMPT = (
    "Bạn viết lại câu hỏi hiện tại của người dùng thành một câu hỏi độc lập, đầy đủ ngữ cảnh, "
    "không phụ thuộc vào lịch sử hội thoại phía trên. Nếu câu hỏi hiện tại đã rõ ràng và không "
    "cần ngữ cảnh, trả về nguyên văn câu hỏi đó. Chỉ trả về câu hỏi, không giải thích thêm."
)


async def condense_question_node(state: ChatGraphState, llm: BaseChatModel) -> Dict[str, Any]:
    """Node 1: Viết lại câu hỏi hiện tại thành câu hỏi độc lập dựa trên lịch sử hội thoại."""
    messages = state["messages"]
    current_question = messages[-1].content

    if len(messages) <= 1:
        return {"standalone_question": current_question}

    history_text = "\n".join(f"{m.type}: {m.content}" for m in messages[:-1])
    prompt = ChatPromptTemplate.from_messages([
        ("system", CONDENSE_SYSTEM_PROMPT),
        ("human", "Lịch sử hội thoại:\n{history}\n\nCâu hỏi hiện tại: {question}"),
    ])
    chain = prompt | llm
    result = await chain.ainvoke({"history": history_text, "question": current_question})
    logger.info(f"[condense_question] '{current_question}' -> '{result.content}'")
    return {"standalone_question": result.content}
