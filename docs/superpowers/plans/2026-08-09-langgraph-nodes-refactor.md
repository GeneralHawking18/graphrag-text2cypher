# Kế hoạch triển khai refactor package `langgraph`

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tách `chat_nodes.py` (262 dòng) thành package `nodes/` bốn file, và gom chính sách thử lại đang rải ở bốn hàm về một module `retry_policy.py` có chủ sở hữu duy nhất.

**Architecture:** `retry_policy.py` là module hàm thuần, không import LangChain, sở hữu toàn bộ vòng đời của `attempt_count` và `failed_cypher`. Bốn node chuyển thành bốn file trong `nodes/`, mỗi file mang theo prompt và comment lý do của chính nó; node không import lẫn nhau và không chạm key trạng thái thô. `chat_graph.py` giữ nguyên tên và signature `create_chat_graph_agent`, ánh xạ nhãn `RETRY`/`GIVE_UP` sang tên node thật.

**Tech Stack:** Python 3.13, LangGraph, LangChain Core, pytest (`uv run pytest`), pytest-asyncio.

**Spec:** `docs/superpowers/specs/2026-08-09-langgraph-nodes-refactor-design.md`

## Global Constraints

- **Thư mục làm việc:** mọi lệnh chạy từ `services/chat-service/`.
- **Signature đóng băng:** `create_chat_graph_agent(llm, schema_provider, read_only_service, checkpointer=None)` giữ nguyên tên, nguyên vị trí trong `chat_graph.py`, nguyên tham số. Đây là import duy nhất xuyên package (`ai/providers/langgraph_chat_service.py:11`).
- **Không sửa file nào ngoài** `src/features/knowledge_graph/ai/agents/langgraph/` và `tests/features/knowledge_graph/ai/agents/langgraph/`.
- **Comment đi cùng chủ thể:** mọi comment giải thích trong code hiện tại phải được dời **nguyên văn** sang file chứa thứ nó nói về. Chúng ghi lại lỗi thật quan sát trên Neo4j (Ray Serve sai label, `SUPPORTS` vs `SERVES`, chiều `DEVELOPED_BY`, `count(...) > 0` trả một dòng `false`, bẫy escape `{{ }}`, `id=response.id` chống stream trùng). Không tóm tắt lại, không viết gọn.
- **Prompt là hằng số Python trong file node dùng nó.** Không tạo `prompts.py` chung, không dùng YAML/text.
- **Ngôn ngữ:** docstring và comment viết tiếng Việt, đủ dấu, theo đúng phong cách file hiện tại.
- **27 test hiện có phải xanh sau mỗi task.** 22 test chỉ đổi import/vị trí; đúng 5 test đổi assertion, và chỉ ở Task 2.
- **Mỗi task kết thúc bằng một commit chạy xanh.** Không `git add -A`, không `git commit -a` — cây làm việc có thay đổi chưa liên quan ở `services/ingest-service/`. Luôn liệt kê đường dẫn tường minh.

---

## Cấu trúc file đích

**Source** (`src/features/knowledge_graph/ai/agents/langgraph/`):

| File | Trách nhiệm | Task |
|---|---|---|
| `retry_policy.py` | **Mới.** Chủ sở hữu duy nhất của chính sách thử lại | 1 |
| `chat_graph.py` | Dựng graph, ánh xạ nhãn rẽ nhánh sang tên node | 2, 3–6 |
| `chat_state.py` | Không đổi | — |
| `nodes/__init__.py` | **Mới.** Mặt tiền re-export bốn hàm node | 3 |
| `nodes/condense_question.py` | **Mới.** `CONDENSE_SYSTEM_PROMPT` + node | 3 |
| `nodes/execute_cypher.py` | **Mới.** node thực thi | 4 |
| `nodes/synthesize_answer.py` | **Mới.** `SYNTHESIZE_SYSTEM_PROMPT` + node | 5 |
| `nodes/generate_cypher.py` | **Mới.** 3 prompt + `_extract_cypher` + node | 6 |
| `chat_nodes.py` | Teo dần, **xoá ở Task 6** | 2–6 |

**Test** (`tests/features/knowledge_graph/ai/agents/langgraph/`):

| File | Nội dung | Task |
|---|---|---|
| `test_retry_policy.py` | **Mới.** Test dict thuần cho chính sách | 1, 2 |
| `nodes/__init__.py`, `nodes/conftest.py` | **Mới.** Fixture `list_shaped` dùng chung | 3 |
| `nodes/test_condense_question.py` | **Mới.** 5 test | 3 |
| `nodes/test_execute_cypher.py` | **Mới.** 3 test | 4 |
| `nodes/test_synthesize_answer.py` | **Mới.** 2 test | 5 |
| `nodes/test_generate_cypher.py` | **Mới.** 8 test | 6 |
| `test_chat_nodes.py` | Teo dần, **xoá ở Task 6** | 2–6 |
| `test_chat_graph.py` | Không đổi | — |
| `test_langgraph_invariants.py` | **Mới.** Test bất biến grep | 7 |

**Về `conftest.py`:** helper `_list_shaped` hiện dùng bởi ba test sẽ nằm ở ba file khác nhau. Đưa nó thành fixture pytest trong `nodes/conftest.py` để pytest tự inject — không file test nào phải import từ file test khác. Đây là chi tiết plan bổ sung cho spec, không mâu thuẫn với spec.

---

## Task 0: Xác lập baseline xanh

**Files:** không sửa file nào.

**Interfaces:**
- Consumes: không
- Produces: xác nhận suite xanh trước khi sửa dòng đầu tiên

- [ ] **Step 1: Chạy suite của thư mục langgraph**

```bash
uv run pytest tests/features/knowledge_graph/ai/agents/langgraph -q
```

Expected: `27 passed`. Nếu không phải 27, **dừng lại** và báo cáo — plan này giả định con số đó, mọi tiêu chí "không mất test nào" đều đo theo nó.

- [ ] **Step 2: Chạy toàn bộ suite của service**

```bash
uv run pytest -q
```

Expected: xanh. Ghi lại tổng số test để so ở Task 7. Nếu có test đỏ **từ trước**, ghi lại tên chúng và báo cáo trước khi đi tiếp — nếu không, cuối refactor sẽ không phân biệt được đỏ cũ với đỏ do mình gây ra.

- [ ] **Step 3: Ghi lại SHA khởi điểm**

```bash
git rev-parse HEAD
```

Chép giá trị trả về vào đây, thay `<baseline-sha>`: `___________`

Task 7 dùng SHA này để kiểm tra phạm vi. **Không dùng `main...HEAD`**: nhánh `fix/cypher-generation-quality` đã có sẵn commit chạm `services/chat-service` từ trước refactor này (`a0bb1b3 fix(chat): Cypher sinh theo kiểu hỏi...`), nên so với `main` sẽ trộn công việc cũ vào và báo động giả.

---

## Task 1: Tạo `retry_policy.py`

Module mới, chưa ai gọi. Kết thúc task này suite vẫn 27 xanh cộng thêm test mới.

**Files:**
- Create: `src/features/knowledge_graph/ai/agents/langgraph/retry_policy.py`
- Test: `tests/features/knowledge_graph/ai/agents/langgraph/test_retry_policy.py`

**Interfaces:**
- Consumes: `ChatGraphState` từ `chat_state.py` (chỉ để type hint)
- Produces: `MAX_CYPHER_ATTEMPTS: int`, `RETRY: str`, `GIVE_UP: str`, `fresh_budget() -> Dict[str, Any]`, `attempt_number(state) -> int`, `count_attempt(state) -> Dict[str, Any]`, `last_failure(state) -> str`, `record_outcome(rows, cypher_text) -> Dict[str, Any]`, `decide_after_execute(state) -> str`

- [ ] **Step 1: Viết test thất bại**

Tạo `tests/features/knowledge_graph/ai/agents/langgraph/test_retry_policy.py`:

```python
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


def test_decide_gives_up_when_attempt_count_missing():
    """State thiếu `attempt_count` không được rơi vào vòng lặp."""
    assert decide_after_execute({"query_result": [{"n": 1}]}) == GIVE_UP


def test_retry_and_give_up_are_not_node_names():
    """Nhãn rẽ nhánh không được là tên node.

    Chính sách thử lại không biết graph có những node nào; `chat_graph` giữ việc ánh xạ.
    Nhờ vậy khi chèn node validate Cypher, đích của nhánh RETRY đổi mà file này không sửa.
    """
    assert {RETRY, GIVE_UP}.isdisjoint({"generate_cypher", "synthesize_answer", "condense_question", "execute_cypher"})
```

