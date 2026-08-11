"""Chính sách thử lại sinh Cypher: chủ sở hữu duy nhất của `attempt_count`, `failed_cypher`
và `failure_reason`.

Module này cố tình KHÔNG import LangChain, không biết tên các node, không chạm DB. Nó
nhận state dạng dict và trả về dict cập nhật để LangGraph merge, nên test được bằng dict
thuần.

Trước đây chính sách này rải ở bốn nơi — reset ngân sách trong node condense, tăng đếm
trong node generate, ghi câu thất bại trong node execute, kiểm ngân sách trong hàm rẽ
nhánh. Một chính sách, bốn chỗ phải sửa cùng lúc và không có gì bắt buộc chúng đồng bộ.
"""
from typing import Any, Dict, List

from src.features.knowledge_graph.ai.agents.langgraph.chat_state import ChatGraphState

# Số lần được sinh Cypher trong một lượt hỏi. 2 = lần đầu + một lần thử lại.
MAX_CYPHER_ATTEMPTS = 2

# Nhãn rẽ nhánh, KHÔNG phải tên node: `chat_graph` giữ việc ánh xạ nhãn sang node thật.
# Nhờ vậy chèn thêm node vào nhánh thử lại không phải sửa file này.
RETRY = "retry"
GIVE_UP = "give_up"


def fresh_budget() -> Dict[str, Any]:
    """Ngân sách thử lại mới tinh cho một lượt hỏi.

    Node đầu của mỗi lượt là chỗ duy nhất đúng để gọi hàm này: state được checkpointer lưu
    XUYÊN LƯỢT, nên `attempt_count` của lượt trước còn nguyên khi lượt sau bắt đầu. Không
    reset thì từ lượt thứ hai trở đi ngân sách đã cạn và vòng thử lại chết im lặng — một
    lượt đầu chạy đúng không chứng minh được gì về lượt thứ hai.

    Returns:
        Dict[str, Any]: Dict mới mỗi lần gọi (không phải hằng số dùng chung). Zero CẢ BA
            key thuộc chính sách — bỏ sót một key nào cũng để trạng thái thất bại của lượt
            trước rò sang lượt sau và làm lệch việc chọn prompt ở lần sinh Cypher đầu tiên.
    """
    return {"attempt_count": 0, "failed_cypher": "", "failure_reason": ""}


def attempt_number(state: ChatGraphState) -> int:
    """Số hiệu của lần sinh Cypher SẮP diễn ra.

    Tồn tại để node ghi log `lần {n}` mà không phải chạm key trạng thái thô.

    Args:
        state (ChatGraphState): State hiện tại.

    Returns:
        int: 1 cho lần đầu của lượt.
    """
    return state.get("attempt_count", 0) + 1


def count_attempt(state: ChatGraphState) -> Dict[str, Any]:
    """Ghi nhận thêm một lần sinh Cypher.

    Args:
        state (ChatGraphState): State hiện tại.

    Returns:
        Dict[str, Any]: Cập nhật `attempt_count`.
    """
    return {"attempt_count": attempt_number(state)}


def last_failure(state: ChatGraphState) -> str:
    """Câu Cypher vừa thất bại trong lượt này.

    Args:
        state (ChatGraphState): State hiện tại.

    Returns:
        str: Chuỗi rỗng nghĩa là lượt này chưa có lần nào thất bại. Luôn là `str` kể cả
            khi key mang giá trị `None`, vì node dùng kết quả này làm điều kiện chọn prompt.
    """
    return state.get("failed_cypher") or ""


def last_failure_reason(state: ChatGraphState) -> str:
    """Lý do Neo4j từ chối câu Cypher vừa rồi.

    Args:
        state (ChatGraphState): State hiện tại.

    Returns:
        str: Chuỗi rỗng nghĩa là lần vừa rồi KHÔNG bị từ chối (chạy được, dù có thể 0
            dòng). Luôn là `str` kể cả khi key mang `None` — cùng lý do như `last_failure`:
            node dùng kết quả này làm điều kiện chọn prompt, và còn đưa nó vào tham số của
            `ChatPromptTemplate`, nơi `None` sẽ render ra chữ "None" trong prompt.
    """
    return state.get("failure_reason") or ""


def record_outcome(rows: List[Dict[str, Any]], cypher_text: str) -> Dict[str, Any]:
    """Ghi nhận kết quả một lần chạy truy vấn ĐÃ CHẠY ĐƯỢC.

    Trả về `failed_cypher` trong CẢ HAI trường hợp — có dòng thì xoá, không dòng thì ghi.
    Không có nhánh nào bỏ qua key, nên giá trị cũ không có đường sống sót sang lần thử sau.

    `failure_reason` chịu đúng kỷ luật đó, và bị XOÁ ở CẢ HAI nhánh: hàm này chỉ được gọi
    khi câu lệnh chạy xong mà không bị từ chối, nên dù có dòng hay không thì cũng không còn
    lý do từ chối nào đúng nữa. Bỏ qua key ở nhánh 0 dòng sẽ để lý do của lần trước sống
    sót, và `generate_cypher_node` chọn prompt "câu này không chạy được" cho một câu đã
    chạy được hoàn toàn.

    Args:
        rows (List[Dict[str, Any]]): Kết quả thô từ database.
        cypher_text (str): Câu Cypher vừa chạy.

    Returns:
        Dict[str, Any]: Cập nhật `failed_cypher` và `failure_reason`.
    """
    return {"failed_cypher": cypher_text if not rows else "", "failure_reason": ""}


