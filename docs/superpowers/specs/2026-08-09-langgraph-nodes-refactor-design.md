# Tách `chat_nodes.py` thành package `nodes/`, gom chính sách thử lại về một chủ

> **Chưa quen thuật ngữ?** Xem [từ điển thuật ngữ](../THUAT-NGU.md) — giải thích các từ tiếng Anh dùng trong tài liệu này, kèm ví dụ có thật trong repo.

Ngày: 2026-08-09
Trạng thái: chờ review
Phạm vi: `services/chat-service/src/features/knowledge_graph/ai/agents/langgraph/` và test của nó

## 1. Bối cảnh

Thư mục `langgraph/` hiện có 362 dòng source và 457 dòng test (27 test case). Code không hỏng: nó chạy đúng, test phủ kín, và phần lớn comment ghi lại lỗi thật quan sát được trên Neo4j chứ không phải lý thuyết. Đây không phải refactor cứu hoả.

Lý do refactor là **những gì sắp thêm vào**. Ba node đã nằm trong kế hoạch — entity resolution (ánh xạ tên trong câu hỏi sang `id` thật), kiểm tra Cypher đối chiếu schema trước khi chạm DB, và phân loại câu hỏi để rẽ nhánh sớm. Cấu trúc hiện tại khiến mỗi node mới là một thao tác *sửa* các file đang chạy, thay vì một thao tác *cộng thêm*.

Bốn vấn đề cụ thể:

**1. Chính sách thử lại không có chủ sở hữu.** Một chính sách, bốn nơi phải sửa:

| Mảnh của chính sách | Đang nằm ở |
|---|---|
| Reset ngân sách mỗi lượt (`_FRESH_RETRY_BUDGET`) | `condense_question_node` |
| Tăng số lần thử (`attempt_count + 1`) | `generate_cypher_node` |
| Ghi nhận câu thất bại (`failed_cypher`) | `execute_cypher_node` |
| Kiểm ngân sách, quyết định thử lại | `route_after_execute` |

Comment trong chính code đã cảnh báo mức độ mong manh của việc này: *"Không reset thì từ lượt thứ hai trở đi ngân sách đã cạn và vòng thử lại chết im lặng"*.

**2. State ôi thiu, xác nhận được bằng đọc code.** `execute_cypher_node` chỉ *ghi* `failed_cypher` khi truy vấn trả 0 dòng, và không bao giờ xoá nó. Sau một lần thử lại **thành công**, state vẫn mang câu Cypher sai của lần trước cho tới hết lượt. Routing hôm nay không sai vì `query_result` có dữ liệu là điều kiện thắng, nhưng bất kỳ node mới nào đọc `failed_cypher` (ví dụ node validate) sẽ đọc phải rác.

**3. `chat_nodes.py` dài 262 dòng, trộn ba loại nội dung**: hằng số prompt (~100 dòng, kể cả comment lý do), logic node, và logic định tuyến.

**4. Chỉnh prompt phải mở file chứa logic.** Prompt được tinh chỉnh thường xuyên hơn logic node rất nhiều.

## 2. Ràng buộc

Những điều sau là điều kiện biên, không phải mục tiêu có thể đánh đổi.

**Signature công khai đóng băng.** `create_chat_graph_agent(llm, schema_provider, read_only_service, checkpointer=None)` giữ nguyên tên, nguyên vị trí (`chat_graph.py`), nguyên tham số. Đây là import duy nhất xuyên package — `ai/providers/langgraph_chat_service.py:11`. Giữ nó cố định làm cho mọi thay đổi bên trong thư mục đều đảo ngược được, và không file nào ngoài `langgraph/` phải sửa.

**Comment đi cùng chủ thể của nó.** Đây là ràng buộc quan trọng nhất và là rủi ro lớn nhất của refactor. Các comment dưới đây ghi lại lỗi thật đã quan sát trên Neo4j; mất chúng là mất kiến thức không tái tạo được từ code:

