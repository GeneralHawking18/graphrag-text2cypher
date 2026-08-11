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

    Hàm chỉ soi BA DẠNG TRUY CẬP, chứ không soi mọi hằng chuỗi mang tên key:

    1. `state["<key>"]` — subscript mà đối tượng bị lập chỉ mục đúng là tên `state`.
    2. `state.get("<key>", ...)` — gọi `.get` trên `state` với `<key>` là tham số đầu.
    3. `{"<key>": ...}` — key hằng chuỗi trong một dict literal, tức node tự viết dict
       cập nhật state thay vì `**count_attempt(state)` / `**record_outcome(...)`.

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
        elif isinstance(node, ast.Dict):
            # `keys` chứa `None` ở vị trí của `**expr`, nên phải lọc bằng isinstance.
            touched.extend(
                key.value
                for key in node.keys
                if isinstance(key, ast.Constant) and key.value in POLICY_OWNED_KEYS
            )
    return touched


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