def record_rejection(cypher_text: str, reason: str) -> Dict[str, Any]:
    """Ghi nhận một câu Cypher bị database TỪ CHỐI, tức không chạy được.

    Khác `record_outcome` ở chỗ có `failure_reason`: "câu này Neo4j từ chối" là một loại
    thất bại khác với "câu này chạy được nhưng 0 dòng". Lời khuyên nới lỏng điều kiện lọc
    hoàn toàn vô nghĩa với một lỗi cú pháp hay lỗi kiểu, nên phía sinh Cypher cần phân biệt
    được hai ca, và `failure_reason` là thứ duy nhất phân biệt chúng.

    Args:
        cypher_text (str): Câu Cypher bị từ chối.
        reason (str): Thông báo lỗi của database.

    Returns:
        Dict[str, Any]: Cập nhật `failed_cypher` và `failure_reason`.
    """
    return {"failed_cypher": cypher_text, "failure_reason": reason}


def has_retry_budget(state: ChatGraphState) -> bool:
    """Còn được sinh Cypher thêm một lần nữa hay không.

    State thiếu `attempt_count` được coi như chưa thử lần nào, nên vẫn còn ngân sách.

    Args:
        state (ChatGraphState): State hiện tại.

    Returns:
        bool: `True` khi số lần đã thử chưa tới `MAX_CYPHER_ATTEMPTS`.
    """
    return state.get("attempt_count", 0) < MAX_CYPHER_ATTEMPTS


def should_report_rejection(state: ChatGraphState) -> bool:
    """Một câu Cypher bị từ chối lúc cạn ngân sách có đáng báo lỗi thật cho người dùng không.

    Chỉ đáng, khi KHÔNG lần thử nào trong lượt này từng chạy được. Đã có một lần chạy được
    — dù nó trả 0 dòng — thì đồ thị đã được hỏi thật và đã cho biết nó không có dữ liệu; câu
    Cypher hỏng ở lần sau chỉ nói rằng lần cứu thứ hai thất bại, nó không xoá được sự thật
    đó. Ném `Invalid input 'china' {neo4j_code: SyntaxError}` cho người dùng lúc đó là báo
    SAI NGUYÊN NHÂN, trong khi "không tìm thấy thông tin" lại đúng.

    Hàm này trả `True` khi một trong hai mệnh đề đúng, và cần CẢ HAI:

    1. `attempt_count <= 1` — đây là lần thử đầu của lượt, chưa có lần nào khác chạy.
    2. `last_failure_reason(state)` khác rỗng — lần thử trước cũng bị từ chối.

    Vì sao mệnh đề 2 một mình không đủ: `record_outcome` xoá `failure_reason` ở CẢ HAI
    nhánh, còn `fresh_budget` cũng zero nó, nên "`failure_reason` rỗng" KHÔNG phân biệt được
    "lần trước chạy được" với "chưa có lần nào". Mệnh đề 1 lấp đúng khoảng đó.

    Vì sao vẫn giữ mệnh đề 1 dù nó là mã chết ở cấu hình hiện tại: với
    `MAX_CYPHER_ATTEMPTS = 2`, lần thử đầu luôn còn ngân sách nên mệnh đề 1 không bao giờ
    đồng thời xảy ra với cạn ngân sách — nơi duy nhất gọi hàm này. Nhưng nó làm logic đúng
    với MỌI giá trị của hằng số đó (hạ xuống 1 là hết ngân sách ngay từ lần đầu), và nó tự
    giải thích được: điều kiện viết ra đúng bằng lời phát biểu "chưa lần nào chạy được", chứ
    không phải bằng một hệ quả tình cờ của con số 2.

    Args:
        state (ChatGraphState): State hiện tại.

    Returns:
        bool: `True` thì node ném lại lỗi của database; `False` thì node trả `query_result`
            rỗng để `decide_after_execute` cho `GIVE_UP` và câu trả lời là "không tìm thấy".
    """
    if state.get("attempt_count", 0) <= 1:
        return True
    return last_failure_reason(state) != ""


def decide_after_execute(state: ChatGraphState) -> str:
    """Chọn nhánh sau khi chạy query: trả lời, hay sinh lại Cypher.

    Args:
        state (ChatGraphState): State hiện tại, cần `query_result`.

    Returns:
        str: `RETRY` chỉ khi query rỗng VÀ còn ngân sách thử. Điều kiện thứ hai không thể
            bỏ: mỗi lần thử lại của một câu hỏi thật sự không có đáp án cũng trả 0 dòng,
            nên không có chặn thì vòng lặp chạy tới `recursion_limit` của LangGraph rồi
            NÉM EXCEPTION — người dùng nhận lỗi 500 thay vì câu "không tìm thấy".

            Điều kiện ngân sách đọc qua `has_retry_budget`, không viết lại phép so sánh với
            `MAX_CYPHER_ATTEMPTS`: `execute_cypher_node` cũng phải kiểm đúng ngưỡng đó để
            biết còn được nuốt lỗi từ chối hay phải ném lại. Hai bản sao của cùng một ngưỡng
            là chỗ sẽ lệch nhau, và lúc lệch thì node nuốt một lỗi mà nhánh này lại `GIVE_UP`
            — đúng cái nói dối "không tìm thấy dữ liệu" cho một câu truy vấn hỏng.
    """
    if state["query_result"]:
        return GIVE_UP
    if not has_retry_budget(state):
        return GIVE_UP
    return RETRY
