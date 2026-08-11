"""Bất biến cấu trúc của package langgraph — đọc mã nguồn, không chạy nó.

Refactor này gom chính sách thử lại về một chủ sở hữu. Không có gì trong Python bắt buộc
nó ở lại đó: một node mới ghi thẳng `attempt_count` là chính sách rải ra bốn chỗ như cũ,
và không ai thấy cho tới khi vòng thử lại chết im lặng. Test này là thứ bắt buộc đó.
"""
import ast
from pathlib import Path

import src.features.knowledge_graph.ai.agents.langgraph as langgraph_pkg

NODES_DIR = Path(langgraph_pkg.__file__).parent / "nodes"

# Ba key này thuộc về `retry_policy`. Node đọc/ghi chúng qua hàm của module đó
# (`fresh_budget`, `count_attempt`, `record_outcome`, `record_rejection`, `last_failure`,
# `last_failure_reason`, `has_retry_budget`, `attempt_number`), không bao giờ qua tên key.
POLICY_OWNED_KEYS = ("attempt_count", "failed_cypher", "failure_reason")


def _policy_keys_in_code(path: Path) -> list:
    """Các key thuộc retry_policy mà file này tự đọc/ghi thay vì gọi hàm chính sách.

    Hàm chỉ soi BỐN DẠNG TRUY CẬP, chứ không soi mọi hằng chuỗi mang tên key:

    1. `state["<key>"]` — subscript mà đối tượng bị lập chỉ mục đúng là tên `state`.
    2. `state.get("<key>", ...)` — gọi `.get` trên `state` với `<key>` là tham số đầu.
    3. `{"<key>": ...}` — key hằng chuỗi trong MỘT DICT LITERAL BẤT KỲ, không riêng dict
       được `return`. Hình dạng thật cần chặn là node tự viết dict cập nhật state thay vì
       `**count_attempt(state)` / `**record_outcome(...)`, nhưng luật này không phân biệt
       được dict trả về với dict dùng cho việc khác — nó bắt cả hai. Chấp nhận rộng hơn cần
       thiết: một dict literal mang đúng tên key chính sách trong file node là thứ đáng xem
       lại kể cả khi nó không phải giá trị trả về.
    4. `dict(<key>=...)` — gọi hàm `dict` với TÊN THAM SỐ trùng một key. Cùng hậu quả với
       luật 3 nhưng luật 3 không thấy nó: `dict(attempt_count=0)` là một `ast.Call`, không
       phải `ast.Dict`, và tên key ở đây là một identifier chứ không phải hằng chuỗi.

    Bốn luật này chặn các hình dạng THƯỜNG GẶP, không phải mọi hình dạng có thể. Còn lối
    lách được: gán state qua biến khác (`s = state; s["attempt_count"]`), lấy tên key qua
    biến (`k = "attempt_count"; state[k]`), hay `state.setdefault(...)`. Chúng cố tình không
    được đóng — chặn hết đòi hỏi phân tích luồng dữ liệu, và một người viết như vậy thì đang
    né test một cách có ý thức, tức test không còn là thứ cứu được họ. Điều quan trọng là
    IDIOM THẬT của codebase này — dict literal khi trả về, subscript trực tiếp khi đọc — đều
    bị chặn, nên hình dạng vi phạm mà một người viết code tự nhiên sẽ gõ ra không lọt.

    Vì phạm vi soi là HÌNH DẠNG truy cập, một hằng chuỗi nằm ở chỗ khác không bao giờ
    được xét tới. Đó là lý do `variables["failed_cypher"] = failed_cypher` trong
    `generate_cypher.py` KHÔNG phải vi phạm: nó là subscript trên `variables` — dict tham
    số của `ChatPromptTemplate`, buộc phải trùng tên với placeholder `{failed_cypher}` của
    prompt — chứ không phải trên `state`. Node đó đọc state đúng cách, qua
    `last_failure(state)`. Cùng lẽ đó, chuỗi placeholder trong thân prompt và comment giải
    thích nó cũng không bị bắt.

    Docstring cũng vậy, và đây không phải tiểu tiết: `Returns:` liệt kê đúng những key mà
    node cập nhật là tài liệu đúng, không phải vi phạm. Một test bắt cả docstring sẽ buộc
    người ta viết tài liệu tệ đi để test xanh.

    Args:
        path (Path): File node cần kiểm.

    Returns:
        list: Tên các key bị chạm thô, rỗng nếu file sạch.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    touched = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Subscript)
            and isinstance(node.value, ast.Name)
            and node.value.id == "state"
            and isinstance(node.slice, ast.Constant)
            and node.slice.value in POLICY_OWNED_KEYS
        ):
            touched.append(node.slice.value)
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "get"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "state"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and node.args[0].value in POLICY_OWNED_KEYS
        ):
            touched.append(node.args[0].value)
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "dict"
        ):
            # `arg` là `None` ở vị trí của `**expr`; phép so thành viên tự hấp thụ ca đó
            # (`None` không nằm trong `POLICY_OWNED_KEYS`), nên không cần lọc trước như
            # luật 3 — ở đó `isinstance` là bắt buộc vì `None` không có `.value`.
            touched.extend(
                keyword.arg
                for keyword in node.keywords
                if keyword.arg in POLICY_OWNED_KEYS
            )
        elif isinstance(node, ast.Dict):
            # `keys` chứa `None` ở vị trí của `**expr`, nên phải lọc bằng isinstance.
            touched.extend(
                key.value
                for key in node.keys
                if isinstance(key, ast.Constant) and key.value in POLICY_OWNED_KEYS
            )
    return touched


def test_policy_key_detector_catches_all_four_shapes(tmp_path):
    """Bốn hình dạng vi phạm phải bị bắt — đo trên source tổng hợp, không chờ ai vi phạm thật.

    Test bất biến phía dưới chỉ chứng minh các file node HIỆN TẠI sạch; nó không chứng minh
    được bộ dò có bắt được gì. Bộ dò bỏ sót một hình dạng thì test đó vẫn xanh mãi mãi, và
    đó đúng là điều đã xảy ra với `dict(attempt_count=0)`: hình dạng ấy lọt qua ba luật đầu
    vì nó là `ast.Call`, không phải `ast.Dict`.
    """
    source = tmp_path / "vi_pham.py"
    source.write_text(
        'x = state["attempt_count"]\n'
        'y = state.get("failed_cypher", "")\n'
        'z = {"failure_reason": "boom"}\n'
        "w = dict(attempt_count=0, failed_cypher='')\n",
        encoding="utf-8",
    )

    assert sorted(_policy_keys_in_code(source)) == [
        "attempt_count",
        "attempt_count",
        "failed_cypher",
        "failed_cypher",
        "failure_reason",
    ]


def test_policy_key_detector_ignores_names_that_are_not_state_access(tmp_path):
    """Hằng chuỗi ở chỗ khác không phải vi phạm — nếu không, tài liệu và prompt bị bắt oan.

    `variables["failed_cypher"]` trong `generate_cypher.py` là hình dạng thật đang chạy: nó
    là dict tham số của `ChatPromptTemplate`, buộc phải trùng tên với placeholder của prompt.
    """
    source = tmp_path / "khong_vi_pham.py"
    source.write_text(
        '"""Docstring nhắc tên key: attempt_count, failed_cypher, failure_reason."""\n'
        'variables["failed_cypher"] = failed_cypher\n'
        'PROMPT = "Câu đã thất bại:\\n{failed_cypher}"\n'
        "other = dict(schema=schema, question=question)\n",
        encoding="utf-8",
    )

    assert _policy_keys_in_code(source) == []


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
    """Node nào cần trạng thái thử lại thì gọi `retry_policy`, không tự đọc/ghi state."""
    offenders = [
        f"{path.name} tự đọc/ghi key '{key}' của state"
        for path in sorted(NODES_DIR.glob("*.py"))
        for key in _policy_keys_in_code(path)
    ]

    assert offenders == [], (
        "Node đang chạm key trạng thái thô thay vì gọi retry_policy: "
        + "; ".join(offenders)
    )