- [ ] **Step 2: Chạy test để xác nhận đỏ**

```bash
uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/test_retry_policy.py -q
```

Expected: FAIL — `ModuleNotFoundError: No module named '...langgraph.retry_policy'`

- [ ] **Step 3: Viết `retry_policy.py`**

Tạo `src/features/knowledge_graph/ai/agents/langgraph/retry_policy.py`:

```python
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
```

- [ ] **Step 4: Chạy test để xác nhận xanh**

```bash
uv run pytest tests/features/knowledge_graph/ai/agents/langgraph -q
```

Expected: `43 passed` (27 cũ + 16 mới). Test cũ chưa đụng tới vì chưa ai gọi module mới.

- [ ] **Step 5: Commit**

```bash
git add src/features/knowledge_graph/ai/agents/langgraph/retry_policy.py \
        tests/features/knowledge_graph/ai/agents/langgraph/test_retry_policy.py
git commit -m "feat(chat): gom chính sách thử lại Cypher vào retry_policy"
```

---

## Task 2: Đấu dây `retry_policy` vào node và graph

Task duy nhất đổi hành vi, và task duy nhất đổi assertion của test cũ — đúng 5 test.

**Files:**
- Modify: `src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py`
- Modify: `src/features/knowledge_graph/ai/agents/langgraph/chat_graph.py:7-13,61-65`
- Modify: `tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py`

**Interfaces:**
- Consumes: toàn bộ API của `retry_policy` từ Task 1
- Produces: `chat_nodes.py` không còn `_FRESH_RETRY_BUDGET`, `MAX_CYPHER_ATTEMPTS`, `route_after_execute`

- [ ] **Step 1: Sửa 5 test cũ sang API mới**

Trong `tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py`:

Đổi khối import (dòng 4–12) — bỏ `MAX_CYPHER_ATTEMPTS` và `route_after_execute` khỏi import từ `chat_nodes`, thêm import từ `retry_policy`:

```python
from src.features.knowledge_graph.ai.agents.langgraph.chat_nodes import (
    CYPHER_RETRY_HUMAN_PROMPT,
    CYPHER_SYSTEM_PROMPT,
    condense_question_node, generate_cypher_node, _extract_cypher, execute_cypher_node,
    synthesize_answer_node,
)
from src.features.knowledge_graph.ai.agents.langgraph.retry_policy import (
    GIVE_UP,
    MAX_CYPHER_ATTEMPTS,
    RETRY,
    decide_after_execute,
)
```

Thay bốn test rẽ nhánh (dòng 213–236) — **giữ nguyên từng chữ docstring**, chỉ đổi tên hàm và giá trị so sánh:

```python
def test_route_goes_to_synthesize_when_rows_present():
    state = {"query_result": [{"n": "Kubeflow"}], "attempt_count": 1}
    assert decide_after_execute(state) == GIVE_UP


def test_route_retries_when_no_rows_and_budget_left():
    state = {"query_result": [], "attempt_count": 1}
    assert decide_after_execute(state) == RETRY


def test_route_gives_up_when_attempts_exhausted():
    """Không có chặn này thì câu hỏi thật sự không có đáp án sẽ lặp vô hạn.

    Mỗi lần thử lại đều trả 0 dòng, nên điều kiện quay lại luôn đúng. LangGraph có
    `recursion_limit` mặc định 25 sẽ chặn, nhưng nó NÉM EXCEPTION — người dùng nhận lỗi
    500 thay vì câu "không tìm thấy", tệ hơn cả trước khi thêm vòng thử lại.
    """
    state = {"query_result": [], "attempt_count": MAX_CYPHER_ATTEMPTS}
    assert decide_after_execute(state) == GIVE_UP


def test_route_gives_up_when_attempt_count_missing():
    """State thiếu `attempt_count` không được rơi vào vòng lặp."""
    assert decide_after_execute({"query_result": [{"n": 1}]}) == GIVE_UP
```

Thay test thứ năm (dòng 195–199) — đổi cả tên hàm cho khớp điều nó khẳng định:

```python
async def test_execute_cypher_node_clears_failed_cypher_when_rows_present():
    """Truy vấn thành công phải XOÁ câu thất bại cũ, không phải bỏ qua key.

    Bỏ qua thì sau một lần thử lại thành công, state vẫn mang câu sai của lần trước.
    """
    service = FakeReadOnlyService(rows=[{"n": "Kubeflow"}])
    state = {"cypher_query": CypherQuery(text="MATCH (n) RETURN n")}
    result = await execute_cypher_node(state, read_only_service=service)
    assert result["failed_cypher"] == ""
```

- [ ] **Step 2: Chạy test để xác nhận đỏ**

```bash
uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py -q
```

Expected: FAIL — `ImportError: cannot import name 'decide_after_execute'` ở tầng import, hoặc sau khi import qua thì 5 test đỏ. Đây là đỏ **có chủ ý**; đỏ ở test khác nghĩa là bước 1 sửa nhầm chỗ.

- [ ] **Step 3: Sửa `chat_nodes.py` gọi sang `retry_policy`**

Thêm import (sau khối import hiện có):

```python
from src.features.knowledge_graph.ai.agents.langgraph.retry_policy import (
    attempt_number,
    count_attempt,
    fresh_budget,
    last_failure,
    record_outcome,
)
```

**Xoá** khỏi `chat_nodes.py`: khối `_FRESH_RETRY_BUDGET` kèm comment của nó (dòng 62–66), hằng `MAX_CYPHER_ATTEMPTS` kèm comment (dòng 69–70), và toàn bộ hàm `route_after_execute` (dòng 209–229). Comment của `_FRESH_RETRY_BUDGET` đã được chép vào docstring `fresh_budget` ở Task 1; comment của `route_after_execute` đã vào docstring `decide_after_execute`. Kiểm tra lại hai chỗ đó trước khi xoá — không được để rơi.

Trong `condense_question_node`, hai lệnh `return` (dòng 49 và 59) đổi `**_FRESH_RETRY_BUDGET` thành `**fresh_budget()`:

```python
    if len(messages) <= 1:
        return {"standalone_question": current_question, **fresh_budget()}
```

```python
    logger.info(f"[condense_question] '{current_question}' -> '{result.text}'")
    return {"standalone_question": result.text, **fresh_budget()}
```

Trong `generate_cypher_node`, đổi ba chỗ:

```python
    schema = await schema_provider.get_schema()
    failed_cypher = last_failure(state)
```

```python
    chain = prompt | llm.with_config(tags=[TAG_NOSTREAM])
    result = await chain.ainvoke(variables)
    cypher = CypherQuery(text=_extract_cypher(result.text))
    logger.info(f"[generate_cypher] lần {attempt_number(state)}: {cypher.text}")
    return {"cypher_query": cypher, **count_attempt(state)}
```

Trong `execute_cypher_node`, thay thân hàm sau lời gọi query:

```python
    cypher = state["cypher_query"]
    result = await read_only_service.run_read_query(cypher.text)
    return {"query_result": result, **record_outcome(result, cypher.text)}
```

Cập nhật đoạn `Returns:` trong docstring `execute_cypher_node` cho khớp — nó đang mô tả hành vi cũ ("kèm `failed_cypher` khi không có dòng nào"):

```
        Dict[str, Any]: Cập nhật `query_result` và `failed_cypher`. Key thứ hai luôn có
            mặt: ghi câu vừa chạy nếu 0 dòng, xoá về rỗng nếu có dòng.
```

- [ ] **Step 4: Sửa `chat_graph.py` ánh xạ nhãn sang tên node**

Đổi khối import node (dòng 7–13) — bỏ `route_after_execute`:

```python
from src.features.knowledge_graph.ai.agents.langgraph.chat_nodes import (
    condense_question_node,
    execute_cypher_node,
    generate_cypher_node,
    synthesize_answer_node,
)
from src.features.knowledge_graph.ai.agents.langgraph.retry_policy import (
    GIVE_UP,
    RETRY,
    decide_after_execute,
)
```

Đổi `add_conditional_edges` (dòng 61–65), giữ nguyên comment ở dòng 58–60 và bổ sung một câu về việc ánh xạ:

