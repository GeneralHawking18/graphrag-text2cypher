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
    last_failure,
    record_outcome,
)


def test_fresh_budget_zeroes_both_keys():
    assert fresh_budget() == {"attempt_count": 0, "failed_cypher": ""}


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


def test_record_outcome_marks_failure_when_no_rows():
    assert record_outcome([], "MATCH (n:Sai {id: 'X'}) RETURN n") == {
        "failed_cypher": "MATCH (n:Sai {id: 'X'}) RETURN n"
    }


def test_record_outcome_clears_failure_when_rows_present():
    """Xoá, chứ không phải bỏ qua.

    Trước refactor `execute_cypher_node` chỉ GHI `failed_cypher` khi 0 dòng và không bao
    giờ xoá, nên sau một lần thử lại THÀNH CÔNG, state vẫn mang câu sai của lần trước cho
    tới hết lượt. Routing lúc đó chưa sai vì `query_result` có dữ liệu là điều kiện thắng,
    nhưng node nào thêm sau mà đọc `failed_cypher` sẽ đọc phải rác.
    """
    assert record_outcome([{"n": "Kubeflow"}], "MATCH (n) RETURN n") == {"failed_cypher": ""}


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
