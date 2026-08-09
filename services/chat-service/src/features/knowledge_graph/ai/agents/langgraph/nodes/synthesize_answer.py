"""Node tổng hợp câu trả lời tự nhiên từ kết quả truy vấn."""
import json
from typing import Any, Dict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.prompts import ChatPromptTemplate

from src.features.knowledge_graph.ai.agents.langgraph.chat_state import ChatGraphState

SYNTHESIZE_SYSTEM_PROMPT = (
    "Bạn trả lời câu hỏi của người dùng bằng tiếng Việt, CHỈ dựa trên kết quả truy vấn Cypher dưới "
    "đây. Nếu kết quả rỗng, trả lời rằng không tìm thấy thông tin phù hợp trong Knowledge Graph.\n"
    "TUYỆT ĐỐI KHÔNG biến việc thiếu dữ liệu thành một khẳng định phủ định. \"Không tìm thấy dữ "
    "liệu\" khác \"câu trả lời là không\": cái đầu là thú nhận không biết, cái sau là một khẳng "
    "định về thực tế. Chỉ khẳng định phủ định khi kết quả truy vấn nói rõ điều đó."
)


async def synthesize_answer_node(state: ChatGraphState, llm: BaseChatModel) -> Dict[str, Any]:
    """Node 4: Tổng hợp câu trả lời tự nhiên. Node DUY NHẤT được stream ra client.

    Args:
        state (ChatGraphState): Cần `standalone_question` và `query_result`.
        llm (BaseChatModel): Model sinh câu trả lời.

    Returns:
        Dict[str, Any]: Cập nhật `messages` với một `AIMessage`. Giữ nguyên `id` của
            response vì LangGraph dùng nó để chống stream trùng — mất id thì client
            nhận cả câu trả lời hai lần.
    """
    prompt = ChatPromptTemplate.from_messages([
        ("system", SYNTHESIZE_SYSTEM_PROMPT),
        ("human", "Câu hỏi: {question}\n\nKết quả truy vấn (JSON): {result}"),
    ])
    chain = prompt | llm
    response = await chain.ainvoke({
        "question": state["standalone_question"],
        "result": json.dumps(state["query_result"], ensure_ascii=False),
    })
    return {"messages": [AIMessage(content=response.text, id=response.id)]}