```python
    # Không phải cạnh thẳng: query trả 0 dòng thì quay lại sinh Cypher một lần nữa, kèm
    # câu đã thất bại làm phản hồi. Rẽ nhánh có điều kiện như thế này là lý do dùng
    # StateGraph — luồng thẳng bốn node thì một chain thường cũng làm được.
    #
    # `decide_after_execute` trả về NHÃN, không phải tên node; ánh xạ nhãn sang node thật
    # nằm ở đây. Nhờ vậy chèn thêm node vào nhánh thử lại không phải sửa `retry_policy`.
    workflow.add_conditional_edges(
        "execute_cypher",
        decide_after_execute,
        {RETRY: "generate_cypher", GIVE_UP: "synthesize_answer"},
    )
```

- [ ] **Step 5: Chạy test để xác nhận xanh**

```bash
uv run pytest tests/features/knowledge_graph/ai/agents/langgraph -q
```

Expected: `43 passed`.

- [ ] **Step 6: Chạy test integration — bằng chứng signature không đổi**

```bash
uv run pytest tests/integration/test_langgraph_chat_service.py tests/test_app_boot.py -q
```

Expected: xanh, và **không sửa một dòng nào** trong hai file đó. Đây là chỗ chứng minh `create_chat_graph_agent` thật sự giữ nguyên hợp đồng công khai.

- [ ] **Step 7: Commit**

```bash
git add src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py \
        src/features/knowledge_graph/ai/agents/langgraph/chat_graph.py \
        tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py
git commit -m "refactor(chat): node và graph gọi retry_policy, router trả nhãn thay tên node"
```

---

## Task 3: Tạo package `nodes/`, dời `condense_question`

**Files:**
- Create: `src/features/knowledge_graph/ai/agents/langgraph/nodes/__init__.py`
- Create: `src/features/knowledge_graph/ai/agents/langgraph/nodes/condense_question.py`
- Create: `tests/features/knowledge_graph/ai/agents/langgraph/nodes/__init__.py`
- Create: `tests/features/knowledge_graph/ai/agents/langgraph/nodes/conftest.py`
- Create: `tests/features/knowledge_graph/ai/agents/langgraph/nodes/test_condense_question.py`
- Modify: `src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py` (xoá phần đã dời)
- Modify: `src/features/knowledge_graph/ai/agents/langgraph/chat_graph.py` (đổi nguồn import)
- Modify: `tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py` (xoá test đã dời)

**Interfaces:**
- Consumes: `fresh_budget` từ `retry_policy`
- Produces: `nodes.condense_question_node`, `nodes.condense_question.CONDENSE_SYSTEM_PROMPT`, fixture pytest `list_shaped`

- [ ] **Step 1: Tạo file node**

Tạo `src/features/knowledge_graph/ai/agents/langgraph/nodes/condense_question.py` — chép **nguyên văn** `CONDENSE_SYSTEM_PROMPT` (dòng 27–31) và `condense_question_node` (dòng 34–59, đã sửa ở Task 2) từ `chat_nodes.py`:

```python
"""Node viết lại câu hỏi hiện tại thành câu hỏi độc lập ngữ cảnh."""
from typing import Any, Dict

from langchain_core.language_models import BaseChatModel
from langchain_core.prompts import ChatPromptTemplate
from langgraph.constants import TAG_NOSTREAM

from src.core.logging import logger
from src.features.knowledge_graph.ai.agents.langgraph.chat_state import ChatGraphState
from src.features.knowledge_graph.ai.agents.langgraph.retry_policy import fresh_budget

CONDENSE_SYSTEM_PROMPT = (
    "Bạn viết lại câu hỏi hiện tại của người dùng thành một câu hỏi độc lập, đầy đủ ngữ cảnh, "
    "không phụ thuộc vào lịch sử hội thoại phía trên. Nếu câu hỏi hiện tại đã rõ ràng và không "
    "cần ngữ cảnh, trả về nguyên văn câu hỏi đó. Chỉ trả về câu hỏi, không giải thích thêm."
)


async def condense_question_node(state: ChatGraphState, llm: BaseChatModel) -> Dict[str, Any]:
    """Node 1: Viết lại câu hỏi hiện tại thành câu hỏi độc lập.

    Đây là node đầu của mỗi lượt, nên cũng là chỗ reset ngân sách thử lại — xem
    `retry_policy.fresh_budget` để biết vì sao việc reset là bắt buộc.

    Args:
        state (ChatGraphState): State hiện tại, cần `messages`.
        llm (BaseChatModel): Model dùng để viết lại. Gắn `TAG_NOSTREAM` để output của
            bước này không bị stream ra client — chỉ node cuối được stream.

    Returns:
        Dict[str, Any]: Cập nhật `standalone_question` và ngân sách thử lại mới.
    """
    messages = state["messages"]
    current_question = messages[-1].text

    if len(messages) <= 1:
        return {"standalone_question": current_question, **fresh_budget()}

    history_text = "\n".join(f"{m.type}: {m.text}" for m in messages[:-1])
    prompt = ChatPromptTemplate.from_messages([
        ("system", CONDENSE_SYSTEM_PROMPT),
        ("human", "Lịch sử hội thoại:\n{history}\n\nCâu hỏi hiện tại: {question}"),
    ])
    chain = prompt | llm.with_config(tags=[TAG_NOSTREAM])
    result = await chain.ainvoke({"history": history_text, "question": current_question})
    logger.info(f"[condense_question] '{current_question}' -> '{result.text}'")
    return {"standalone_question": result.text, **fresh_budget()}
```

- [ ] **Step 2: Tạo mặt tiền `nodes/__init__.py`**

```python
"""Các node của LangGraph workflow hỏi-đáp Text-to-Cypher.

Mọi dependency đi qua interface ở `domain/interfaces/`. Layer này được phép biết
LangChain (`BaseChatModel` là abstract base của LangChain, và layer AI vốn thuộc về
LangChain), nhưng không được phép biết DB client — schema đến từ `IGraphSchemaProvider`,
không từ `Neo4jGraph`.

Node không import lẫn nhau: mỗi node chỉ phụ thuộc state và các interface được tiêm vào.
Trạng thái thử lại thuộc về `retry_policy`, không node nào chạm key thô của nó.

Package này là mặt tiền duy nhất `chat_graph` được import — đổi tên file bên trong không
đụng tới `chat_graph`.
"""
from src.features.knowledge_graph.ai.agents.langgraph.nodes.condense_question import (
    condense_question_node,
)

__all__ = ["condense_question_node"]
```

- [ ] **Step 3: Xoá phần đã dời khỏi `chat_nodes.py`, đổi import ở `chat_graph.py`**

Xoá khỏi `chat_nodes.py`: `CONDENSE_SYSTEM_PROMPT` và `condense_question_node`. Sau khi xoá, `fresh_budget` không còn ai dùng trong file đó — bỏ nó khỏi khối import `retry_policy` ở đầu file.

Trong `chat_graph.py`, tách `condense_question_node` sang nguồn mới:

```python
from src.features.knowledge_graph.ai.agents.langgraph.chat_nodes import (
    execute_cypher_node,
    generate_cypher_node,
    synthesize_answer_node,
)
from src.features.knowledge_graph.ai.agents.langgraph.nodes import condense_question_node
```

- [ ] **Step 4: Tạo package test và conftest**

Tạo `tests/features/knowledge_graph/ai/agents/langgraph/nodes/__init__.py` (file rỗng).

Tạo `tests/features/knowledge_graph/ai/agents/langgraph/nodes/conftest.py`:

```python
"""Fixture dùng chung cho test các node.

Regression: real Gemini responses (`google_genai:gemini-*`) come back with LIST-shaped
`.content` (content blocks, e.g. `[{"type": "text", "text": "...", ...}]`), not a plain
string. Every node must flatten via `.text`, not read `.content` directly, or it silently
produces lists where strings are expected (broken regex matches, broken history text,
list-typed payloads sent to clients). Tests using this fixture pass plain `AIMessage`s
(not chunks) with list content, so they fail loudly if a node regresses to `.content`.
"""
import pytest


@pytest.fixture
def list_shaped():
    """Trả về hàm dựng `.content` dạng list content-block như Gemini thật trả về."""
    def _make(text: str) -> list:
        return [{"type": "text", "text": text, "extras": {}}]

    return _make
```

