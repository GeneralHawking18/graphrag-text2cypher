import pytest

from src.features.knowledge_graph.ai.agents.langgraph.nodes.execute_cypher import (
    execute_cypher_node,
)
from src.features.knowledge_graph.ai.agents.langgraph.retry_policy import (
    MAX_CYPHER_ATTEMPTS,
)
from src.features.knowledge_graph.domain.entities.cypher_query import CypherQuery
from src.features.knowledge_graph.domain.exceptions import GraphQueryError

# Câu Cypher thật do LLM sinh ra và bị Neo4j từ chối: `-[r]-` không kèm node đích trong
# ngoặc, nên `china` là một tên trần vô nghĩa.
REJECTED_CYPHER = 'MATCH (n {id: "Ray Tune"})-[r]-china RETURN n, type(r), china'
REJECTION_MESSAGE = (
    "Invalid input 'china' {neo4j_code: Neo.ClientError.Statement.SyntaxError}"
)


class FakeReadOnlyService:
    def __init__(self, rows):
        self.rows = rows
        self.received_queries = []

    async def run_read_query(self, query, parameters=None):
        self.received_queries.append(query)
        return self.rows


class RejectingReadOnlyService:
    """Neo4j từ chối câu lệnh — hình dạng lỗi thật, không phải lỗi tưởng tượng."""

    def __init__(self):
        self.received_queries = []

    async def run_read_query(self, query, parameters=None):
        self.received_queries.append(query)
        raise GraphQueryError(REJECTION_MESSAGE)


async def test_execute_cypher_node_passes_through_read_query():
    service = FakeReadOnlyService(rows=[{"n": "Kubeflow"}])
    state = {"cypher_query": CypherQuery(text="MATCH (n) RETURN n")}
    result = await execute_cypher_node(state, read_only_service=service)
    assert result["query_result"] == [{"n": "Kubeflow"}]
    assert service.received_queries == ["MATCH (n) RETURN n"]


async def test_execute_cypher_node_clears_failed_cypher_when_rows_present():
    """Truy vấn thành công phải XOÁ câu thất bại cũ, không phải bỏ qua key.

    Bỏ qua thì sau một lần thử lại thành công, state vẫn mang câu sai của lần trước.
    """
    service = FakeReadOnlyService(rows=[{"n": "Kubeflow"}])
    state = {"cypher_query": CypherQuery(text="MATCH (n) RETURN n")}
    result = await execute_cypher_node(state, read_only_service=service)
    assert result["failed_cypher"] == ""


async def test_execute_cypher_node_records_failed_cypher_when_no_rows():
    service = FakeReadOnlyService(rows=[])
    state = {"cypher_query": CypherQuery(text="MATCH (n:Sai {id: 'X'}) RETURN n")}
    result = await execute_cypher_node(state, read_only_service=service)
    assert result["query_result"] == []
    assert result["failed_cypher"] == "MATCH (n:Sai {id: 'X'}) RETURN n"
    # 0 dòng KHÔNG phải bị từ chối: không có lý do từ chối nào để ghi.
    assert result["failure_reason"] == ""


async def test_execute_cypher_node_feeds_rejected_cypher_into_retry_when_budget_left():
    """Cypher bị Neo4j TỪ CHỐI cũng phải đi vào vòng thử lại, không làm hỏng cả lượt hỏi.

    Trước bản sửa này, node để `GraphQueryError` bay lên: `decide_after_execute` không bao
    giờ được gọi, `LangGraphChatService.stream_answer` bắt exception và phát `ErrorEvent`,
    nên người dùng nhận chuỗi lỗi Neo4j thô và KHÔNG có lần thử thứ hai — dù cơ chế thử
    lại đang có sẵn ngay đó. Đo thật (8 câu hỏi x 5 lần, chạy Cypher thật): 5/40 câu sinh
    ra không chạy được, tức khoảng 12% lượt hỏi mất trắng câu trả lời.

    Còn ngân sách thì nuốt lỗi và trả `query_result` rỗng, để `decide_after_execute` thấy
    0 dòng mà rẽ sang nhánh RETRY. `failure_reason` là thứ nói cho
    `generate_cypher_node` biết đây là lỗi cú pháp/kiểu, không phải "không tìm thấy dữ
    liệu" — hai ca đó cần hai lời khuyên khác nhau.
    """
    service = RejectingReadOnlyService()
    state = {"cypher_query": CypherQuery(text=REJECTED_CYPHER), "attempt_count": 1}

    result = await execute_cypher_node(state, read_only_service=service)

    assert result["query_result"] == []
    assert result["failed_cypher"] == REJECTED_CYPHER
    assert REJECTION_MESSAGE in result["failure_reason"]


async def test_execute_cypher_node_reraises_rejection_when_budget_exhausted():
    """Hết ngân sách thì NÉM LẠI, không được trả rỗng.

    Trả rỗng ở đây thì `decide_after_execute` cho `GIVE_UP`, rồi `synthesize_answer` nói
    "không tìm thấy thông tin phù hợp" — trong khi sự thật là CÂU TRUY VẤN HỎNG, không
    phải đồ thị thiếu dữ liệu. Nói "không tìm thấy" lúc đó là một lời nói dối nhẹ, và nó
    che mất lỗi thật khỏi người vận hành: log sạch, người dùng nhận câu trả lời sai, không
    ai biết prompt sinh Cypher đang thoái hoá.

    Ném lại giữ nguyên hành vi báo lỗi trung thực (`LangGraphChatService` phát
    `ErrorEvent`) cho ca thật sự hỏng, trong khi vẫn thêm được một lần thử — đó là toàn bộ
    điểm khác biệt so với test phía trên.
    """
    service = RejectingReadOnlyService()
    state = {
        "cypher_query": CypherQuery(text=REJECTED_CYPHER),
        "attempt_count": MAX_CYPHER_ATTEMPTS,
    }

    with pytest.raises(GraphQueryError):
        await execute_cypher_node(state, read_only_service=service)
