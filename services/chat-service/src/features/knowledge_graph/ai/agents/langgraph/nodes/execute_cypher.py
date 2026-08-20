"""Node thực thi câu truy vấn chỉ-đọc trên đồ thị."""
from typing import Any, Dict

from src.core.logging import logger
from src.features.knowledge_graph.ai.agents.langgraph.chat_state import ChatGraphState
from src.features.knowledge_graph.ai.agents.langgraph.retry_policy import (
    MAX_CYPHER_ATTEMPTS,
    has_retry_budget,
    record_outcome,
    record_rejection,
    should_report_rejection,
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
    đang có sẵn ngay đó. Hai hình dạng lỗi quan sát được, mỗi hình dạng từ một lần đo khác
    nhau — chép lại nguồn cho đúng vì đây là bản ghi bằng chứng:

    - Lần đo A/B trên prompt (8 câu hỏi x 5 lần mỗi biến thể, chạy Cypher thật): biến thể
      prompt cũ cho 5/40 câu sinh ra không chạy được, tức khoảng 12% lượt hỏi mất trắng câu
      trả lời. CẢ 5 lỗi đều cùng một hình dạng — mảnh quan hệ `-[r]-` đứng trước một TÊN
      TRẦN không ngoặc (`china`, `o`, `IRELAND`, `Persist`), nên Neo4j trả `SyntaxError`.
      Biến thể prompt mới cho 0/40.
    - Lần đo độ chính xác end-to-end trước đó (3/24 lần sinh không chạy được, cũng khoảng
      12%, cũng luôn hỏng ngay sau `-[r]-`): đây là lần đo ghi được hình dạng thứ hai — một
      Cypher HỢP LỆ về cú pháp nhưng sai kiểu. `-[r]-+(m)` là quantified path, biến `r`
      thành `List<Relationship>` nên `type(r)` nổ `Type mismatch`.

    Prompt đã được sửa và hạ tỉ lệ về 0/40 trên mẫu A/B, nhưng nguyên nhân đến từ phía model
    nên có thể quay lại bất cứ lúc nào — đây là bản sửa về ĐỘ BỀN, không phải về prompt.

    KHI HẾT NGÂN SÁCH CÓ HAI CA KHÁC NHAU, và chúng khác nhau ở SỰ THẬT nào đang được báo,
    không chỉ ở hình thức:

    1. Chưa lần thử nào trong lượt này chạy được (mọi lần đều bị từ chối) → NÉM LẠI. Nếu
       trả rỗng, `decide_after_execute` cho `GIVE_UP`, rồi `synthesize_answer` nói "không
       tìm thấy thông tin phù hợp" — trong khi sự thật là CÂU TRUY VẤN HỎNG, không phải đồ
       thị thiếu dữ liệu. Nói "không tìm thấy" lúc đó là một lời nói dối nhẹ, và nó che mất
       lỗi thật khỏi người vận hành: log sạch, người dùng nhận một câu trả lời sai về nội
       dung đồ thị, và không ai biết prompt sinh Cypher đang thoái hoá.
    2. ĐÃ có một lần thử chạy được — dù nó trả 0 dòng — rồi lần sau mới bị từ chối → trả
       `query_result` rỗng, KHÔNG ném. Lần chạy được đó đã hỏi đồ thị thật và đã cho biết nó
       không có dữ liệu; câu Cypher hỏng ở lần sau chỉ nói rằng lần cứu thứ hai thất bại, nó
       không xoá được sự thật đã đo. Ném ở đây thì người dùng nhận
       `Lỗi truy vấn đồ thị: Invalid input 'china' ...` cho một câu hỏi mà câu trả lời đúng
       là "không tìm thấy" — cũng là báo sai nguyên nhân, chỉ theo chiều ngược lại ca 1.

    Phép phân biệt hai ca nằm ở `retry_policy.should_report_rejection`, không nằm ở đây:
    nó đọc `attempt_count` và `failure_reason`, và node không được lý luận trên tên key
    trạng thái. Cả hai nhánh đều ghi log ở mức warning trước khi rẽ — `Neo4jReadOnlyQueryService`
    đã log ERROR cho từng lần bị từ chối, nhưng ngữ cảnh mức graph (đây là lần thử cuối, và
    ta đang bỏ cuộc theo ca nào) chỉ có ở đây.

    Args:
        state (ChatGraphState): State hiện tại, cần `cypher_query`. Trạng thái thử lại được
            đọc qua `retry_policy`, không đọc key thô.
        read_only_service (IReadOnlyGraphQuery): Interface truy vấn chỉ-đọc.

    Raises:
        GraphQueryError: Khi database từ chối câu lệnh, đã hết ngân sách thử lại, VÀ
            `should_report_rejection` cho `True` — tức ca 1 ở trên. Còn ngân sách thì lỗi
            được nuốt và chuyển thành một lần thử lại; hết ngân sách mà đã từng có lần chạy
            được thì lỗi cũng được nuốt và lượt hỏi kết thúc bằng "không tìm thấy".

    Returns:
        Dict[str, Any]: Có ba hình dạng, ứng với ba đường ra không ném:

            - Chạy được: `query_result` cộng `failed_cypher` và `failure_reason` từ
              `retry_policy.record_outcome` (ghi câu nếu 0 dòng, xoá nếu có dòng; luôn xoá
              lý do từ chối).
            - Bị từ chối, còn ngân sách: `query_result` rỗng — để `decide_after_execute` rẽ
              sang nhánh thử lại — cộng `failed_cypher` và `failure_reason` từ
              `retry_policy.record_rejection`.
            - Bị từ chối, hết ngân sách, ca 2 ở trên: CHỈ `query_result` rỗng. Không ghi
              trạng thái thất bại vì không còn lần thử nào để đọc nó, và lượt sau đã được
              `fresh_budget` zero lại toàn bộ.
    """
    cypher = state["cypher_query"]
    try:
        result = await read_only_service.run_read_query(cypher.text)
    except GraphQueryError as e:
        if not has_retry_budget(state):
            if should_report_rejection(state):
                logger.warning(
                    f"[execute_cypher] Neo4j từ chối câu lệnh ở lần thử cuối (hết ngân "
                    f"sách {MAX_CYPHER_ATTEMPTS} lần) và lượt này chưa có lần nào chạy "
                    f"được — ném lỗi ra ngoài: {cypher.text} — lý do: {e}"
                )
                raise
            logger.warning(
                f"[execute_cypher] Neo4j từ chối câu lệnh ở lần thử cuối (hết ngân sách "
                f"{MAX_CYPHER_ATTEMPTS} lần), nhưng lượt này ĐÃ có lần chạy được và trả 0 "
                f"dòng — trả 0 dòng để trả lời \"không tìm thấy\" một cách trung thực thay "
                f"vì ném lỗi thô: {cypher.text} — lý do: {e}"
            )
            return {"query_result": []}
        logger.warning(
            f"[execute_cypher] Neo4j từ chối câu lệnh, chuyển sang thử lại: "
            f"{cypher.text} — lý do: {e}"
        )
        return {"query_result": [], **record_rejection(cypher.text, str(e))}
    return {"query_result": result, **record_outcome(result, cypher.text)}