- [ ] **Step 5: Dời 5 test sang file mới**

Tạo `tests/features/knowledge_graph/ai/agents/langgraph/nodes/test_condense_question.py` — chép nguyên văn 5 test, chỉ đổi cách lấy `_list_shaped` thành fixture:

```python
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage

from src.features.knowledge_graph.ai.agents.langgraph.nodes.condense_question import (
    condense_question_node,
)
from src.features.knowledge_graph.ai.agents.langgraph.retry_policy import MAX_CYPHER_ATTEMPTS


async def test_condense_question_skips_llm_when_no_history():
    state = {"messages": [HumanMessage(content="Kubeflow là gì?")]}
    result = await condense_question_node(state, llm=None)
    assert result["standalone_question"] == "Kubeflow là gì?"


# --- Ngân sách thử lại phải được reset mỗi lượt hỏi.
# `attempt_count` và `failed_cypher` nằm trong state, và state được checkpointer lưu
# XUYÊN LƯỢT. Không reset thì lượt 2 khởi động với `attempt_count` đã bằng
# MAX_CYPHER_ATTEMPTS từ lượt 1, nên vòng thử lại chết im lặng kể từ lượt thứ hai —
# đúng loại bug mà test một lượt không bao giờ phát hiện được.


async def test_condense_question_resets_retry_budget_when_no_history():
    state = {"messages": [HumanMessage(content="Kubeflow là gì?")]}
    result = await condense_question_node(state, llm=None)
    assert result["attempt_count"] == 0
    assert result["failed_cypher"] == ""


async def test_condense_question_resets_retry_budget_on_followup_turn():
    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content="Kubeflow chạy trên nền tảng nào?"),
    ]))
    state = {
        "messages": [
            HumanMessage(content="Kubeflow là gì?"),
            AIMessage(content="Kubeflow là 1 nền tảng MLOps trên Kubernetes."),
            HumanMessage(content="còn cái đó thì sao?"),
        ],
        "attempt_count": MAX_CYPHER_ATTEMPTS,
        "failed_cypher": "MATCH (n:Sai {id: 'X'}) RETURN n",
    }
    result = await condense_question_node(state, llm=llm)
    assert result["attempt_count"] == 0
    assert result["failed_cypher"] == ""


async def test_condense_question_rewrites_followup_with_history():
    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content="Kubeflow chạy trên nền tảng nào?"),
    ]))
    state = {
        "messages": [
            HumanMessage(content="Kubeflow là gì?"),
            AIMessage(content="Kubeflow là 1 nền tảng MLOps trên Kubernetes."),
            HumanMessage(content="còn cái đó thì sao?"),
        ]
    }
    result = await condense_question_node(state, llm=llm)
    assert result["standalone_question"] == "Kubeflow chạy trên nền tảng nào?"


async def test_condense_question_flattens_list_shaped_content(list_shaped):
    llm = GenericFakeChatModel(messages=iter([
        AIMessage(content=list_shaped("Kubeflow chạy trên nền tảng nào?"), id="condense-1"),
    ]))
    state = {
        "messages": [
            HumanMessage(content="Kubeflow là gì?"),
            AIMessage(content="Kubeflow là 1 nền tảng MLOps trên Kubernetes."),
            HumanMessage(content="còn cái đó thì sao?"),
        ]
    }
    result = await condense_question_node(state, llm=llm)
    assert result["standalone_question"] == "Kubeflow chạy trên nền tảng nào?"
    assert isinstance(result["standalone_question"], str)
```

Xoá 5 test tương ứng khỏi `test_chat_nodes.py` (4 test `condense_question*` ở dòng 15–65 và `test_condense_question_flattens_list_shaped_content` ở dòng 266–279), cùng khối comment dòng 21–25 (đã chép sang file mới). Bỏ `condense_question_node` khỏi khối import của file cũ.

- [ ] **Step 6: Chạy test**

```bash
uv run pytest tests/features/knowledge_graph/ai/agents/langgraph -q
```

Expected: `43 passed` — tổng không đổi, chỉ đổi chỗ. Con số khác 44 nghĩa là làm rơi hoặc nhân đôi test.

- [ ] **Step 7: Commit**

```bash
git add src/features/knowledge_graph/ai/agents/langgraph/nodes/ \
        src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py \
        src/features/knowledge_graph/ai/agents/langgraph/chat_graph.py \
        tests/features/knowledge_graph/ai/agents/langgraph/nodes/ \
        tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py
git commit -m "refactor(chat): tách node condense_question sang package nodes"
```

---

## Task 4: Dời `execute_cypher`

**Files:**
- Create: `src/features/knowledge_graph/ai/agents/langgraph/nodes/execute_cypher.py`
- Create: `tests/features/knowledge_graph/ai/agents/langgraph/nodes/test_execute_cypher.py`
- Modify: `nodes/__init__.py`, `chat_nodes.py`, `chat_graph.py`, `test_chat_nodes.py`

**Interfaces:**
- Consumes: `record_outcome` từ `retry_policy`, `IReadOnlyGraphQuery` từ domain
- Produces: `nodes.execute_cypher_node`

- [ ] **Step 1: Tạo file node**

Tạo `src/features/knowledge_graph/ai/agents/langgraph/nodes/execute_cypher.py`:

```python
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
```

- [ ] **Step 2: Cập nhật mặt tiền `nodes/__init__.py`**

```python
from src.features.knowledge_graph.ai.agents.langgraph.nodes.condense_question import (
    condense_question_node,
)
from src.features.knowledge_graph.ai.agents.langgraph.nodes.execute_cypher import (
    execute_cypher_node,
)

__all__ = ["condense_question_node", "execute_cypher_node"]
```

(Giữ nguyên docstring module đã viết ở Task 3.)

- [ ] **Step 3: Xoá khỏi `chat_nodes.py`, đổi import ở `chat_graph.py`**

Xoá `execute_cypher_node` khỏi `chat_nodes.py`, và bỏ `record_outcome` cùng import `IReadOnlyGraphQuery` khỏi đầu file đó (không còn ai dùng).

Trong `chat_graph.py`:

```python
from src.features.knowledge_graph.ai.agents.langgraph.chat_nodes import (
    generate_cypher_node,
    synthesize_answer_node,
)
from src.features.knowledge_graph.ai.agents.langgraph.nodes import (
    condense_question_node,
    execute_cypher_node,
)
```

- [ ] **Step 4: Dời 3 test**

Tạo `tests/features/knowledge_graph/ai/agents/langgraph/nodes/test_execute_cypher.py`:

```python
from src.features.knowledge_graph.ai.agents.langgraph.nodes.execute_cypher import (
    execute_cypher_node,
)
from src.features.knowledge_graph.domain.entities.cypher_query import CypherQuery


class FakeReadOnlyService:
    def __init__(self, rows):
        self.rows = rows
        self.received_queries = []

    async def run_read_query(self, query, parameters=None):
        self.received_queries.append(query)
        return self.rows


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
```

Xoá 3 test đó và class `FakeReadOnlyService` khỏi `test_chat_nodes.py`, bỏ `execute_cypher_node` khỏi import.

- [ ] **Step 5: Chạy test**

```bash
uv run pytest tests/features/knowledge_graph/ai/agents/langgraph -q
```

Expected: `43 passed`.

- [ ] **Step 6: Commit**

```bash
git add src/features/knowledge_graph/ai/agents/langgraph/nodes/ \
        src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py \
        src/features/knowledge_graph/ai/agents/langgraph/chat_graph.py \
        tests/features/knowledge_graph/ai/agents/langgraph/nodes/ \
        tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py
git commit -m "refactor(chat): tách node execute_cypher sang package nodes"
```

---

## Task 5: Dời `synthesize_answer`

**Files:**
- Create: `src/features/knowledge_graph/ai/agents/langgraph/nodes/synthesize_answer.py`
- Create: `tests/features/knowledge_graph/ai/agents/langgraph/nodes/test_synthesize_answer.py`
- Modify: `nodes/__init__.py`, `chat_nodes.py`, `chat_graph.py`, `test_chat_nodes.py`

**Interfaces:**
- Consumes: không dùng `retry_policy`
- Produces: `nodes.synthesize_answer_node`, `nodes.synthesize_answer.SYNTHESIZE_SYSTEM_PROMPT`

- [ ] **Step 1: Tạo file node**

