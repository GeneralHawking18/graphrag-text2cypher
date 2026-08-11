"""Node sinh câu Cypher từ câu hỏi độc lập, kèm vòng thử lại có phản hồi."""
import re
from typing import Any, Dict

from langchain_core.language_models import BaseChatModel
from langchain_core.prompts import ChatPromptTemplate
from langgraph.constants import TAG_NOSTREAM

from src.core.logging import logger
from src.features.knowledge_graph.ai.agents.langgraph.chat_state import ChatGraphState
from src.features.knowledge_graph.ai.agents.langgraph.retry_policy import (
    attempt_number,
    count_attempt,
    last_failure,
    last_failure_reason,
)
from src.features.knowledge_graph.domain.entities.cypher_query import CypherQuery
from src.features.knowledge_graph.domain.interfaces.graph_schema_provider import (
    IGraphSchemaProvider,
)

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
    "quan hệ trong đồ thị. Khi không chắc chắn tuyệt đối, để quan hệ không tên `-[r]-(m)` rồi "
    "`RETURN type(r)` để đồ thị tự cho biết tên.\n"
    "3. KHI CHIỀU QUAN HỆ KHÔNG RÕ, DÙNG `-[r]-(m)` (không mũi tên) để khớp cả hai chiều. Node "
    "đích phải luôn nằm trong ngoặc tròn ngay sau đó — viết đầy đủ `(a)-[r]-(b)`, tuyệt đối "
    "không để mảnh quan hệ này đứng trước một tên trần hay bất kỳ dấu nào khác.\n"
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
    "kiện `id`, dùng `-[r]-(m)` không tên không chiều, và RETURN kèm `type(r)`.\n"
    "- Nếu câu đó ĐÃ bỏ label và ĐÃ dùng `-[r]-(m)` rồi: vấn đề nằm ở TÊN thực thể, không phải ở "
    "pattern. Tên trong câu hỏi thường không trùng khít `id` trong đồ thị (ví dụ người dùng viết "
    "\"Ray\" còn đồ thị có \"Ray Serve\" và \"Ray Ecosystem\"). Hãy đổi từ so bằng sang KHỚP GẦN "
    "ĐÚNG: `WHERE toLower(n.id) CONTAINS toLower(\"...\")`.\n"
    "Câu đã thất bại:\n{failed_cypher}"
)