| Comment | Phải đi cùng |
|---|---|
| Ray Serve là `Library` chứ không phải `Technology` → khớp id kèm label trả 0 dòng | `CYPHER_SYSTEM_PROMPT` luật 1 |
| Quan hệ thật tên `SERVES`, LLM suy ra `SUPPORTS` từ chữ "hỗ trợ" trong câu hỏi | luật 2 |
| Chiều `DEVELOPED_BY` ngược với trực giác | luật 3 |
| `count(...) > 0` biến 0 dòng thành MỘT dòng `false` | luật 4 + `SYNTHESIZE_SYSTEM_PROMPT` |
| `ChatPromptTemplate` coi `{...}` là tên biến → phải escape `{{ }}` | `CYPHER_SYSTEM_PROMPT`, `CYPHER_RETRY_HUMAN_PROMPT` |
| `id=response.id` chống stream trùng — mất id thì client nhận câu trả lời hai lần | `synthesize_answer_node` |
| Checkpointer lưu state xuyên lượt → bắt buộc reset ngân sách | `retry_policy.fresh_budget` |

**Prompt là hằng số Python trong module Python.** Không YAML, không file text. Bẫy escape `{{ }}` chỉ tồn tại vì chuỗi đó được `ChatPromptTemplate` render; tách chuỗi khỏi ngữ cảnh Python là tách cái bẫy khỏi lời cảnh báo về nó.

**Không đụng file ngoài `langgraph/`.** Cụ thể, `ai/providers/langgraph_chat_service.py` nằm ngoài phạm vi (xem mục 7).

## 3. Cấu trúc đích

```
langgraph/
├── __init__.py            trống (như hiện tại)
├── chat_graph.py          dựng graph; signature đóng băng
├── chat_state.py          không đổi
├── retry_policy.py        MỚI — toàn bộ chính sách thử lại
└── nodes/
    ├── __init__.py        re-export 4 hàm node
    ├── condense_question.py      CONDENSE_SYSTEM_PROMPT + node          (~45 dòng)
    ├── generate_cypher.py        3 prompt + _extract_cypher + node      (~95 dòng)
    ├── execute_cypher.py         node                                   (~30 dòng)
    └── synthesize_answer.py      SYNTHESIZE_SYSTEM_PROMPT + node        (~40 dòng)
```

`chat_nodes.py` bị xoá. Nội dung của nó phân về bốn file node cộng `retry_policy.py`.

**Prompt nằm trong file của node dùng nó**, không gom về `prompts.py` chung. Lý do: rủi ro lớn nhất là làm rơi comment lý do, và cách chắc chắn nhất để comment không rơi là để nó cạnh chuỗi nó nói về. Đánh đổi được chấp nhận: muốn đọc lướt cả bốn prompt thì phải mở bốn file.

### 3.1 Ranh giới phụ thuộc

| Đơn vị | Được biết | Không được biết |
|---|---|---|
| `nodes/*.py` | LangChain, interface domain, `chat_state`, `retry_policy` | **nhau**, và `chat_graph` |
| `retry_policy.py` | chỉ `chat_state` (dict thuần) | LangChain, node, DB, tên node |
| `chat_graph.py` | tất cả | không ai biết nó |

Hai hệ quả:

**`retry_policy.py` không import LangChain.** Nó nhận dict state, trả dict cập nhật. Chính sách thử lại test được bằng dict thuần — không fake LLM, không async, không dựng graph. Hôm nay bốn test về ngân sách thử lại phải dựng `GenericFakeChatModel` chỉ để chạm tới một phép so sánh số nguyên.

**Node không import lẫn nhau.** Mỗi node chỉ phụ thuộc state và các interface được tiêm. Thêm node mới = thêm một file cộng hai dòng trong `chat_graph.py`, không sửa file đang chạy.

## 4. Hợp đồng `retry_policy.py`

Năm ký hiệu công khai, tất cả là hàm thuần đồng bộ:

```python
MAX_CYPHER_ATTEMPTS = 2          # lần đầu + một lần thử lại
RETRY, GIVE_UP = "retry", "give_up"

fresh_budget()               -> {"attempt_count": 0, "failed_cypher": ""}
attempt_number(state)        -> int       # số hiệu lần thử SẮP diễn ra = n + 1
count_attempt(state)         -> {"attempt_count": attempt_number(state)}
record_outcome(rows, cypher) -> {"failed_cypher": cypher if not rows else ""}
last_failure(state)          -> str       # "" = lượt này chưa thất bại lần nào
decide_after_execute(state)  -> RETRY | GIVE_UP
```

