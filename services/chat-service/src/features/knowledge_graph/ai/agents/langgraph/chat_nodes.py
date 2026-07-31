import json
import re
from typing import Any, Dict
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_neo4j import Neo4jGraph
from langgraph.constants import TAG_NOSTREAM
from src.core.logging import logger
from src.features.knowledge_graph.ai.agents.langgraph.chat_state import ChatGraphState
from src.features.knowledge_graph.domain.interfaces.read_only_graph_query import IReadOnlyGraphQuery
from src.features.knowledge_graph.domain.exceptions import GraphQueryError

CONDENSE_SYSTEM_PROMPT = (
    "Bạn viết lại câu hỏi hiện tại của người dùng thành một câu hỏi độc lập, đầy đủ ngữ cảnh, "
    "không phụ thuộc vào lịch sử hội thoại phía trên. Nếu câu hỏi hiện tại đã rõ ràng và không "
    "cần ngữ cảnh, trả về nguyên văn câu hỏi đó. Chỉ trả về câu hỏi, không giải thích thêm."
)


async def condense_question_node(state: ChatGraphState, llm: BaseChatModel) -> Dict[str, Any]:
    """Node 1: Viết lại câu hỏi hiện tại thành câu hỏi độc lập dựa trên lịch sử hội thoại."""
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
    """Trích xuất câu lệnh Cypher từ chuỗi đầu vào, bỏ markdown fence nếu có."""
    match = re.search(r"```(?:cypher)?\s*(.*?)```", raw, re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else raw.strip()


async def generate_cypher_node(state: ChatGraphState, llm: BaseChatModel, graph: Neo4jGraph) -> Dict[str, Any]:
    """Node 2: Sinh câu lệnh Cypher từ câu hỏi độc lập, dựa trên schema đồ thị hiện tại."""
    graph.refresh_schema()
    prompt = ChatPromptTemplate.from_messages([
        ("system", CYPHER_SYSTEM_PROMPT),
        ("human", "{question}"),
    ])
    chain = prompt | llm.with_config(tags=[TAG_NOSTREAM])
    result = await chain.ainvoke({"schema": graph.schema, "question": state["standalone_question"]})
    cypher = _extract_cypher(result.text)
    logger.info(f"[generate_cypher] {cypher}")
    return {"cypher_query": cypher}


FORBIDDEN_KEYWORDS = ("CREATE", "MERGE", "DELETE", "SET", "REMOVE", "DROP")

# Các mẫu bổ sung không phải là từ khoá đơn (APOC write procedure có dấu chấm,
# `LOAD CSV` là 2 từ) nên không dùng chung khuôn `\b{kw}\b` phía trên. Đây vẫn
# là lớp phòng thủ ứng dụng thứ nhất (bên cạnh Neo4j read-transaction) — bắt cả
# `apoc.refactor.*` / `apoc.periodic.*` (APOC write procedure) lẫn `LOAD CSV`
# (cho phép Cypher đọc file/URL bất kỳ từ trong container Neo4j — vector SSRF/
# đọc file cục bộ dù bản thân là câu lệnh chỉ-đọc).
FORBIDDEN_PATTERNS = (
    (r"\bAPOC\.REFACTOR\.", "APOC.REFACTOR"),
    (r"\bAPOC\.PERIODIC\.", "APOC.PERIODIC"),
    (r"\bLOAD\s+CSV\b", "LOAD CSV"),
)


def _assert_read_only(cypher: str) -> None:
    """Kiểm tra Cypher không chứa từ khoá ghi hoặc APOC write procedure bị cấm."""
    upper = cypher.upper()
    for kw in FORBIDDEN_KEYWORDS:
        if re.search(rf"\b{kw}\b", upper):
            raise GraphQueryError(f"Câu Cypher chứa từ khoá ghi bị cấm: {kw}")
    for pattern, label in FORBIDDEN_PATTERNS:
        if re.search(pattern, upper):
            raise GraphQueryError(f"Câu Cypher chứa từ khoá ghi bị cấm: {label}")


async def execute_cypher_node(state: ChatGraphState, read_only_service: IReadOnlyGraphQuery) -> Dict[str, Any]:
    """Node 3: Thực thi Cypher chỉ-đọc, chặn từ khoá ghi trước khi gọi DB."""
    cypher = state["cypher_query"]
    _assert_read_only(cypher)
    result = await read_only_service.run_read_query(cypher)
    return {"query_result": result}


SYNTHESIZE_SYSTEM_PROMPT = (
    "Bạn trả lời câu hỏi của người dùng bằng tiếng Việt, dựa trên kết quả truy vấn Cypher dưới đây. "
    "Nếu kết quả rỗng, trả lời rằng không tìm thấy thông tin phù hợp trong Knowledge Graph."
)


async def synthesize_answer_node(state: ChatGraphState, llm: BaseChatModel) -> Dict[str, Any]:
    """Node 4: Tổng hợp câu trả lời tự nhiên từ kết quả Cypher. Node DUY NHẤT được stream ra client."""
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
