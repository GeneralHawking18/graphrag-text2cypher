"""Value object cho câu Cypher chỉ-đọc, tự validate khi khởi tạo."""
import re
from dataclasses import dataclass

from src.features.knowledge_graph.domain.exceptions import GraphQueryError

FORBIDDEN_KEYWORDS = ("CREATE", "MERGE", "DELETE", "SET", "REMOVE", "DROP")

# ĐÂY KHÔNG PHẢI BIÊN BẢO MẬT.
#
# Bộ lọc này là defence-in-depth: nó bắt lỗi vô ý của LLM (sinh ra câu lệnh ghi
# khi đáng ra chỉ đọc), chứ không chống được kẻ tấn công có chủ đích. Ba phiên bản
# siết dần đều bị vượt trên Neo4j thật:
#
#   1. Liệt kê từng procedure  -> vượt bằng `apoc.load.*` / `apoc.export.*`
#                                 (không có tên trong danh sách)
#   2. `\bAPOC\.`              -> vượt bằng khoảng trắng: `apoc . load . json(...)`
#                                 (parser Neo4j coi khoảng trắng quanh dấu chấm là
#                                 vô nghĩa)
#   3. `\bCALL\b(?!\s*\{)`     -> vượt bằng comment `/**/`, và chặn oan mọi
#                                 identifier tên `call` (label, relationship type,
#                                 property, biến) — hồi quy chức năng thật, vì
#                                 `Call` là loại thực thể hợp lệ trong knowledge graph
#
# Nguyên nhân gốc: so khớp văn bản không thắng được parser. Parser có comment, phép
# cộng chuỗi, và function tự eval (`apoc.cypher.runFirstColumnSingle` chạy một chuỗi
# như Cypher, không cần `CALL`). Mỗi thứ là một lớp bypass độc lập.
#
# ĐỪNG siết luật dưới đây thêm nữa. Nếu cần chặn thứ gì mới thì chặn ở tầng cấu hình
# Neo4j — xem `docs/superpowers/specs/2026-08-01-cypher-trust-boundary-problem.md`.
#
# `FORBIDDEN_PATTERNS` giữ đúng luật đang chạy trong `nodes/generate_cypher.py`: APOC write
# procedure có dấu chấm và `LOAD CSV` là hai từ, nên chúng không khớp khuôn
# `\b{kw}\b` ở trên và cần pattern riêng.
FORBIDDEN_PATTERNS = (
    (r"\bAPOC\.REFACTOR\.", "APOC.REFACTOR"),
    (r"\bAPOC\.PERIODIC\.", "APOC.PERIODIC"),
    (r"\bLOAD\s+CSV\b", "LOAD CSV"),
)


@dataclass(frozen=True)
class CypherQuery:
    """Câu Cypher đã qua bộ lọc chỉ-đọc ở tầng ứng dụng.

    Giá trị của value object này nằm ở chỗ **không thể quên gọi validation**: rule
    nằm trong constructor thay vì ở một hàm rời, nên mọi nơi nhận `CypherQuery` đều
    biết chắc nó đã được kiểm.

    Nhưng đây là **defence-in-depth, không phải biên bảo mật** — xem khối comment ở
    đầu file. Biên thật nằm ở cấu hình Neo4j. Đừng dựa vào loại này để kết luận một
    câu Cypher là an toàn.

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