`attempt_number` tồn tại vì `generate_cypher_node` cần con số đó để log (`lần {n}: {cypher}`). Không có nó, node phải đọc `count_attempt(state)["attempt_count"]` — tức chạm key thô, vi phạm bất biến ở mục 4.1(c). `count_attempt` định nghĩa qua `attempt_number` nên không có logic trùng lặp.

`decide_after_execute` giữ nguyên logic hiện có của `route_after_execute`: có dòng → `GIVE_UP` (đi trả lời); hết ngân sách → `GIVE_UP`; còn lại → `RETRY`.

Điều kiện ngân sách không được bỏ. Một câu hỏi thật sự không có đáp án thì mọi lần thử đều trả 0 dòng, nên không chặn thì vòng lặp chạy tới `recursion_limit` của LangGraph rồi **ném exception** — người dùng nhận lỗi 500 thay vì câu "không tìm thấy".

Ai gọi cái gì:

| Node | Gọi |
|---|---|
| `condense_question` | `**fresh_budget()` |
| `generate_cypher` | `last_failure(state)` chọn prompt, `attempt_number(state)` để log, `**count_attempt(state)` |
| `execute_cypher` | `**record_outcome(rows, cypher.text)` |
| `chat_graph` | `decide_after_execute` làm hàm rẽ nhánh |

`chat_graph.py` import bốn hàm node từ **package** `nodes` (`from ...langgraph.nodes import condense_question_node, ...`), không import từ từng module con. `nodes/__init__.py` là mặt tiền duy nhất; đổi tên file bên trong `nodes/` không đụng `chat_graph.py`.

### 4.1 Ba thay đổi hành vi

Ngoài ba điểm này, refactor là dời code thuần tuý.

**(a) Router trả nhãn, không trả tên node.** Hiện `route_after_execute` trả thẳng `"generate_cypher"` / `"synthesize_answer"`, tức chính sách thử lại biết tên các node. Sau refactor `chat_graph` giữ việc ánh xạ:

```python
workflow.add_conditional_edges(
    "execute_cypher",
    decide_after_execute,
    {RETRY: "generate_cypher", GIVE_UP: "synthesize_answer"},
)
```

Khi chèn node validate Cypher, đích của nhánh `RETRY` đổi mà `retry_policy.py` không sửa một chữ.

**(b) `failed_cypher` được xoá khi truy vấn thành công.** Sửa vấn đề state ôi thiu ở mục 1.2. `record_outcome` trả về key đó trong **cả hai** nhánh, nên không còn đường để giá trị cũ sống sót.

**(c) Tên key trạng thái chỉ xuất hiện ở hai file.** Sau refactor, `attempt_count` và `failed_cypher` chỉ được viết trong `chat_state.py` (khai báo) và `retry_policy.py` (chính sách). Không node nào chạm key thô — node gọi hàm. Đây là bất biến được đưa thành test (mục 5.3), nhưng **không** kiểm được bằng grep: test soi HÌNH DẠNG TRUY CẬP qua AST, còn `grep "failed_cypher"` vẫn thấy tên đó trong `nodes/generate_cypher.py` — ở đó nó là tên biến của `ChatPromptTemplate`, buộc phải trùng với placeholder `{failed_cypher}` trong prompt, chứ không phải một key state bị chạm thô.

## 5. Test

### 5.1 Cấu trúc test đích

Test hiện tại là tài sản, không phải nợ: 27 case đang chạy xanh (baseline đo ngày 2026-08-09, `pytest ... 27 passed in 0.35s`), trong đó có case chống regression xuyên lượt mà một test một lượt không bao giờ bắt được. **Không xoá test nào, không giảm phạm vi phủ.** 22 test dời chỗ và sửa import; 5 test đổi assertion vì thay đổi hành vi ở mục 4.1 — liệt kê đích danh ở 5.1.1.

```
tests/.../langgraph/
├── test_chat_graph.py           không đổi (5 test, chỉ dùng API công khai)
├── test_retry_policy.py         MỚI — dict thuần, không async, không fake LLM
└── nodes/
    ├── test_condense_question.py
    ├── test_generate_cypher.py
    ├── test_execute_cypher.py
    └── test_synthesize_answer.py
```

