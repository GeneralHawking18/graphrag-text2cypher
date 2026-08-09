"""Node thực thi câu truy vấn chỉ-đọc trên đồ thị."""
from typing import Any, Dict

from src.features.knowledge_graph.ai.agents.langgraph.chat_state import ChatGraphState
from src.features.knowledge_graph.ai.agents.langgraph.retry_policy import record_outcome
from src.features.knowledge_graph.domain.interfaces.read_only_graph_query import (
    IReadOnlyGraphQuery,
)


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
        Dict[str, Any]: Cập nhật `query_result` và `failed_cypher`. Key thứ hai luôn có
            mặt: ghi câu vừa chạy nếu 0 dòng, xoá về rỗng nếu có dòng. Xem
            `retry_policy.record_outcome`.
    """
    cypher = state["cypher_query"]
    result = await read_only_service.run_read_query(cypher.text)
    return {"query_result": result, **record_outcome(result, cypher.text)}
