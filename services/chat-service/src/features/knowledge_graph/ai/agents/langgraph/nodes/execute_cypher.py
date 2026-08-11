"""Node thực thi câu truy vấn chỉ-đọc trên đồ thị."""
from typing import Any, Dict

from src.core.logging import logger
from src.features.knowledge_graph.ai.agents.langgraph.chat_state import ChatGraphState
from src.features.knowledge_graph.ai.agents.langgraph.retry_policy import (
    has_retry_budget,
    record_outcome,
    record_rejection,
)
from src.features.knowledge_graph.domain.exceptions import GraphQueryError
from src.features.knowledge_graph.domain.interfaces.read_only_graph_query import (
    IReadOnlyGraphQuery,
)


async def execute_cypher_node(
    state: ChatGraphState, read_only_service: IReadOnlyGraphQuery
) -> Dict[str, Any]:
    """Node 3: Thực thi câu truy vấn chỉ-đọc.

    Không còn kiểm từ khoá ghi ở đây: `state["cypher_query"]` là một `CypherQuery`, và
    loại đó không thể tồn tại nếu chưa qua bộ lọc.

    Câu Cypher bị Neo4j TỪ CHỐI cũng đi vào vòng thử lại, thay vì làm hỏng cứng cả lượt
    hỏi. Trước đây node để `GraphQueryError` bay lên, nên `decide_after_execute` không bao
    giờ được gọi: `LangGraphChatService.stream_answer` bắt exception và phát `ErrorEvent`,
    người dùng nhận chuỗi lỗi Neo4j thô và KHÔNG có lần thử thứ hai — dù cơ chế thử lại
    đang có sẵn ngay đó. Đo thật trên Neo4j (8 câu hỏi x 5 lần, chạy Cypher thật) cho thấy
    5/40 câu sinh ra không chạy được, tức khoảng 12% lượt hỏi mất trắng câu trả lời. Hai
    hình dạng lỗi quan sát được: thiếu ngoặc quanh node đích (`SyntaxError`), và Cypher hợp
    lệ nhưng sai kiểu (`-[r]-+(m)` là quantified path, biến `r` thành `List<Relationship>`
    nên `type(r)` nổ `Type mismatch`). Prompt đã được sửa và hạ tỉ lệ về 0/40 trên mẫu đó,
    nhưng nguyên nhân đến từ phía model nên có thể quay lại bất cứ lúc nào — đây là bản sửa
    về ĐỘ BỀN, không phải về prompt.

    VÌ SAO NÉM LẠI KHI HẾT NGÂN SÁCH, thay vì trả `query_result` rỗng như nhánh còn ngân
    sách: nếu trả rỗng, `decide_after_execute` cho `GIVE_UP`, rồi `synthesize_answer` nói
    "không tìm thấy thông tin phù hợp" — trong khi sự thật là CÂU TRUY VẤN HỎNG, không phải
    đồ thị thiếu dữ liệu. Nói "không tìm thấy" lúc đó là một lời nói dối nhẹ, và nó che mất
    lỗi thật khỏi người vận hành: log sạch, người dùng nhận một câu trả lời sai về nội dung
    đồ thị, và không ai biết prompt sinh Cypher đang thoái hoá. Ném lại giữ nguyên hành vi
    báo lỗi trung thực cho ca thật sự hỏng, trong khi vẫn thêm được một lần thử cho ca hồi
    phục được.

    Args:
        state (ChatGraphState): State hiện tại, cần `cypher_query`. Trạng thái thử lại được
            đọc qua `retry_policy`, không đọc key thô.
        read_only_service (IReadOnlyGraphQuery): Interface truy vấn chỉ-đọc.

    Raises:
        GraphQueryError: Khi database từ chối câu lệnh VÀ đã hết ngân sách thử lại. Còn
            ngân sách thì lỗi được nuốt và chuyển thành một lần thử lại — xem lý lẽ ở trên.

    Returns:
        Dict[str, Any]: Cập nhật `query_result`, `failed_cypher` và `failure_reason`. Hai
            key sau luôn có mặt, xem `retry_policy.record_outcome` (chạy được: ghi câu nếu
            0 dòng, xoá nếu có dòng; luôn xoá lý do từ chối) và
            `retry_policy.record_rejection` (bị từ chối: ghi cả câu và lý do). Ca bị từ chối
            trả `query_result` rỗng để `decide_after_execute` rẽ sang nhánh thử lại.
    """
    cypher = state["cypher_query"]
    try:
        result = await read_only_service.run_read_query(cypher.text)
    except GraphQueryError as e:
        if not has_retry_budget(state):
            raise
        logger.warning(
            f"[execute_cypher] Neo4j từ chối câu lệnh, chuyển sang thử lại: "
            f"{cypher.text} — lý do: {e}"
        )
        return {"query_result": [], **record_rejection(cypher.text, str(e))}
    return {"query_result": result, **record_outcome(result, cypher.text)}
