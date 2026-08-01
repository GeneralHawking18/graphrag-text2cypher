"""Value object cho câu Cypher chỉ-đọc, tự validate khi khởi tạo."""
import re
from dataclasses import dataclass

from src.features.knowledge_graph.domain.exceptions import GraphQueryError

FORBIDDEN_KEYWORDS = ("CREATE", "MERGE", "DELETE", "SET", "REMOVE", "DROP")

# Các mẫu bổ sung không phải là từ khoá đơn nên không dùng chung khuôn
# `\b{kw}\b` phía trên: APOC write procedure có dấu chấm, `LOAD CSV` là hai từ.
# Đây là lớp phòng thủ ứng dụng thứ nhất (bên cạnh Neo4j read-transaction) —
# chặn procedure call và APOC namespace, thứ cho phép Cypher đọc file hoặc URL
# bất kỳ từ trong container Neo4j (vector SSRF / đọc file cục bộ) dù bản thân
# là câu lệnh chỉ-đọc.
#
# KHÔNG cho gọi procedure. Đây là text-to-Cypher chỉ để ĐỌC knowledge graph;
# câu truy vấn hợp lệ chỉ cần MATCH / WHERE / RETURN / WITH / UNWIND /
# ORDER BY / LIMIT — không bao giờ cần `CALL <namespace>.<procedure>`.
#
# Chặn cả lớp thay vì liệt kê từng namespace, vì blocklist theo tên đã bị vượt
# HAI lần trên Neo4j thật:
#   1. `apoc.load.jsonParams` cho SSRF (Neo4j phát request ra ngoài) và
#      `apoc.export.csv.all` ghi file vào container — cả hai không mutate graph
#      nên `RoutingControl.READ` cũng không chặn.
#   2. Sau khi chặn `\bAPOC\.`, biến thể có khoảng trắng quanh dấu chấm
#      (`CALL apoc . load . jsonParams(...)`) vẫn lọt, và parser Neo4j chấp nhận
#      nó y như thường — SSRF tái hiện.
#
# Chỉ `CALL { ... }` (subquery) được phép. Quy tắc **fail-closed**: bất cứ thứ
# gì sau `CALL` mà không phải `{` đều bị từ chối, nên khoảng trắng, newline hay
# comment (`CALL/**/apoc...`) đều không lách được.
FORBIDDEN_PATTERNS = (
    # Chặn mọi procedure call trừ subquery CALL { ... }.
    (r"\bCALL\b(?!\s*\{)", "CALL procedure"),
    # Lớp thứ hai cho APOC: *function* APOC (khác procedure) gọi được inline mà
    # không cần `CALL`, ví dụ `RETURN apoc.text.join(...)`. `\s*` để khoảng trắng
    # quanh dấu chấm không lách được.
    (r"\bAPOC\s*\.", "APOC"),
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
