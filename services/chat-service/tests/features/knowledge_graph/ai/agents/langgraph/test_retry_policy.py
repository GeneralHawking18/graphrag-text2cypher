"""Chính sách thử lại sinh Cypher — test bằng dict thuần.

Không có `GenericFakeChatModel`, không async, không dựng graph: `retry_policy` cố tình
không biết LangChain, nên test của nó không cần biết. Trước refactor, bốn test rẽ nhánh
phải dựng fake LLM chỉ để chạm tới một phép so sánh số nguyên.
"""
from src.features.knowledge_graph.ai.agents.langgraph.retry_policy import (
    GIVE_UP,
    MAX_CYPHER_ATTEMPTS,
    RETRY,
    attempt_number,
    count_attempt,
    decide_after_execute,
    fresh_budget,
    has_retry_budget,
    last_failure,
    last_failure_reason,
    record_outcome,
    record_rejection,
    should_report_rejection,
)


def test_fresh_budget_zeroes_all_three_keys():
    assert fresh_budget() == {
        "attempt_count": 0,
        "failed_cypher": "",
        "failure_reason": "",
    }


def test_fresh_budget_returns_a_new_dict_each_call():
    """Không được trả về hằng số dùng chung: LangGraph merge dict này vào state.

    Một dict dùng chung giữa các lượt là một đối tượng có thể bị sửa tại chỗ ở nơi khác.
    """
    first = fresh_budget()
    first["attempt_count"] = 99
    assert fresh_budget()["attempt_count"] == 0


def test_attempt_number_is_one_when_state_has_no_count():
    assert attempt_number({}) == 1


def test_attempt_number_is_next_attempt_not_current():
    """Trả về số hiệu lần thử SẮP diễn ra, nên log `lần {n}` đọc thẳng ra không lệch một."""
    assert attempt_number({"attempt_count": 1}) == 2


def test_count_attempt_increments_from_missing_key():
    assert count_attempt({}) == {"attempt_count": 1}


def test_count_attempt_increments_from_existing_value():
    assert count_attempt({"attempt_count": 1}) == {"attempt_count": 2}


def test_last_failure_is_empty_when_key_missing():
    assert last_failure({}) == ""


def test_last_failure_is_empty_when_value_is_none():
    """`.get()` trả `None` nếu key có mặt với giá trị rỗng — node dùng kết quả này làm
    điều kiện chọn prompt, nên nó phải luôn là chuỗi."""
    assert last_failure({"failed_cypher": None}) == ""


def test_last_failure_returns_the_failed_query():
    assert last_failure({"failed_cypher": "MATCH (n) RETURN n"}) == "MATCH (n) RETURN n"


def test_last_failure_reason_is_empty_when_key_missing():
    assert last_failure_reason({}) == ""


def test_last_failure_reason_is_empty_when_value_is_none():
    """Cùng lý do như `last_failure`: node dùng kết quả này làm điều kiện chọn prompt.

    `.get()` trả về `None` khi key có mặt nhưng mang `None`, và `if None` với `if ""` chạy
    giống nhau — cho tới khi ai đó đưa giá trị này vào `variables` của template, lúc đó
    `None` render ra chuỗi "None" trong prompt. Nên hàm phải luôn trả `str`.
    """
    assert last_failure_reason({"failure_reason": None}) == ""


def test_last_failure_reason_returns_the_database_message():
    reason = "Lỗi truy vấn đồ thị: Type mismatch: expected Relationship but was List<Relationship>"
    assert last_failure_reason({"failure_reason": reason}) == reason


def test_record_outcome_marks_failure_when_no_rows():
    """0 dòng ghi `failed_cypher`, nhưng phải XOÁ `failure_reason`.

    "Chạy được mà không có dòng nào" khác hẳn "Neo4j từ chối". Nếu nhánh này bỏ qua
    `failure_reason`, lý do từ chối của lần trước sống sót sang lần này và
    `generate_cypher_node` chọn prompt "câu này không chạy được" cho một câu đã chạy được
    hoàn toàn — lời khuyên sai hoàn toàn với lỗi thật.
    """
    assert record_outcome([], "MATCH (n:Sai {id: 'X'}) RETURN n") == {
        "failed_cypher": "MATCH (n:Sai {id: 'X'}) RETURN n",
        "failure_reason": "",
    }


def test_record_outcome_clears_failure_when_rows_present():
    """Xoá, chứ không phải bỏ qua.

    Trước refactor `execute_cypher_node` chỉ GHI `failed_cypher` khi 0 dòng và không bao
    giờ xoá, nên sau một lần thử lại THÀNH CÔNG, state vẫn mang câu sai của lần trước cho
    tới hết lượt. Routing lúc đó chưa sai vì `query_result` có dữ liệu là điều kiện thắng,
    nhưng node nào thêm sau mà đọc `failed_cypher` sẽ đọc phải rác.

    `failure_reason` chịu đúng kỷ luật đó: có dòng nghĩa là câu vừa rồi chạy được, nên
    không còn lý do từ chối nào để mang theo.
    """
    assert record_outcome([{"n": "Kubeflow"}], "MATCH (n) RETURN n") == {
        "failed_cypher": "",
        "failure_reason": "",
    }


def test_record_rejection_returns_both_the_query_and_the_reason():
    """Neo4j từ chối câu lệnh: ghi cả câu và lý do.

    Khác `record_outcome([], ...)` ở chỗ có `failure_reason` — đó là thứ duy nhất phân
    biệt "câu này không chạy được" với "câu này chạy được nhưng 0 dòng", và hai ca đó cần
    hai lời khuyên khác nhau cho LLM.
    """
    cypher = 'MATCH (n {id: "Ray Tune"})-[r]-china RETURN n, type(r), china'
    reason = "Lỗi truy vấn đồ thị: Invalid input 'china' {neo4j_code: Neo.ClientError.Statement.SyntaxError}"
    assert record_rejection(cypher, reason) == {
        "failed_cypher": cypher,
        "failure_reason": reason,
    }


