"""Value object cho câu Cypher chỉ-đọc, tự validate khi khởi tạo."""
import re
from dataclasses import dataclass

from src.features.knowledge_graph.domain.exceptions import GraphQueryError

FORBIDDEN_KEYWORDS = ("CREATE", "MERGE", "DELETE", "SET", "REMOVE", "DROP")

# Các mẫu bổ sung không phải là từ khoá đơn nên không dùng chung khuôn
# `\b{kw}\b` phía trên: APOC write procedure có dấu chấm, `LOAD CSV` là hai từ.
# Đây là lớp phòng thủ ứng dụng thứ nhất (bên cạnh Neo4j read-transaction) —
# bắt cả `apoc.refactor.*` / `apoc.periodic.*` lẫn `LOAD CSV`, thứ cho phép
# Cypher đọc file hoặc URL bất kỳ từ trong container Neo4j (vector SSRF / đọc
# file cục bộ) dù bản thân là câu lệnh chỉ-đọc.
FORBIDDEN_PATTERNS = (
    (r"\bAPOC\.REFACTOR\.", "APOC.REFACTOR"),
    (r"\bAPOC\.PERIODIC\.", "APOC.PERIODIC"),
    (r"\bLOAD\s+CSV\b", "LOAD CSV"),
)


@dataclass(frozen=True)
class CypherQuery:
    """Câu Cypher chỉ-đọc. Không tồn tại instance nào chứa câu lệnh ghi.

    Rule bảo mật nằm ngay trong constructor thay vì ở một hàm rời — nhờ vậy
    không thể quên gọi validation, và mọi nơi nhận `CypherQuery` đều biết
    chắc nó đã được kiểm tra.

    Attributes:
        text (str): Nội dung câu lệnh Cypher.
    """
    text: str

    def __post_init__(self) -> None:
        """Kiểm tra câu lệnh không chứa từ khoá ghi.

        Raises:
            GraphQueryError: Nếu chứa từ khoá ghi, APOC write procedure,
                hoặc `LOAD CSV`.
        """
        upper = self.text.upper()
        for keyword in FORBIDDEN_KEYWORDS:
            if re.search(rf"\b{keyword}\b", upper):
                raise GraphQueryError(f"Câu Cypher chứa từ khoá ghi bị cấm: {keyword}")
        for pattern, label in FORBIDDEN_PATTERNS:
            if re.search(pattern, upper):
                raise GraphQueryError(f"Câu Cypher chứa từ khoá ghi bị cấm: {label}")