`test_chat_nodes.py` (305 dòng, 22 test) tách song ánh với source. Ánh xạ toàn bộ 27 test hiện có:

| Test hiện tại | Số | Đích |
|---|---|---|
| `condense_question*` (kể cả 2 test reset ngân sách) | 5 | `nodes/test_condense_question.py` |
| `_extract_cypher` (2) + `generate_cypher*` (4) + nội dung prompt (2) | 8 | `nodes/test_generate_cypher.py` |
| `execute_cypher*` | 3 | `nodes/test_execute_cypher.py` |
| `synthesize_answer*` | 2 | `nodes/test_synthesize_answer.py` |
| `route_*` | 4 | `test_retry_policy.py` |
| `test_chat_graph.py` | 5 | giữ nguyên file |

Hai test reset ngân sách ở `condense_question` ở lại với node (chúng kiểm tra node *gọi* chính sách), còn bốn test `route_*` chuyển sang `test_retry_policy.py` và bỏ được phần dựng state giả thừa.

### 5.1.1 Năm test phải đổi assertion

Đây là toàn bộ chỗ test bị đỏ có chủ ý. Gặp đỏ ngoài danh sách này nghĩa là refactor làm hỏng thứ gì đó, không phải spec chưa nói tới.

Do thay đổi **4.1(a)** — router trả nhãn thay vì tên node. Cả bốn nằm ở `test_chat_nodes.py:213–236`, chuyển sang `test_retry_policy.py`:

| Test | Assertion cũ | Assertion mới |
|---|---|---|
| `test_route_goes_to_synthesize_when_rows_present` | `== "synthesize_answer"` | `== GIVE_UP` |
| `test_route_retries_when_no_rows_and_budget_left` | `== "generate_cypher"` | `== RETRY` |
| `test_route_gives_up_when_attempts_exhausted` | `== "synthesize_answer"` | `== GIVE_UP` |
| `test_route_gives_up_when_attempt_count_missing` | `== "synthesize_answer"` | `== GIVE_UP` |

Tên hàm gọi cũng đổi từ `route_after_execute` sang `decide_after_execute`. Docstring của hai test cuối (giải thích vì sao thiếu chặn ngân sách thì LangGraph ném exception thay vì trả lời) **giữ nguyên từng chữ** — đó là kiến thức, không phải mô tả assertion.

Do thay đổi **4.1(b)** — `failed_cypher` bị xoá khi truy vấn thành công:

| Test | Assertion cũ | Assertion mới |
|---|---|---|
| `test_execute_cypher_node_does_not_mark_failure_when_rows_present` (`:199`) | `"failed_cypher" not in result` | `result["failed_cypher"] == ""` |

Key này giờ luôn có mặt; điều test cần khẳng định không còn là "vắng mặt" mà là "rỗng". Nên đổi luôn tên test thành `..._clears_failed_cypher_when_rows_present` để tên khớp với điều nó khẳng định. Test anh em `..._records_failed_cypher_when_no_rows` không đổi.

### 5.2 Test mới cho `retry_policy`

Bốn hàm mới cần test riêng, mỗi test là dict vào / dict ra:

- `fresh_budget` trả về ngân sách bằng 0 và câu thất bại rỗng.
- `count_attempt` tăng từ vắng mặt (`{}` → 1) và từ giá trị có sẵn.
- `record_outcome` với rows rỗng → ghi câu Cypher; **với rows có dữ liệu → trả về chuỗi rỗng** (đây là test khoá cho thay đổi hành vi (b), và nó thất bại trên code hiện tại).
- `decide_after_execute` trả `RETRY`/`GIVE_UP` đúng cho bốn tình huống: có dòng, không dòng còn ngân sách, không dòng hết ngân sách, `attempt_count` vắng mặt.

### 5.3 Test bất biến

Một test đọc mã nguồn của `nodes/*.py` và khẳng định không file nào chứa chuỗi `"attempt_count"` hoặc `"failed_cypher"`. Đây là thứ ngăn chính sách thử lại bị rải lại ra bốn chỗ sau vài tháng — chính là lỗi mà refactor này đang sửa. Không có test này, cấu trúc mới chỉ là trạng thái nhất thời.

