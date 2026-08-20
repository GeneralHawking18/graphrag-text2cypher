"""Mapper chuyển KnowledgeGraphEntity thành câu lệnh Cypher và tham số.

Tách hoàn toàn hình dạng câu lệnh Cypher khỏi Repository, và khỏi Domain Entity.
"""
import re
from typing import Any, Dict, List, Tuple

from src.features.knowledge_graph.domain.entities.graph_entity import KnowledgeGraphEntity
from src.features.knowledge_graph.domain.exceptions import InvalidGraphLabelError

# Mọi thực thể mang thêm label chung `Entity`, và `id` là DANH TÍNH duy nhất.
#
# Câu MERGE trước đây là `MERGE (n:`{label}` {id: $id})`, tức danh tính là CẶP
# (label, id). Nhưng `_EDGE_MERGE` lại MATCH theo `id` một mình. Sự bất đối xứng
# đó là một lỗi dữ liệu thật: tài liệu nguồn tả TensorFlow ở hai chunk, một lần
# như "Technology" một lần như "Framework", nên graph có HAI node "TensorFlow",
# và mỗi cạnh trỏ tới nó bị nhân đôi vì MATCH khớp cả hai.
#
# Sửa bằng cách chọn một khoá duy nhất: `id`. Label trở thành thứ CỘNG THÊM qua
# `SET n:`{label}``, nên một thực thể được tả nhiều cách sẽ mang nhiều label trên
# CÙNG một node — biểu diễn đúng của Neo4j, và trung thực hơn việc chọn bừa một
# label thắng theo kiểu ghi-sau-đè-ghi-trước.
#
# `source_files` được GỘP chứ không ghi đè: cùng một thực thể xuất hiện trong nhiều
# tài liệu, nên xuất xứ là một danh sách. `CASE` làm hai việc — bỏ qua khi nguồn
# không xác định (tránh `[null]`), và không thêm lại phần tử đã có (nạp lại cùng
# một file không nhân đôi danh sách).
_SOURCE_FILES_MERGE = """
SET {var}.source_files = CASE
    WHEN $source_file IS NULL THEN {var}.source_files
    WHEN $source_file IN coalesce({var}.source_files, []) THEN {var}.source_files
    ELSE coalesce({var}.source_files, []) + $source_file
END
"""

_NODE_MERGE = """
MERGE (n:Entity {{id: $id}})
SET n += $properties
""" + _SOURCE_FILES_MERGE.format(var="n") + """
SET n:`{label}`
"""

# `:Entity` ở hai đầu mút không chỉ để nhất quán: nó có ràng buộc UNIQUE (xem
# `Neo4jGraphRepository._connect`) nên Neo4j có index cho nó, còn MATCH không label
# buộc quét toàn bộ node.
_EDGE_MERGE = """
MATCH (source:Entity {{id: $source_id}})
MATCH (target:Entity {{id: $target_id}})
MERGE (source)-[r:`{relation}`]->(target)
SET r += $properties
""" + _SOURCE_FILES_MERGE.format(var="r")

# Label và relation type KHÔNG thể truyền qua tham số Cypher — Neo4j chỉ nhận
# tham số cho giá trị, không cho định danh. Chúng buộc phải nội suy vào chuỗi.
# Vì `node.type` / `edge.type` do LLM sinh ra, một ký tự backtick trong đó sẽ
# thoát khỏi cặp nháy `` và cho phép chèn Cypher tuỳ ý (bug #19). Whitelist
# ký tự là biện pháp duy nhất đúng ở đây.
#
# Dùng `\w` (Unicode-aware, mặc định của Python 3) thay vì `A-Za-z0-9_`:
# backtick KHÔNG phải word character nên vẫn bị loại — mức an toàn y hệt — trong
# khi chữ có dấu được giữ nguyên. Điều này quan trọng vì tài liệu nguồn là tiếng
# Việt: với whitelist ASCII, "Kiến trúc" và "Kiên trúc" đều thành "Ki_n_tr_c",
# tức hai loại thực thể khác nhau bị gộp vào cùng một label trong graph.
_UNSAFE_LABEL_CHARS = re.compile(r"[^\w]")


class Neo4jGraphMapper:
    """Chuyển đổi giữa Domain Entity và câu lệnh Cypher."""

    @staticmethod
    def sanitize_label(raw: str) -> str:
        """Chuẩn hoá label/relation về tập ký tự an toàn cho Cypher.

        Args:
            raw (str): Giá trị thô do LLM sinh ra.

        Raises:
            InvalidGraphLabelError: Nếu sau khi lọc không còn ký tự nào dùng được.

        Returns:
            str: Chuỗi chỉ gồm chữ, số và dấu gạch dưới.
        """
        cleaned = _UNSAFE_LABEL_CHARS.sub("_", raw).strip("_")
        cleaned = re.sub(r"_{2,}", "_", cleaned)
        if not cleaned:
            raise InvalidGraphLabelError(raw)
        return cleaned

    @staticmethod
    def node_statements(graph: KnowledgeGraphEntity) -> List[Tuple[str, Dict[str, Any]]]:
        """Sinh danh sách (cypher, params) để MERGE toàn bộ node.

        Args:
            graph (KnowledgeGraphEntity): Đồ thị cần lưu.

        Raises:
            InvalidGraphLabelError: Nếu `node.type` không chuẩn hoá được.

        Returns:
            List[Tuple[str, Dict[str, Any]]]: Cặp câu lệnh và tham số cho từng node.
        """
        return [
            (
                _NODE_MERGE.format(label=Neo4jGraphMapper.sanitize_label(node.type)),
                {
                    "id": node.id,
                    "properties": node.properties,
                    "source_file": node.source_file,
                },
            )
            for node in graph.nodes
        ]

    @staticmethod
    def edge_statements(graph: KnowledgeGraphEntity) -> List[Tuple[str, Dict[str, Any]]]:
        """Sinh danh sách (cypher, params) để MERGE toàn bộ edge.

        Args:
            graph (KnowledgeGraphEntity): Đồ thị cần lưu.

        Raises:
            InvalidGraphLabelError: Nếu `edge.type` không chuẩn hoá được.

        Returns:
            List[Tuple[str, Dict[str, Any]]]: Cặp câu lệnh và tham số cho từng edge.
        """
        return [
            (
                _EDGE_MERGE.format(relation=Neo4jGraphMapper.sanitize_label(edge.type)),
                {
                    "source_id": edge.source_id,
                    "target_id": edge.target_id,
                    "properties": edge.properties,
                    "source_file": edge.source_file,
                },
            )
            for edge in graph.edges
        ]
