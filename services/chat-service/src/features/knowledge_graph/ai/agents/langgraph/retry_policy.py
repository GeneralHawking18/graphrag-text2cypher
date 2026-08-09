"""Chính sách thử lại sinh Cypher: chủ sở hữu duy nhất của `attempt_count` và `failed_cypher`.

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
        Dict[str, Any]: Dict mới mỗi lần gọi (không phải hằng số dùng chung).
    """
    return {"attempt_count": 0, "failed_cypher": ""}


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


def record_outcome(rows: List[Dict[str, Any]], cypher_text: str) -> Dict[str, Any]:
    """Ghi nhận kết quả một lần chạy truy vấn.

    Trả về key `failed_cypher` trong CẢ HAI trường hợp — có dòng thì xoá, không dòng thì
    ghi. Không có nhánh nào bỏ qua key, nên giá trị cũ không có đường sống sót sang lần
    thử sau.

    Args:
        rows (List[Dict[str, Any]]): Kết quả thô từ database.
        cypher_text (str): Câu Cypher vừa chạy.

    Returns:
        Dict[str, Any]: Cập nhật `failed_cypher`.
    """
    return {"failed_cypher": cypher_text if not rows else ""}


def decide_after_execute(state: ChatGraphState) -> str:
    """Chọn nhánh sau khi chạy query: trả lời, hay sinh lại Cypher.

    Args:
        state (ChatGraphState): State hiện tại, cần `query_result`.

    Returns:
        str: `RETRY` chỉ khi query rỗng VÀ còn ngân sách thử. Điều kiện thứ hai không thể
            bỏ: mỗi lần thử lại của một câu hỏi thật sự không có đáp án cũng trả 0 dòng,
            nên không có chặn thì vòng lặp chạy tới `recursion_limit` của LangGraph rồi
            NÉM EXCEPTION — người dùng nhận lỗi 500 thay vì câu "không tìm thấy".
    """
    if state["query_result"]:
        return GIVE_UP
    if state.get("attempt_count", 0) >= MAX_CYPHER_ATTEMPTS:
        return GIVE_UP
    return RETRY
