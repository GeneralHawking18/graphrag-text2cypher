"""Mapper chuyển KnowledgeGraphEntity thành câu lệnh Cypher và tham số.

Tách hoàn toàn hình dạng câu lệnh Cypher khỏi Repository, và khỏi Domain Entity.
"""
import re
from typing import Any, Dict, List, Tuple

from src.features.knowledge_graph.domain.entities.graph_entity import KnowledgeGraphEntity
from src.features.knowledge_graph.domain.exceptions import InvalidGraphLabelError

_NODE_MERGE = """
MERGE (n:`{label}` {{id: $id}})
SET n += $properties
"""

_EDGE_MERGE = """
MATCH (source {{id: $source_id}})
MATCH (target {{id: $target_id}})
MERGE (source)-[r:`{relation}`]->(target)
SET r += $properties
"""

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
                {"id": node.id, "properties": node.properties},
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
                },
            )
            for edge in graph.edges
        ]
