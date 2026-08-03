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
        return {"standalone_question": current_question, **_FRESH_RETRY_BUDGET}

    history_text = "\n".join(f"{m.type}: {m.text}" for m in messages[:-1])
    prompt = ChatPromptTemplate.from_messages([
        ("system", CONDENSE_SYSTEM_PROMPT),
        ("human", "Lịch sử hội thoại:\n{history}\n\nCâu hỏi hiện tại: {question}"),
    ])
    chain = prompt | llm.with_config(tags=[TAG_NOSTREAM])
    result = await chain.ainvoke({"history": history_text, "question": current_question})
    logger.info(f"[condense_question] '{current_question}' -> '{result.text}'")
    return {"standalone_question": result.text, **_FRESH_RETRY_BUDGET}


# Node đầu của mỗi lượt là chỗ duy nhất đúng để reset ngân sách thử lại: state được
# checkpointer lưu xuyên lượt, nên `attempt_count` của lượt trước còn nguyên khi lượt sau
# bắt đầu. Không reset thì từ lượt thứ hai trở đi ngân sách đã cạn và vòng thử lại chết
# im lặng — một lượt đầu chạy đúng không chứng minh được gì về lượt thứ hai.
_FRESH_RETRY_BUDGET = {"attempt_count": 0, "failed_cypher": ""}


# Số lần được sinh Cypher trong một lượt hỏi. 2 = lần đầu + một lần thử lại.
MAX_CYPHER_ATTEMPTS = 2

# Bốn luật dưới đây không phải lý thuyết — mỗi luật ứng với một lỗi quan sát được trên
# Neo4j thật, với schema đã nằm sẵn trong prompt:
#   `(t:Technology {id:'Ray Serve'})`  Ray Serve là Library, nên 0 dòng dù id đúng
#   `-[:SUPPORTS]->`                   quan hệ thật tên SERVES; LLM lấy tên từ chữ "hỗ trợ"
#                                      trong câu hỏi
#   `(Anyscale)-[:DEVELOPED_BY]->()`   chiều ngược; thật là Ray Ecosystem -> Anyscale
#   `RETURN count(f) > 0`              biến 0 dòng thành MỘT dòng `false`, khiến node
#                                      synthesize hiểu "không có dữ liệu" thành "câu trả
#                                      lời là không"
# Ngoặc nhọn phải escape thành `{{ }}`: ChatPromptTemplate coi `{...}` là tên biến, nên
# `{id: "X"}` chưa escape sẽ nổ KeyError lúc render.
CYPHER_SYSTEM_PROMPT = (
    "Bạn là chuyên gia Cypher cho Neo4j. Dựa vào schema đồ thị dưới đây, hãy viết MỘT câu lệnh "
    "Cypher CHỈ ĐỌC (không dùng CREATE, MERGE, DELETE, SET, REMOVE, DROP) để trả lời câu hỏi.\n\n"
    "LUẬT BẮT BUỘC. Mỗi điều kiện trong pattern là một điều kiện lọc, và sai một điều kiện thì "
    "kết quả về 0 dòng chứ không phải \"gần đúng\". Vì vậy chỉ viết những điều kiện bạn chắc:\n"
    "1. KHỚP THỰC THỂ BẰNG id, KHÔNG KÈM LABEL. Viết `(n {{id: \"X\"}})`, đừng viết "
    "`(n:Technology {{id: \"X\"}})`. Nếu X thuộc label khác thì pattern trả về 0 dòng dù id đúng "
    "hoàn toàn. Chỉ dùng label khi câu hỏi hỏi thẳng về một loại (ví dụ \"có bao nhiêu Framework\").\n"
    "2. ĐỪNG SUY TÊN QUAN HỆ TỪ ĐỘNG TỪ TRONG CÂU HỎI. Động từ người dùng dùng không phải tên "
    "quan hệ trong đồ thị. Khi không chắc chắn tuyệt đối, để quan hệ không tên `-[r]-` rồi "
    "`RETURN type(r)` để đồ thị tự cho biết tên.\n"
    "3. KHI CHIỀU QUAN HỆ KHÔNG RÕ, DÙNG `-[r]-` (không mũi tên) để khớp cả hai chiều.\n"
    "4. CÂU HỎI CÓ/KHÔNG: tuyệt đối không dùng `count(...) > 0`, `exists(...)`, `CASE WHEN` hay "
    "bất cứ dạng trả về boolean. Hãy RETURN chính các thực thể tìm được kèm `type(r)`. Lý do: "
    "`count()` trên tập rỗng vẫn trả về MỘT dòng `false`, làm \"không tìm thấy dữ liệu\" bị hiểu "
    "thành \"câu trả lời là không\". Trả về 0 dòng mới là cách đúng để báo không tìm thấy.\n\n"
    "Chỉ trả về câu lệnh Cypher, không giải thích thêm, không bọc trong markdown nếu không cần thiết.\n\n"
    "Schema:\n{schema}"
)

CYPHER_HUMAN_PROMPT = "{question}"