# CẢ HAI giá trị dưới đây là BIẾN của template (`{failed_cypher}`, `{failure_reason}`),
# không phải text nội suy sẵn — cùng bẫy `KeyError` đã ghi ở trên `CYPHER_RETRY_HUMAN_PROMPT`,
# nhưng ở đây nặng hơn: THÔNG BÁO LỖI CỦA NEO4J CÒN NHIỀU NGOẶC NHỌN HƠN CẢ CÂU CYPHER. Câu
# Cypher thường chỉ có `{id: ...}`, còn thông báo lỗi luôn kèm `{neo4j_code: ...}`,
# `{gql_status: ...}`, và cả `{position: {offset: ..., line: ..., column: ...}}` lồng nhau.
# Nội suy bất kỳ cái nào trong hai cái đó vào chuỗi template sẽ khiến ChatPromptTemplate
# hiểu chúng là tên biến và nổ KeyError ngay lúc render — tức bản sửa độ bền này lại tự tạo
# ra đúng thứ lỗi cứng nó đi sửa. Giá trị của một BIẾN thì không bị template phân tích lại,
# nên cách làm đúng cũng là cách an toàn.
CYPHER_REJECTED_HUMAN_PROMPT = (
    "{question}\n\n"
    "LƯU Ý QUAN TRỌNG: câu Cypher dưới đây KHÔNG CHẠY ĐƯỢC — Neo4j đã TỪ CHỐI nó, kèm lý do "
    "ở dưới. Đây là lỗi CÚ PHÁP hoặc lỗi KIỂU DỮ LIỆU, KHÔNG phải lỗi \"không tìm thấy dữ "
    "liệu\": đừng nới lỏng điều kiện lọc, đừng đổi tên thực thể, đừng đổi cách khớp. Hãy viết "
    "lại MỘT câu ĐÚNG CÚ PHÁP, giữ nguyên ý định truy vấn của câu cũ.\n"
    "Luật quan trọng nhất, vì đây đúng là chỗ đã hỏng nhiều lần trên thực tế: MỌI mảnh quan hệ "
    "phải kèm node đích trong ngoặc tròn ngay sau nó — viết đầy đủ `(a)-[r]-(b)`. Tuyệt đối "
    "không để mảnh quan hệ đứng trước một tên trần không có ngoặc, cũng không để nó đứng trước "
    "bất kỳ dấu nào khác: thêm một dấu `+` vào đó tạo ra một quantified path hợp lệ về cú pháp "
    "nhưng biến biến quan hệ thành LIST, khiến `type(...)` nổ lỗi `Type mismatch`.\n"
    "Câu không chạy được:\n{failed_cypher}\n\n"
    "Neo4j từ chối với lý do:\n{failure_reason}"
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

    Có BA đường vào, ứng với ba prompt khác nhau:

    1. Lần đầu của lượt: `CYPHER_HUMAN_PROMPT` — chỉ câu hỏi, chưa có lỗi nào để chữa.
    2. Câu trước CHẠY ĐƯỢC nhưng trả 0 dòng: `CYPHER_RETRY_HUMAN_PROMPT` — nới lỏng điều
       kiện lọc, hoặc chuyển sang khớp gần đúng tên thực thể.
    3. Câu trước BỊ NEO4J TỪ CHỐI: `CYPHER_REJECTED_HUMAN_PROMPT` — lỗi cú pháp/kiểu, nên
       lời khuyên phải là viết lại cho đúng cú pháp, giữ nguyên ý định truy vấn. Nới lỏng
       một câu không chạy được vẫn cho ra một câu không chạy được.

    Ở cả hai lượt thử lại, câu Cypher đã thất bại được đưa lại vào prompt — không có phản
    hồi đó thì LLM sinh lại đúng câu sai cũ (quan sát thật: 3 lần chạy độc lập ra cùng một
    pattern sai).

    THỨ TỰ KIỂM là load-bearing: `retry_policy.record_rejection` set CẢ HAI key, nên phải
    kiểm lý do từ chối TRƯỚC. Kiểm `failed_cypher` trước thì mọi ca bị từ chối rơi vào
    prompt của ca 0 dòng, và lời khuyên "hãy nới lỏng điều kiện lọc" đi tới LLM cho một lỗi
    cú pháp.

    Args:
        state (ChatGraphState): State hiện tại, cần `standalone_question`. Trạng thái thử
            lại được đọc qua `retry_policy`, không đọc key thô.
        llm (BaseChatModel): Model sinh Cypher, không stream ra client.
        schema_provider (IGraphSchemaProvider): Interface lấy schema đồ thị.

    Raises:
        GraphQueryError: Khi LLM sinh ra câu lệnh ghi. `CypherQuery` validate ngay lúc
            khởi tạo, nên node không cần gọi một hàm kiểm tra riêng — và không thể quên.

    Returns:
        Dict[str, Any]: Cập nhật `cypher_query` và `attempt_count`.
    """
    schema = await schema_provider.get_schema()
    rejection_reason = last_failure_reason(state)
    failed_cypher = last_failure(state)
    variables: Dict[str, Any] = {
        "schema": schema,
        "question": state["standalone_question"],
    }
    # Mỗi nhánh khai đúng những biến mà prompt của nó dùng. Biến THIẾU thì
    # `ChatPromptTemplate` nổ `KeyError` lúc render, còn biến THỪA thì bị bỏ qua im lặng —
    # nên gộp cả ba biến vào một chỗ vẫn chạy, nhưng lúc đó không còn gì trong mã nói prompt
    # nào cần input nào, và một prompt thiếu biến sẽ chỉ lộ ra ở runtime.
    if rejection_reason:
        human_prompt = CYPHER_REJECTED_HUMAN_PROMPT
        variables["failed_cypher"] = failed_cypher
        variables["failure_reason"] = rejection_reason
    elif failed_cypher:
        human_prompt = CYPHER_RETRY_HUMAN_PROMPT
        variables["failed_cypher"] = failed_cypher
    else:
        human_prompt = CYPHER_HUMAN_PROMPT

    prompt = ChatPromptTemplate.from_messages([
        ("system", CYPHER_SYSTEM_PROMPT),
        ("human", human_prompt),
    ])

    chain = prompt | llm.with_config(tags=[TAG_NOSTREAM])
    result = await chain.ainvoke(variables)
    cypher = CypherQuery(text=_extract_cypher(result.text))
    logger.info(f"[generate_cypher] lần {attempt_number(state)}: {cypher.text}")
    return {"cypher_query": cypher, **count_attempt(state)}
