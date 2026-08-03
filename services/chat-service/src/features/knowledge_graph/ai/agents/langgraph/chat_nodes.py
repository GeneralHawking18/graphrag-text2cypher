"""Các node của LangGraph workflow hỏi-đáp Text-to-Cypher.

Mọi dependency đi qua interface ở `domain/interfaces/`. Layer này được phép biết
LangChain (`BaseChatModel` là abstract base của LangChain, và layer AI vốn thuộc về
LangChain), nhưng không được phép biết DB client — schema đến từ
`IGraphSchemaProvider`, không từ `Neo4jGraph`.
"""
import json
import re
from typing import Any, Dict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.prompts import ChatPromptTemplate
from langgraph.constants import TAG_NOSTREAM

from src.core.logging import logger
from src.features.knowledge_graph.ai.agents.langgraph.chat_state import ChatGraphState
from src.features.knowledge_graph.domain.entities.cypher_query import CypherQuery
from src.features.knowledge_graph.domain.interfaces.graph_schema_provider import (
    IGraphSchemaProvider,
)
from src.features.knowledge_graph.domain.interfaces.read_only_graph_query import (
    IReadOnlyGraphQuery,
)

CONDENSE_SYSTEM_PROMPT = (
    "Bạn viết lại câu hỏi hiện tại của người dùng thành một câu hỏi độc lập, đầy đủ ngữ cảnh, "
    "không phụ thuộc vào lịch sử hội thoại phía trên. Nếu câu hỏi hiện tại đã rõ ràng và không "
    "cần ngữ cảnh, trả về nguyên văn câu hỏi đó. Chỉ trả về câu hỏi, không giải thích thêm."
)


async def condense_question_node(state: ChatGraphState, llm: BaseChatModel) -> Dict[str, Any]:
    """Node 1: Viết lại câu hỏi hiện tại thành câu hỏi độc lập.

    Args:
        state (ChatGraphState): State hiện tại, cần `messages`.
        llm (BaseChatModel): Model dùng để viết lại. Gắn `TAG_NOSTREAM` để output của
            bước này không bị stream ra client — chỉ node cuối được stream.

    Returns:
        Dict[str, Any]: Cập nhật `standalone_question`.
    """
    messages = state["messages"]
    current_question = messages[-1].text

    if len(messages) <= 1:
        return {"standalone_question": current_question}

    history_text = "\n".join(f"{m.type}: {m.text}" for m in messages[:-1])
    prompt = ChatPromptTemplate.from_messages([
        ("system", CONDENSE_SYSTEM_PROMPT),
        ("human", "Lịch sử hội thoại:\n{history}\n\nCâu hỏi hiện tại: {question}"),
    ])
    chain = prompt | llm.with_config(tags=[TAG_NOSTREAM])
    result = await chain.ainvoke({"history": history_text, "question": current_question})
    logger.info(f"[condense_question] '{current_question}' -> '{result.text}'")
    return {"standalone_question": result.text}


CYPHER_SYSTEM_PROMPT = (
    "Bạn là chuyên gia Cypher cho Neo4j. Dựa vào schema đồ thị dưới đây, hãy viết MỘT câu lệnh "
    "Cypher CHỈ ĐỌC (không dùng CREATE, MERGE, DELETE, SET, REMOVE, DROP) để trả lời câu hỏi. "
    "Chỉ trả về câu lệnh Cypher, không giải thích thêm, không bọc trong markdown nếu không cần thiết.\n\n"
    "Schema:\n{schema}"
)


def _extract_cypher(raw: str) -> str:
    """Bóc câu lệnh Cypher khỏi output LLM, bỏ markdown fence nếu có.

    Args:
        raw (str): Chuỗi thô do LLM trả về.

    Returns:
        str: Câu lệnh Cypher đã làm sạch.
    """
    match = re.search(r"```(?:cypher)?\s*(.*?)```", raw, re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else raw.strip()


async def generate_cypher_node(
    state: ChatGraphState,
    llm: BaseChatModel,
    schema_provider: IGraphSchemaProvider,
) -> Dict[str, Any]:
    """Node 2: Sinh câu Cypher từ câu hỏi độc lập, dựa trên schema hiện tại.

    Args:
        state (ChatGraphState): State hiện tại, cần `standalone_question`.
        llm (BaseChatModel): Model sinh Cypher, không stream ra client.
        schema_provider (IGraphSchemaProvider): Interface lấy schema đồ thị.

    Raises:
        GraphQueryError: Khi LLM sinh ra câu lệnh ghi. `CypherQuery` validate ngay lúc
            khởi tạo, nên node không cần gọi một hàm kiểm tra riêng — và không thể quên.

    Returns:
        Dict[str, Any]: Cập nhật `cypher_query` với một `CypherQuery` đã qua bộ lọc.
    """
    schema = await schema_provider.get_schema()
    prompt = ChatPromptTemplate.from_messages([
        ("system", CYPHER_SYSTEM_PROMPT),
        ("human", "{question}"),
    ])
    chain = prompt | llm.with_config(tags=[TAG_NOSTREAM])
    result = await chain.ainvoke({"schema": schema, "question": state["standalone_question"]})
    cypher = CypherQuery(text=_extract_cypher(result.text))
    logger.info(f"[generate_cypher] {cypher.text}")
    return {"cypher_query": cypher}


async def execute_cypher_node(
    state: ChatGraphState, read_only_service: IReadOnlyGraphQuery
) -> Dict[str, Any]:
    """Node 3: Thực thi câu truy vấn chỉ-đọc.

    Không còn kiểm từ khoá ghi ở đây: `state["cypher_query"]` là một `CypherQuery`, và
    loại đó không thể tồn tại nếu chưa qua bộ lọc.

    Args:
        state (ChatGraphState): State hiện tại, cần `cypher_query`.
        read_only_service (IReadOnlyGraphQuery): Interface truy vấn chỉ-đọc.

    Raises:
        GraphQueryError: Khi database từ chối câu lệnh.

    Returns:
        Dict[str, Any]: Cập nhật `query_result`.
    """
    cypher = state["cypher_query"]
    result = await read_only_service.run_read_query(cypher.text)
    return {"query_result": result}


SYNTHESIZE_SYSTEM_PROMPT = (
    "Bạn trả lời câu hỏi của người dùng bằng tiếng Việt, dựa trên kết quả truy vấn Cypher dưới đây. "
    "Nếu kết quả rỗng, trả lời rằng không tìm thấy thông tin phù hợp trong Knowledge Graph."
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