Tạo `src/features/knowledge_graph/ai/agents/langgraph/nodes/synthesize_answer.py` — chép nguyên văn prompt (dòng 232–238) và node (dòng 241–262):

```python
"""Node tổng hợp câu trả lời tự nhiên từ kết quả truy vấn."""
import json
from typing import Any, Dict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.prompts import ChatPromptTemplate

from src.features.knowledge_graph.ai.agents.langgraph.chat_state import ChatGraphState

SYNTHESIZE_SYSTEM_PROMPT = (
    "Bạn trả lời câu hỏi của người dùng bằng tiếng Việt, CHỈ dựa trên kết quả truy vấn Cypher dưới "
    "đây. Nếu kết quả rỗng, trả lời rằng không tìm thấy thông tin phù hợp trong Knowledge Graph.\n"
    "TUYỆT ĐỐI KHÔNG biến việc thiếu dữ liệu thành một khẳng định phủ định. \"Không tìm thấy dữ "
    "liệu\" khác \"câu trả lời là không\": cái đầu là thú nhận không biết, cái sau là một khẳng "
    "định về thực tế. Chỉ khẳng định phủ định khi kết quả truy vấn nói rõ điều đó."
)


async def synthesize_answer_node(state: ChatGraphState, llm: BaseChatModel) -> Dict[str, Any]:
    """Node 4: Tổng hợp câu trả lời tự nhiên. Node DUY NHẤT được stream ra client.

    Args:
        state (ChatGraphState): Cần `standalone_question` và `query_result`.
        llm (BaseChatModel): Model sinh câu trả lời.

    Returns:
        Dict[str, Any]: Cập nhật `messages` với một `AIMessage`. Giữ nguyên `id` của
            response vì LangGraph dùng nó để chống stream trùng — mất id thì client
            nhận cả câu trả lời hai lần.
    """
    prompt = ChatPromptTemplate.from_messages([
        ("system", SYNTHESIZE_SYSTEM_PROMPT),
        ("human", "Câu hỏi: {question}\n\nKết quả truy vấn (JSON): {result}"),
    ])
    chain = prompt | llm
    response = await chain.ainvoke({
        "question": state["standalone_question"],
        "result": json.dumps(state["query_result"], ensure_ascii=False),
    })
    return {"messages": [AIMessage(content=response.text, id=response.id)]}
```

- [ ] **Step 2: Cập nhật mặt tiền `nodes/__init__.py`**

Thêm import và `__all__` cho `synthesize_answer_node`, giữ thứ tự alphabet:

```python
from src.features.knowledge_graph.ai.agents.langgraph.nodes.condense_question import (
    condense_question_node,
)
from src.features.knowledge_graph.ai.agents.langgraph.nodes.execute_cypher import (
    execute_cypher_node,
)
from src.features.knowledge_graph.ai.agents.langgraph.nodes.synthesize_answer import (
    synthesize_answer_node,
)

__all__ = ["condense_question_node", "execute_cypher_node", "synthesize_answer_node"]
```

- [ ] **Step 3: Xoá khỏi `chat_nodes.py`, đổi import ở `chat_graph.py`**

Xoá `SYNTHESIZE_SYSTEM_PROMPT` và `synthesize_answer_node` khỏi `chat_nodes.py`; bỏ `import json` và `from langchain_core.messages import AIMessage` khỏi đầu file (không còn ai dùng).

Trong `chat_graph.py`:

```python
from src.features.knowledge_graph.ai.agents.langgraph.chat_nodes import generate_cypher_node
from src.features.knowledge_graph.ai.agents.langgraph.nodes import (
    condense_question_node,
    execute_cypher_node,
    synthesize_answer_node,
)
```

- [ ] **Step 4: Dời 2 test**

Tạo `tests/features/knowledge_graph/ai/agents/langgraph/nodes/test_synthesize_answer.py`:

```python
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, AIMessageChunk

from src.features.knowledge_graph.ai.agents.langgraph.nodes.synthesize_answer import (
    synthesize_answer_node,
)


async def test_synthesize_answer_node_returns_ai_message():
    llm = GenericFakeChatModel(messages=iter([AIMessageChunk(content="Kubeflow chạy trên Kubernetes.")]))
    state = {"standalone_question": "Kubeflow chạy trên gì?", "query_result": [{"platform": "Kubernetes"}]}
    result = await synthesize_answer_node(state, llm=llm)
    assert len(result["messages"]) == 1
    assert isinstance(result["messages"][0], AIMessage)
    assert result["messages"][0].content == "Kubeflow chạy trên Kubernetes."


async def test_synthesize_answer_node_flattens_list_shaped_content_to_plain_string(list_shaped):
    llm = GenericFakeChatModel(messages=iter([
        AIMessage(content=list_shaped("Kubeflow chạy trên Kubernetes."), id="answer-1"),
    ]))
    state = {"standalone_question": "Kubeflow chạy trên gì?", "query_result": [{"platform": "Kubernetes"}]}
    result = await synthesize_answer_node(state, llm=llm)
    message = result["messages"][0]
    assert message.content == "Kubeflow chạy trên Kubernetes."
    assert isinstance(message.content, str)
    # `id` must survive verbatim — LangGraph's streaming dedupe is keyed on message.id;
    # losing it double-emits the whole answer to the client.
    assert message.id == "answer-1"
```

Xoá 2 test đó khỏi `test_chat_nodes.py`, bỏ `synthesize_answer_node` khỏi import.

- [ ] **Step 5: Chạy test**

```bash
uv run pytest tests/features/knowledge_graph/ai/agents/langgraph -q
```

Expected: `43 passed`.

- [ ] **Step 6: Commit**

```bash
git add src/features/knowledge_graph/ai/agents/langgraph/nodes/ \
        src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py \
        src/features/knowledge_graph/ai/agents/langgraph/chat_graph.py \
        tests/features/knowledge_graph/ai/agents/langgraph/nodes/ \
        tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py
git commit -m "refactor(chat): tách node synthesize_answer sang package nodes"
```

---

## Task 6: Dời `generate_cypher`, xoá `chat_nodes.py`

Task nặng nhất: ba prompt cùng toàn bộ comment ghi lỗi thật trên Neo4j. Chép nguyên văn, không viết lại.

**Files:**
- Create: `src/features/knowledge_graph/ai/agents/langgraph/nodes/generate_cypher.py`
- Create: `tests/features/knowledge_graph/ai/agents/langgraph/nodes/test_generate_cypher.py`
- Delete: `src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py`
- Delete: `tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py`
- Modify: `nodes/__init__.py`, `chat_graph.py`

**Interfaces:**
- Consumes: `attempt_number`, `count_attempt`, `last_failure` từ `retry_policy`; `IGraphSchemaProvider` từ domain
- Produces: `nodes.generate_cypher_node`, và trong `nodes.generate_cypher`: `CYPHER_SYSTEM_PROMPT`, `CYPHER_HUMAN_PROMPT`, `CYPHER_RETRY_HUMAN_PROMPT`, `_extract_cypher`

- [ ] **Step 1: Tạo file node**

Tạo `src/features/knowledge_graph/ai/agents/langgraph/nodes/generate_cypher.py`. Chép **nguyên văn** từ `chat_nodes.py`: khối comment 4 luật (dòng 72–82), `CYPHER_SYSTEM_PROMPT`, `CYPHER_HUMAN_PROMPT`, comment về biến template (dòng 105–107), `CYPHER_RETRY_HUMAN_PROMPT`, `_extract_cypher`, và `generate_cypher_node` (bản đã sửa ở Task 2).