# `{failed_cypher}` là BIẾN của template, không phải text nội suy sẵn. Câu Cypher thất bại
# gần như luôn chứa `{id: ...}`, nên nội suy nó thẳng vào chuỗi template sẽ khiến
# ChatPromptTemplate hiểu `{id: ...}` là tên biến và nổ KeyError.
CYPHER_RETRY_HUMAN_PROMPT = (
    "{question}\n\n"
    "LƯU Ý QUAN TRỌNG: câu Cypher dưới đây vừa được chạy và trả về 0 dòng, nên nó SAI ở đâu đó. "
    "Hãy viết lại câu KHÁC, đừng lặp lại câu đã thất bại. Chọn cách nới lỏng theo tình trạng của "
    "câu đó:\n"
    "- Nếu câu đó CÒN label, tên quan hệ, hoặc mũi tên chỉ chiều: bỏ hết chúng đi. Chỉ giữ điều "
    "kiện `id`, dùng `-[r]-` không tên không chiều, và RETURN kèm `type(r)`.\n"
    "- Nếu câu đó ĐÃ bỏ label và ĐÃ dùng `-[r]-` rồi: vấn đề nằm ở TÊN thực thể, không phải ở "
    "pattern. Tên trong câu hỏi thường không trùng khít `id` trong đồ thị (ví dụ người dùng viết "
    "\"Ray\" còn đồ thị có \"Ray Serve\" và \"Ray Ecosystem\"). Hãy đổi từ so bằng sang KHỚP GẦN "
    "ĐÚNG: `WHERE toLower(n.id) CONTAINS toLower(\"...\")`.\n"
    "Câu đã thất bại:\n{failed_cypher}"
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

    Chạy lần đầu, hoặc chạy lại khi `execute_cypher_node` trả 0 dòng. Ở lượt thử lại,
    câu Cypher đã thất bại được đưa lại vào prompt — không có phản hồi đó thì LLM sinh
    lại đúng câu sai cũ (quan sát thật: 3 lần chạy độc lập ra cùng một pattern sai).

    Args:
        state (ChatGraphState): State hiện tại, cần `standalone_question`. Đọc thêm
            `failed_cypher` và `attempt_count` nếu có.
        llm (BaseChatModel): Model sinh Cypher, không stream ra client.
        schema_provider (IGraphSchemaProvider): Interface lấy schema đồ thị.

    Raises:
        GraphQueryError: Khi LLM sinh ra câu lệnh ghi. `CypherQuery` validate ngay lúc
            khởi tạo, nên node không cần gọi một hàm kiểm tra riêng — và không thể quên.

    Returns:
        Dict[str, Any]: Cập nhật `cypher_query` và `attempt_count`.
    """
    schema = await schema_provider.get_schema()
    failed_cypher = state.get("failed_cypher") or ""
    prompt = ChatPromptTemplate.from_messages([
        ("system", CYPHER_SYSTEM_PROMPT),
        ("human", CYPHER_RETRY_HUMAN_PROMPT if failed_cypher else CYPHER_HUMAN_PROMPT),
    ])
    variables: Dict[str, Any] = {
        "schema": schema,
        "question": state["standalone_question"],
    }
    if failed_cypher:
        variables["failed_cypher"] = failed_cypher

    chain = prompt | llm.with_config(tags=[TAG_NOSTREAM])
    result = await chain.ainvoke(variables)
    cypher = CypherQuery(text=_extract_cypher(result.text))
    attempt_count = state.get("attempt_count", 0) + 1
    logger.info(f"[generate_cypher] lần {attempt_count}: {cypher.text}")
    return {"cypher_query": cypher, "attempt_count": attempt_count}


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
        Dict[str, Any]: Cập nhật `query_result`, kèm `failed_cypher` khi không có dòng nào
            — `route_after_execute` dùng nó để quyết định thử lại, và
            `generate_cypher_node` dùng nó làm phản hồi cho lượt sinh thứ hai.
    """
    cypher = state["cypher_query"]
    result = await read_only_service.run_read_query(cypher.text)
    update: Dict[str, Any] = {"query_result": result}
    if not result:
        update["failed_cypher"] = cypher.text
    return update


def route_after_execute(state: ChatGraphState) -> str:
    """Chọn node kế tiếp sau khi chạy query: trả lời, hay sinh lại Cypher.

    Trước đây đây là một `add_edge` thẳng, nên query trả 0 dòng đi trực tiếp sang
    `synthesize_answer` và một câu Cypher sai là mất luôn câu trả lời.

    Args:
        state (ChatGraphState): State hiện tại, cần `query_result`.

    Returns:
        str: Tên node kế tiếp. Quay lại `generate_cypher` chỉ khi query rỗng VÀ còn ngân
            sách thử. Điều kiện thứ hai không thể bỏ: mỗi lần thử lại của một câu hỏi
            thật sự không có đáp án cũng trả 0 dòng, nên không có chặn thì vòng lặp chạy
            tới `recursion_limit` của LangGraph rồi NÉM EXCEPTION — người dùng nhận lỗi
            500 thay vì câu "không tìm thấy".
    """
    if state["query_result"]:
        return "synthesize_answer"
    if state.get("attempt_count", 0) >= MAX_CYPHER_ATTEMPTS:
        return "synthesize_answer"
    return "generate_cypher"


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