def test_has_retry_budget_is_true_when_attempt_count_missing():
    """State thiếu `attempt_count` được coi như chưa thử lần nào."""
    assert has_retry_budget({}) is True


def test_has_retry_budget_is_true_on_the_last_allowed_attempt():
    assert has_retry_budget({"attempt_count": MAX_CYPHER_ATTEMPTS - 1}) is True


def test_has_retry_budget_is_false_when_attempts_exhausted():
    assert has_retry_budget({"attempt_count": MAX_CYPHER_ATTEMPTS}) is False


def test_should_report_rejection_on_the_first_attempt_of_the_turn():
    """Lần thử ĐẦU của lượt bị từ chối: chưa lần nào chạy được, nên báo lỗi thật.

    Mệnh đề `attempt_count <= 1` này không bao giờ đồng thời xảy ra với cạn ngân sách khi
    `MAX_CYPHER_ATTEMPTS = 2`, nhưng nó là thứ giữ cho phép phân biệt đúng với MỌI giá trị
    của hằng số đó — xem docstring của `should_report_rejection`.
    """
    assert should_report_rejection({"attempt_count": 1}) is True


def test_should_report_rejection_when_state_has_no_attempt_count():
    """State thiếu `attempt_count` được coi như chưa lần nào chạy — cùng kỷ luật với các hàm khác."""
    assert should_report_rejection({}) is True


def test_should_report_rejection_when_previous_attempt_was_also_rejected():
    """Mọi lần thử đều bị từ chối: không lần nào chạy được, nên phải báo lỗi thật.

    `failure_reason` khác rỗng là dấu vết duy nhất còn lại của một lần bị từ chối trước đó.
    """
    state = {
        "attempt_count": MAX_CYPHER_ATTEMPTS,
        "failure_reason": "Type mismatch: expected Relationship but was List<Relationship>",
    }
    assert should_report_rejection(state) is True


def test_should_not_report_rejection_when_an_earlier_attempt_ran_successfully():
    """Đã có lần chạy được (dù 0 dòng) rồi mới bị từ chối: KHÔNG báo lỗi thô.

    Đây là ca hỗn hợp "0 dòng → bị từ chối". Lần chạy được ở trên đã hỏi đồ thị thật và
    biết nó không có dữ liệu; câu Cypher hỏng ở lần sau chỉ nói rằng lần cứu thứ hai thất
    bại, nó không xoá được sự thật đó. Trả lời "không tìm thấy" ở đây là trung thực, còn
    ném `Invalid input 'china'` cho người dùng thì không.

    `failure_reason` rỗng trong khi `attempt_count` đã hơn 1 chính là hình dạng của ca này:
    `record_outcome` xoá lý do từ chối ở CẢ HAI nhánh, nên "rỗng + đã thử hơn một lần" chỉ
    có thể đến từ một lần thử ĐÃ CHẠY ĐƯỢC.
    """
    state = {"attempt_count": MAX_CYPHER_ATTEMPTS, "failure_reason": ""}
    assert should_report_rejection(state) is False


def test_should_not_report_rejection_when_failure_reason_key_is_absent():
    """Thiếu key cũng là "lần trước không bị từ chối", giống chuỗi rỗng.

    `last_failure_reason` đã chuẩn hoá cả `None` và key vắng mặt về `""`, và hàm này đọc
    qua nó chứ không tự `state.get(...)` — nên hai hình dạng state đó không thể lệch nhau.
    """
    assert should_report_rejection({"attempt_count": MAX_CYPHER_ATTEMPTS}) is False


def test_decide_gives_up_when_rows_present():
    assert decide_after_execute({"query_result": [{"n": "Kubeflow"}], "attempt_count": 1}) == GIVE_UP


def test_decide_retries_when_no_rows_and_budget_left():
    assert decide_after_execute({"query_result": [], "attempt_count": 1}) == RETRY


def test_decide_gives_up_when_attempts_exhausted():
    """Không có chặn này thì câu hỏi thật sự không có đáp án sẽ lặp vô hạn.

    Mỗi lần thử lại đều trả 0 dòng, nên điều kiện quay lại luôn đúng. LangGraph có
    `recursion_limit` mặc định 25 sẽ chặn, nhưng nó NÉM EXCEPTION — người dùng nhận lỗi
    500 thay vì câu "không tìm thấy", tệ hơn cả trước khi thêm vòng thử lại.
    """
    assert decide_after_execute({"query_result": [], "attempt_count": MAX_CYPHER_ATTEMPTS}) == GIVE_UP


def test_decide_retries_when_attempt_count_missing():
    """State thiếu `attempt_count` được coi như chưa thử lần nào, nên vẫn còn ngân sách.

    Vòng lặp vẫn dừng: `count_attempt` tự khởi tạo key từ 0, nên lượt sau `attempt_count`
    có mặt và chặn ngân sách hoạt động bình thường.
    """
    assert decide_after_execute({"query_result": []}) == RETRY


def test_retry_and_give_up_are_not_node_names():
    """Nhãn rẽ nhánh không được là tên node.

    Chính sách thử lại không biết graph có những node nào; `chat_graph` giữ việc ánh xạ.
    Nhờ vậy khi chèn node validate Cypher, đích của nhánh RETRY đổi mà file này không sửa.
    """
    assert {RETRY, GIVE_UP}.isdisjoint({"generate_cypher", "synthesize_answer", "condense_question", "execute_cypher"})
