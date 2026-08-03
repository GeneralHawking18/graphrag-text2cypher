"""Trạng thái luồng hỏi-đáp Text-to-Cypher đa lượt trong LangGraph."""
from typing import Annotated, Any, Dict, List

from langgraph.graph.message import add_messages
from typing_extensions import TypedDict

from src.features.knowledge_graph.domain.entities.cypher_query import CypherQuery


class ChatGraphState(TypedDict):
    """State cho luồng condense → generate → execute → synthesize.

    Attributes:
        messages (list): Lịch sử hội thoại, gộp qua reducer `add_messages`.
        standalone_question (str): Câu hỏi đã viết lại thành độc lập ngữ cảnh.
        cypher_query (CypherQuery): Câu truy vấn đã qua bộ lọc chỉ-đọc. Là value
            object chứ không phải `str`, nên node phía sau không cần kiểm lại.
        query_result (List[Dict[str, Any]]): Kết quả thô từ database.
        attempt_count (int): Số lần đã sinh Cypher trong LƯỢT HỎI HIỆN TẠI. Đếm số lần
            thử, không đếm số lần thử lại, nên so sánh với `MAX_CYPHER_ATTEMPTS` đọc
            thẳng ra không cần lệch một. `condense_question_node` reset về 0 mỗi lượt —
            bắt buộc, vì checkpointer lưu state xuyên lượt.
        failed_cypher (str): Câu Cypher vừa chạy và trả về 0 dòng, đưa lại cho LLM ở lượt
            thử lại. Rỗng nghĩa là chưa có lần nào thất bại trong lượt này.
    """
    messages: Annotated[list, add_messages]
    standalone_question: str
    cypher_query: CypherQuery
    query_result: List[Dict[str, Any]]
    attempt_count: int
    failed_cypher: str
