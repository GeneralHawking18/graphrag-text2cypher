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
    """
    messages: Annotated[list, add_messages]
    standalone_question: str
    cypher_query: CypherQuery
    query_result: List[Dict[str, Any]]