```python
"""Node sinh câu Cypher từ câu hỏi độc lập, kèm vòng thử lại có phản hồi."""
import re
from typing import Any, Dict

from langchain_core.language_models import BaseChatModel
from langchain_core.prompts import ChatPromptTemplate
from langgraph.constants import TAG_NOSTREAM

from src.core.logging import logger
from src.features.knowledge_graph.ai.agents.langgraph.chat_state import ChatGraphState
from src.features.knowledge_graph.ai.agents.langgraph.retry_policy import (
    attempt_number,
    count_attempt,
    last_failure,
)
from src.features.knowledge_graph.domain.entities.cypher_query import CypherQuery
from src.features.knowledge_graph.domain.interfaces.graph_schema_provider import (
    IGraphSchemaProvider,
)

# Bốn luật dưới đây không phải lý thuyết — mỗi luật ứng với một lỗi quan sát được trên
# Neo4j thật, với schema đã nằm sẵn trong prompt:
#   `(t:Technology {id:'Ray Serve'})`  Ray Serve là Library, nên 0 dòng dù id đúng
#   `-[:SUPPORTS]->`                   quan hệ thật tên SERVES; LLM lấy tên từ chữ "hỗ trợ"
#                                      trong câu hỏi
#   `(Anyscale)-[:DEVELOPED_BY]->()`   chiều ngược; thật là Ray Ecosystem -> Anyscale
#   `RETURN count(f) > 0`              biến 0 dòng thành MỘT dòng `false`, khiến node
#                                      synthesize hiểu "không có dữ liệu" thành "câu trả
#                                      lời là không"
# Ngoặc nhọn phải escape thành `{{ }}`: ChatPromptTemplate coi `{...}` là tên biến, nên
# `{id: "X"}` chưa escape sẽ nổ KeyError lúc render.
CYPHER_SYSTEM_PROMPT = (
    "Bạn là chuyên gia Cypher cho Neo4j. Dựa vào schema đồ thị dưới đây, hãy viết MỘT câu lệnh "
    "Cypher CHỈ ĐỌC (không dùng CREATE, MERGE, DELETE, SET, REMOVE, DROP) để trả lời câu hỏi.\n\n"
    "LUẬT BẮT BUỘC. Mỗi điều kiện trong pattern là một điều kiện lọc, và sai một điều kiện thì "
    "kết quả về 0 dòng chứ không phải \"gần đúng\". Vì vậy chỉ viết những điều kiện bạn chắc:\n"
    "1. KHỚP THỰC THỂ BẰNG id, KHÔNG KÈM LABEL. Viết `(n {{id: \"X\"}})`, đừng viết "
    "`(n:Technology {{id: \"X\"}})`. Nếu X thuộc label khác thì pattern trả về 0 dòng dù id đúng "
    "hoàn toàn. Chỉ dùng label khi câu hỏi hỏi thẳng về một loại (ví dụ \"có bao nhiêu Framework\").\n"
    "2. ĐỪNG SUY TÊN QUAN HỆ TỪ ĐỘNG TỪ TRONG CÂU HỎI. Động từ người dùng dùng không phải tên "
    "quan hệ trong đồ thị. Khi không chắc chắn tuyệt đối, để quan hệ không tên `-[r]-` rồi "
    "`RETURN type(r)` để đồ thị tự cho biết tên.\n"
    "3. KHI CHIỀU QUAN HỆ KHÔNG RÕ, DÙNG `-[r]-` (không mũi tên) để khớp cả hai chiều.\n"
    "4. CÂU HỎI CÓ/KHÔNG: tuyệt đối không dùng `count(...) > 0`, `exists(...)`, `CASE WHEN` hay "
    "bất cứ dạng trả về boolean. Hãy RETURN chính các thực thể tìm được kèm `type(r)`. Lý do: "
    "`count()` trên tập rỗng vẫn trả về MỘT dòng `false`, làm \"không tìm thấy dữ liệu\" bị hiểu "
    "thành \"câu trả lời là không\". Trả về 0 dòng mới là cách đúng để báo không tìm thấy.\n\n"
    "Chỉ trả về câu lệnh Cypher, không giải thích thêm, không bọc trong markdown nếu không cần thiết.\n\n"
    "Schema:\n{schema}"
)

CYPHER_HUMAN_PROMPT = "{question}"

# `{failed_cypher}` là BIẾN của template, không phải text nội suy sẵn. Câu Cypher thất bại
# gần như luôn chứa `{id: ...}`, nên nội suy nó thẳng vào chuỗi template sẽ khiến
# ChatPromptTemplate hiểu `{id: ...}` là tên biến và nổ KeyError.
CYPHER_RETRY_HUMAN_PROMPT = (
    "{question}\n\n"
    "LƯU Ý QUAN TRỌNG: câu Cypher dưới đây vừa được chạy và trả về 0 dòng, nên nó SAI ở đâu đó. "
    "Hãy viết lại câu KHÁC, đừng lặp lại câu đã thất bại. Chọn cách nới lỏng theo tình trạng của "
    "câu đó:\n"
    "- Nếu câu đó CÒN label, tên quan hệ, hoặc mũi tên chỉ chiều: bỏ hết chúng đi. Chỉ giữ điều "
    "kiện `id`, dùng `-[r]-` không tên không chiều, và RETURN kèm `type(r)`.\n"
    "- Nếu câu đó ĐÃ bỏ label và ĐÃ dùng `-[r]-` rồi: vấn đề nằm ở TÊN thực thể, không phải ở "
    "pattern. Tên trong câu hỏi thường không trùng khít `id` trong đồ thị (ví dụ người dùng viết "
    "\"Ray\" còn đồ thị có \"Ray Serve\" và \"Ray Ecosystem\"). Hãy đổi từ so bằng sang KHỚP GẦN "
    "ĐÚNG: `WHERE toLower(n.id) CONTAINS toLower(\"...\")`.\n"
    "Câu đã thất bại:\n{failed_cypher}"
)


def _extract_cypher(raw: str) -> str:
    """Bóc câu lệnh Cypher khỏi output LLM, bỏ markdown fence nếu có.

    Args:
        raw (str): Chuỗi thô do LLM trả về.

    Returns:
        str: Câu lệnh Cypher đã làm sạch.
    """
    match = re.search(r"```(?:cypher)?\s*(.*?)```", raw, re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else raw.strip()


async def generate_cypher_node(
    state: ChatGraphState,
    llm: BaseChatModel,
    schema_provider: IGraphSchemaProvider,
) -> Dict[str, Any]:
    """Node 2: Sinh câu Cypher từ câu hỏi độc lập, dựa trên schema hiện tại.

    Chạy lần đầu, hoặc chạy lại khi `execute_cypher_node` trả 0 dòng. Ở lượt thử lại,
    câu Cypher đã thất bại được đưa lại vào prompt — không có phản hồi đó thì LLM sinh
    lại đúng câu sai cũ (quan sát thật: 3 lần chạy độc lập ra cùng một pattern sai).

    Args:
        state (ChatGraphState): State hiện tại, cần `standalone_question`. Trạng thái thử
            lại được đọc qua `retry_policy`, không đọc key thô.
        llm (BaseChatModel): Model sinh Cypher, không stream ra client.
        schema_provider (IGraphSchemaProvider): Interface lấy schema đồ thị.

    Raises:
        GraphQueryError: Khi LLM sinh ra câu lệnh ghi. `CypherQuery` validate ngay lúc
            khởi tạo, nên node không cần gọi một hàm kiểm tra riêng — và không thể quên.

    Returns:
        Dict[str, Any]: Cập nhật `cypher_query` và `attempt_count`.
    """
    schema = await schema_provider.get_schema()
    failed_cypher = last_failure(state)
    prompt = ChatPromptTemplate.from_messages([
        ("system", CYPHER_SYSTEM_PROMPT),
        ("human", CYPHER_RETRY_HUMAN_PROMPT if failed_cypher else CYPHER_HUMAN_PROMPT),
    ])
    variables: Dict[str, Any] = {
        "schema": schema,
        "question": state["standalone_question"],
    }
    if failed_cypher:
        variables["failed_cypher"] = failed_cypher

    chain = prompt | llm.with_config(tags=[TAG_NOSTREAM])
    result = await chain.ainvoke(variables)
    cypher = CypherQuery(text=_extract_cypher(result.text))
    logger.info(f"[generate_cypher] lần {attempt_number(state)}: {cypher.text}")
    return {"cypher_query": cypher, **count_attempt(state)}
```

- [ ] **Step 2: Hoàn thiện mặt tiền `nodes/__init__.py`**

```python
from src.features.knowledge_graph.ai.agents.langgraph.nodes.condense_question import (
    condense_question_node,
)
from src.features.knowledge_graph.ai.agents.langgraph.nodes.execute_cypher import (
    execute_cypher_node,
)
from src.features.knowledge_graph.ai.agents.langgraph.nodes.generate_cypher import (
    generate_cypher_node,
)
from src.features.knowledge_graph.ai.agents.langgraph.nodes.synthesize_answer import (
    synthesize_answer_node,
)

__all__ = [
    "condense_question_node",
    "execute_cypher_node",
    "generate_cypher_node",
    "synthesize_answer_node",
]
```

- [ ] **Step 3: Xoá `chat_nodes.py`, đổi import ở `chat_graph.py`**

```bash
git rm src/features/knowledge_graph/ai/agents/langgraph/chat_nodes.py
```

Trong `chat_graph.py`, khối import node giờ chỉ còn một nguồn:

```python
from src.features.knowledge_graph.ai.agents.langgraph.nodes import (
    condense_question_node,
    execute_cypher_node,
    generate_cypher_node,
    synthesize_answer_node,
)
```

- [ ] **Step 4: Dời 8 test, xoá `test_chat_nodes.py`**

Tạo `tests/features/knowledge_graph/ai/agents/langgraph/nodes/test_generate_cypher.py`:

```python
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, AIMessageChunk

from src.features.knowledge_graph.ai.agents.langgraph.nodes.generate_cypher import (
    CYPHER_RETRY_HUMAN_PROMPT,
    CYPHER_SYSTEM_PROMPT,
    _extract_cypher,
    generate_cypher_node,
)
from src.features.knowledge_graph.domain.entities.cypher_query import CypherQuery


def test_extract_cypher_strips_markdown_fence():
    raw = "```cypher\nMATCH (n) RETURN n\n```"
    assert _extract_cypher(raw) == "MATCH (n) RETURN n"


def test_extract_cypher_passthrough_when_no_fence():
    assert _extract_cypher("MATCH (n) RETURN n") == "MATCH (n) RETURN n"


class FakeSchemaProvider:
    """Thay `Neo4jGraph` — node chỉ được biết interface `IGraphSchemaProvider`."""

    def __init__(self):
        self.schema_calls = 0

    async def get_schema(self):
        self.schema_calls += 1
        return "(:Technology)-[:BUILT_ON]->(:Technology)"


async def test_generate_cypher_node_uses_schema_and_standalone_question():
    llm = GenericFakeChatModel(messages=iter([AIMessageChunk(content="```cypher\nMATCH (n) RETURN n\n```")]))
    schema_provider = FakeSchemaProvider()
    state = {"standalone_question": "Kubeflow chạy trên nền tảng nào?"}

    result = await generate_cypher_node(state, llm=llm, schema_provider=schema_provider)

    assert result["cypher_query"] == CypherQuery(text="MATCH (n) RETURN n")
    assert result["attempt_count"] == 1
    assert schema_provider.schema_calls == 1


def test_cypher_system_prompt_forbids_the_two_failure_modes_seen_in_production():
    """Prompt phải nói thẳng hai điều LLM đã làm sai trên Neo4j thật.

    Đây không phải test "prompt chứa từ khoá cho vui": cả hai luật này được thêm sau khi
    quan sát LLM sinh `(t:Technology {id:'Ray Serve'})` (sai label, đúng phải là Library)
    và `RETURN count(f) > 0` (biến 0 dòng thành một dòng `false`). Xoá luật khỏi prompt
    thì test đỏ, nên không ai xoá được mà không thấy.
    """
    assert "count(...) > 0" in CYPHER_SYSTEM_PROMPT
    assert "KHÔNG KÈM LABEL" in CYPHER_SYSTEM_PROMPT
    # Ngoặc nhọn trong prompt phải được escape thành `{{ }}`, vì ChatPromptTemplate coi
    # `{...}` là biến. Thiếu escape thì `{id: "X"}` gây KeyError lúc render.
    assert '{{id: "X"}}' in CYPHER_SYSTEM_PROMPT


def test_retry_prompt_offers_a_second_lever_when_pattern_is_already_relaxed():
    """Prompt thử lại phải có đường đi khi pattern đã nới hết mức.

    Quan sát thật: câu hỏi "Ray có liên quan gì tới Anyscale?" sinh ra một câu vốn đã bỏ
    label và đã dùng `-[r]-`, nên lời khuyên "hãy nới lỏng pattern" không còn nghĩa gì —
    LLM sinh lại y nguyên câu cũ và lượt thử lại thành vô ích. Lỗi thật nằm ở TÊN: đồ thị
    có "Ray Serve" và "Ray Ecosystem", không có node nào tên đúng "Ray". Khớp gần đúng
    bằng CONTAINS tìm ra đáp án (`Ray Ecosystem -DEVELOPED_BY-> Anyscale`).
    """
    assert "CONTAINS" in CYPHER_RETRY_HUMAN_PROMPT
    assert "{failed_cypher}" in CYPHER_RETRY_HUMAN_PROMPT


async def test_generate_cypher_node_feeds_failed_query_back_on_retry():
    """Lượt thử lại phải cho LLM biết câu nào vừa trả rỗng.

    Không có thông tin này thì LLM sinh lại đúng câu sai cũ — quan sát thật: chạy 3 lần
    độc lập, cả 3 lần đều ra cùng một pattern sai. Thử lại mà không kèm phản hồi thì chỉ
    tốn thêm một lượt gọi LLM.
    """
    captured = {}
    failed = "MATCH (t:Technology {id: 'Ray Serve'}) RETURN count(t) > 0"

    class RecordingLLM(GenericFakeChatModel):
        async def ainvoke(self, input, config=None, **kwargs):
            # Đọc nội dung message thật, KHÔNG dùng `str(input)`: repr escape dấu nháy
            # thành `\'` nên phép so chuỗi trượt dù prompt hoàn toàn đúng.
            captured["contents"] = [m.content for m in input.to_messages()]
            return await super().ainvoke(input, config, **kwargs)

    llm = RecordingLLM(messages=iter([AIMessageChunk(content="MATCH (n) RETURN n")]))
    state = {
        "standalone_question": "Ray Serve có hỗ trợ PyTorch không?",
        "attempt_count": 1,
        "failed_cypher": failed,
    }

    result = await generate_cypher_node(state, llm=llm, schema_provider=FakeSchemaProvider())

    human_content = captured["contents"][-1]
    assert failed in human_content
    assert "Ray Serve có hỗ trợ PyTorch không?" in human_content
    assert result["attempt_count"] == 2


async def test_generate_cypher_node_omits_retry_instructions_on_first_attempt():
    """Lượt đầu không được nhận lời khuyên chữa lỗi — chưa có lỗi nào để chữa."""
    captured = {}

    class RecordingLLM(GenericFakeChatModel):
        async def ainvoke(self, input, config=None, **kwargs):
            captured["contents"] = [m.content for m in input.to_messages()]
            return await super().ainvoke(input, config, **kwargs)

    llm = RecordingLLM(messages=iter([AIMessageChunk(content="MATCH (n) RETURN n")]))
    state = {"standalone_question": "Kubeflow chạy trên nền tảng nào?"}

    await generate_cypher_node(state, llm=llm, schema_provider=FakeSchemaProvider())

    assert captured["contents"][-1] == "Kubeflow chạy trên nền tảng nào?"


async def test_generate_cypher_node_extracts_cypher_from_list_shaped_content(list_shaped):
    llm = GenericFakeChatModel(messages=iter([
        AIMessage(content=list_shaped("```cypher\nMATCH (n) RETURN n\n```"), id="cypher-1"),
    ]))
    state = {"standalone_question": "Kubeflow chạy trên nền tảng nào?"}

    result = await generate_cypher_node(state, llm=llm, schema_provider=FakeSchemaProvider())

    assert result["cypher_query"] == CypherQuery(text="MATCH (n) RETURN n")
    assert isinstance(result["cypher_query"].text, str)
```

**Lưu ý về `RecordingLLM`:** giữ nguyên dạng class lồng trong từng test, bắt biến qua closure `captured`, đúng như bản gốc — kể cả phần trùng lặp giữa hai test. **Đừng gộp thành một class ở module level với thuộc tính `captured: dict = {}`.** `BaseChatModel` kế thừa `RunnableSerializable`, tức một pydantic `BaseModel`, nên một thuộc tính lớp có annotation sẽ trở thành **pydantic field** chứ không phải biến lớp thường; `RecordingLLM.captured["contents"] = ...` khi đó không làm điều mà code tưởng. Hai class lồng sáu dòng không phải vấn đề DRY đáng đánh đổi lấy cái bẫy đó.

Xoá file cũ:

```bash
git rm tests/features/knowledge_graph/ai/agents/langgraph/test_chat_nodes.py
```

- [ ] **Step 5: Chạy test**

```bash
uv run pytest tests/features/knowledge_graph/ai/agents/langgraph -q
```

Expected: `43 passed`.

- [ ] **Step 6: Xác nhận không còn dấu vết `chat_nodes`**

```bash
grep -rn "chat_nodes" src tests --include="*.py"
```

Expected: không có kết quả. Nếu còn, xoá bytecode cũ (`find src tests -name __pycache__ -type d -exec rm -rf {} +`) rồi chạy lại grep và test.

- [ ] **Step 7: Chạy toàn bộ suite của service**

```bash
uv run pytest -q
```

Expected: xanh, tổng số test bằng baseline Task 0 cộng 16 test mới của `retry_policy`.

- [ ] **Step 8: Commit**

Hai file bị xoá đã được `git rm` stage sẵn ở Step 3 và 4 — đừng đưa chúng vào `git add`, đường dẫn không còn tồn tại nên git sẽ báo `pathspec did not match`.

```bash
git add src/features/knowledge_graph/ai/agents/langgraph/nodes/ \
        src/features/knowledge_graph/ai/agents/langgraph/chat_graph.py \
        tests/features/knowledge_graph/ai/agents/langgraph/nodes/
git status --short services/chat-service   # xác nhận có 2 dòng `D` cho file đã xoá
git commit -m "refactor(chat): tách node generate_cypher, xoá chat_nodes"
```

---

## Task 7: Test bất biến — node không chạm key trạng thái thô

Không có test này, cấu trúc mới chỉ là trạng thái nhất thời: vài tháng nữa một node mới ghi thẳng `attempt_count` là chính sách lại rải ra như cũ.

**Files:**
- Create: `tests/features/knowledge_graph/ai/agents/langgraph/test_langgraph_invariants.py`

**Interfaces:**
- Consumes: cấu trúc thư mục `nodes/` từ Task 3–6
- Produces: không

- [ ] **Step 1: Viết test**

Tạo `tests/features/knowledge_graph/ai/agents/langgraph/test_langgraph_invariants.py`:

```python
"""Bất biến cấu trúc của package langgraph — đọc mã nguồn, không chạy nó.

Refactor này gom chính sách thử lại về một chủ sở hữu. Không có gì trong Python bắt buộc
nó ở lại đó: một node mới ghi thẳng `attempt_count` là chính sách rải ra bốn chỗ như cũ,
và không ai thấy cho tới khi vòng thử lại chết im lặng. Test này là thứ bắt buộc đó.
"""
import ast
from pathlib import Path

import src.features.knowledge_graph.ai.agents.langgraph as langgraph_pkg

NODES_DIR = Path(langgraph_pkg.__file__).parent / "nodes"

# Hai key này thuộc về `retry_policy`. Node đọc/ghi chúng qua hàm của module đó
# (`fresh_budget`, `count_attempt`, `record_outcome`, `last_failure`, `attempt_number`),
# không bao giờ qua tên key.
POLICY_OWNED_KEYS = ("attempt_count", "failed_cypher")


def _policy_keys_in_code(path: Path) -> list:
    """Các key thuộc retry_policy xuất hiện như hằng chuỗi TRONG MÃ của file.

    Duyệt AST chứ không tìm chuỗi con trong văn bản, và so BẰNG chứ không so chứa. Hai
    điều đó cùng nhau loại đúng thứ cần loại: `state["attempt_count"]` là một `Constant`
    bằng đúng tên key nên bị bắt, còn một docstring `Returns:` nhắc tới `failed_cypher`
    là một `Constant` dài chỉ CHỨA tên key nên không bị bắt. Comment không nằm trong AST.

    Phân biệt này không phải tiểu tiết: docstring `Returns:` liệt kê đúng những key mà
    node cập nhật là tài liệu đúng, không phải vi phạm. Một test bắt cả docstring sẽ buộc
    người ta viết tài liệu tệ đi để test xanh.

    Args:
        path (Path): File node cần kiểm.

    Returns:
        list: Tên các key bị chạm thô, rỗng nếu file sạch.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and node.value in POLICY_OWNED_KEYS
    ]


def test_nodes_package_has_all_four_nodes():
    """Bắt lỗi test dưới đây quét trúng thư mục rỗng và xanh một cách vô nghĩa."""
    found = {path.name for path in NODES_DIR.glob("*.py")} - {"__init__.py"}
    assert found == {
        "condense_question.py",
        "execute_cypher.py",
        "generate_cypher.py",
        "synthesize_answer.py",
    }


def test_no_node_touches_raw_retry_state_keys():
    """Node nào cần trạng thái thử lại thì gọi `retry_policy`, không viết tên key."""
    offenders = [
        f"{path.name} chứa '{key}'"
        for path in sorted(NODES_DIR.glob("*.py"))
        for key in _policy_keys_in_code(path)
    ]

    assert offenders == [], (
        "Node đang chạm key trạng thái thô thay vì gọi retry_policy: "
        + "; ".join(offenders)
    )
```

- [ ] **Step 2: Chạy test để xác nhận xanh**

```bash
uv run pytest tests/features/knowledge_graph/ai/agents/langgraph/test_langgraph_invariants.py -q
```

Expected: `2 passed`. Nếu `test_no_node_touches_raw_retry_state_keys` đỏ, thông báo lỗi chỉ đích danh file — sửa file đó gọi hàm `retry_policy` thay vì viết tên key, đừng nới lỏng test.

- [ ] **Step 3: Kiểm chứng test thật sự bắt được vi phạm**

Một test bất biến chưa bao giờ đỏ là một test chưa được chứng minh. Tạm thêm dòng sau vào cuối `src/features/knowledge_graph/ai/agents/langgraph/nodes/execute_cypher.py`:

```python
_TAM_THOI = "attempt_count"
```

Chạy lại test — phải ĐỎ với thông báo `execute_cypher.py chứa 'attempt_count'`. Sau đó **xoá dòng vừa thêm** và chạy lại để xanh.

- [ ] **Step 4: Chạy toàn bộ suite lần cuối**

```bash
uv run pytest -q
```

Expected: xanh.

- [ ] **Step 5: Kiểm tra không file nào ngoài phạm vi bị sửa**

Dùng SHA đã ghi ở Task 0 Step 3, chạy từ gốc repo:

```bash
git diff --stat <baseline-sha>..HEAD -- services/chat-service
```

Expected: chỉ có file dưới `src/.../ai/agents/langgraph/` và `tests/.../ai/agents/langgraph/`. Đặc biệt `ai/providers/langgraph_chat_service.py` **không** được xuất hiện.

Cũng xác nhận refactor không kéo theo thay đổi ngoài chat-service:

```bash
git diff --stat <baseline-sha>..HEAD -- services/ingest-service
```

Expected: rỗng. Cây làm việc có thay đổi chưa commit ở `ingest-service` từ trước; chúng phải vẫn là chưa commit.

- [ ] **Step 6: Commit**

```bash
git add tests/features/knowledge_graph/ai/agents/langgraph/test_langgraph_invariants.py
git commit -m "test(chat): bất biến — node không chạm key trạng thái của retry_policy"
```

---

## Đối chiếu với spec

| Yêu cầu trong spec | Task |
|---|---|
| §3 cấu trúc `nodes/` bốn file + `retry_policy.py` | 1, 3–6 |
| §3 prompt nằm trong file node dùng nó | 3, 5, 6 |
| §3.1 `retry_policy` không import LangChain | 1 |
| §3.1 node không import lẫn nhau | 3–6 |
| §4 năm ký hiệu công khai của `retry_policy` | 1 |
| §4 `attempt_number` cho log, tránh chạm key thô | 1, 6 |
| §4 `chat_graph` import node từ package `nodes` | 3–6 |
| §4.1(a) router trả nhãn `RETRY`/`GIVE_UP` | 2 |
| §4.1(b) `failed_cypher` xoá khi thành công | 1, 2 |
| §4.1(c) tên key chỉ ở hai file | 7 |
| §5.1 27 test dời chỗ, không mất test nào | 3–6 |
| §5.1.1 đúng 5 test đổi assertion | 2 |
| §5.2 test mới cho `retry_policy` | 1 |
| §5.3 test bất biến grep | 7 |
| §5.4 signature không đổi, integration xanh không sửa | 2, 6, 7 |
| §6 trình tự bảy bước, mỗi bước một commit xanh | 0–7 |
| §7 không đụng `langgraph_chat_service.py` | 7 (kiểm tra) |