### 5.4 Tiêu chí hoàn thành

- Toàn bộ 27 test cũ chạy xanh; 22 test giữ nguyên nội dung, 5 test đổi assertion đúng như 5.1.1 và không đổi gì khác.
- Test mới cho `retry_policy` chạy xanh.
- Test bất biến 5.3 chạy xanh.
- `grep -rn "chat_nodes" src tests` không còn kết quả. Tiêu chí này **không** đạt khi Task 6 kết thúc: xoá `chat_nodes.py` không xoá những chỗ nhắc tên nó, và một comment ở `domain/entities/cypher_query.py` còn trỏ vào file đã bị xoá. Vòng review cuối trỏ comment đó sang `nodes/generate_cypher.py`, và từ lúc đó tiêu chí mới đúng. Các lần nhắc còn lại nằm trong `docs/superpowers/plans/*` và `docs/superpowers/specs/*` — tài liệu lịch sử, cố tình giữ nguyên và nằm ngoài phạm vi grep này.
- Không file nào ngoài `langgraph/` bị sửa.
- Test integration `tests/integration/test_langgraph_chat_service.py` chạy xanh không sửa gì — bằng chứng signature công khai thật sự không đổi.

## 6. Trình tự thực hiện

Mỗi bước là một commit chạy xanh, đảo ngược được độc lập.

0. **Chạy toàn bộ suite, ghi lại baseline xanh.** Đã làm một lần ngày 2026-08-09 (27 passed), nhưng làm lại ngay trước khi sửa dòng code đầu tiên — baseline cũ vài ngày không chứng minh được gì về cây làm việc hiện tại.
1. **Tạo `retry_policy.py` + `test_retry_policy.py`.** Chưa ai gọi nó. Test mới xanh, test cũ không đụng tới. Riêng test `record_outcome` xoá `failed_cypher` sẽ xanh ngay vì nó test module mới.
2. **Đấu dây `retry_policy` vào `chat_nodes.py` và `chat_graph.py`.** Xoá `_FRESH_RETRY_BUDGET`, `MAX_CYPHER_ATTEMPTS`, `route_after_execute` khỏi `chat_nodes.py`. Đây là bước duy nhất đổi hành vi, và là bước duy nhất đổi assertion của test cũ — đúng 5 test ở mục 5.1.1, không hơn. Chạy cả test unit lẫn integration.
3. **Tạo package `nodes/`, dời từng node một.** Bốn commit nhỏ, mỗi commit dời một node kèm prompt và comment của nó, đồng thời dời test tương ứng. `chat_nodes.py` teo dần rồi biến mất ở commit cuối.
4. **Thêm test bất biến 5.3.**

Bước 1 và 2 giao được giá trị ngay cả khi bước 3 dừng giữa chừng — vấn đề đáng lo nhất (chính sách thử lại) đã xong sau bước 2.

## 7. Ngoài phạm vi

**Điểm lọc stream trong `langgraph_chat_service.py:118`.** Service hard-code `meta.get("langgraph_node") == "synthesize_answer"` để biết token nào được đẩy ra client. Khi node phân loại câu hỏi ra đời, node trả lời thẳng (chào hỏi, câu ngoài phạm vi) cũng cần được stream, và điều kiện này sẽ sai — người dùng thấy màn hình trống. Đây là công việc thật, đã xác định, nhưng nằm ngoài thư mục `langgraph/` nên để riêng cho một spec sau. Ghi lại ở đây để không bị quên.

**Ba node tương lai** (entity resolution, validate Cypher, phân loại câu hỏi). Refactor này chuẩn bị chỗ cho chúng, không hiện thực chúng.

**Chuyển `functools.partial` sang class.** Bị loại có chủ ý. `partial` là cách làm quen thuộc của LangGraph, và đổi sang class làm hỏng phần lớn test node để đổi lấy không thay đổi hành vi nào.

**Sắp xếp lại `chat_state.py`.** Giữ nguyên. `ChatGraphState` vẫn khai báo cả năm key kể cả hai key do `retry_policy` sở hữu — LangGraph cần schema state đầy đủ ở một chỗ.
