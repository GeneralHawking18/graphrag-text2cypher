"""Hiện thực IGraphSchemaProvider bằng langchain_neo4j.Neo4jGraph."""
import asyncio
from typing import Any, Dict, List

from langchain_neo4j import Neo4jGraph

from src.core.config import settings
from src.features.knowledge_graph.domain.interfaces.graph_schema_provider import (
    IGraphSchemaProvider,
)

# Label kỹ thuật, không phải khái niệm nghiệp vụ: ingest-service gắn `:Entity` cho mọi
# node để `id` làm khoá danh tính duy nhất. Nó phải bị ẩn khỏi schema đưa cho LLM —
# vừa vì nó không mang nghĩa gì để sinh Cypher, vừa vì nó khiến MỌI quan hệ bị liệt
# kê hai lần trong schema mặc định của `Neo4jGraph`.
_INTERNAL_LABELS = frozenset({"Entity"})

_LABELS_QUERY = "CALL db.labels() YIELD label RETURN label ORDER BY label"
_REL_TYPES_QUERY = (
    "CALL db.relationshipTypes() YIELD relationshipType "
    "RETURN relationshipType ORDER BY relationshipType"
)
_PROP_KEYS_QUERY = (
    "CALL db.propertyKeys() YIELD propertyKey RETURN propertyKey ORDER BY propertyKey"
)


class Neo4jSchemaProvider(IGraphSchemaProvider):
    """Bọc `Neo4jGraph` để client hạ tầng không lọt ra AI layer.

    Layer 5 (AI) được phép biết LangChain/LangGraph — đó là lý do nó tồn tại. Nhưng
    nó không được phép biết DB client. Trước đây `Neo4jGraph` xuất hiện thẳng trong
    signature của `create_chat_graph_agent` và `LangGraphChatService.__init__`.
    """

    def __init__(self) -> None:
        """Dựng client Neo4j dùng cấu hình tập trung."""
        self._graph = Neo4jGraph(
            url=settings.NEO4J_URI,
            username=settings.NEO4J_USERNAME,
            password=settings.NEO4J_PASSWORD,
        )

    async def get_schema(self) -> str:
        """Trả về schema đồ thị dạng gọn: danh sách label, quan hệ và thuộc tính.

        KHÔNG dùng `Neo4jGraph.schema`. Thuộc tính đó liệt kê mọi TỔ HỢP
        `(:Label)-[:REL]->(:Label)` thực tế có trong đồ thị, nên kích thước bùng nổ
        theo số loại quan hệ nhân số label. Đo trên đồ thị 878 node / 912 quan hệ với
        177 loại quan hệ: 2.282 dòng, 85KB, ~21.300 token — vượt hạn mức token đầu vào
        mỗi phút của một số model, và làm mỗi lượt chat mất 36 giây chỉ để model đọc
        schema.

        Ba danh sách phẳng dưới đây đủ cho việc sinh Cypher, vì prompt đã yêu cầu khớp
        thực thể bằng `id` không kèm label và dùng `-[r]-` khi không chắc tên quan hệ.
        Chúng cũng chỉ tăng theo số label + số loại quan hệ, không theo tổ hợp.

        Dùng procedure metadata (`db.labels`, `db.relationshipTypes`, `db.propertyKeys`)
        chứ không quét dữ liệu, nên thời gian không phụ thuộc số node.

        `Neo4jGraph.query` là I/O **đồng bộ**. Gọi trực tiếp trong coroutine sẽ chặn
        event loop — kể cả các request song song — nên phải qua `asyncio.to_thread`.

        Returns:
            str: Mô tả schema dạng văn bản gọn.
        """
        labels, rel_types, prop_keys = await asyncio.gather(
            self._fetch(_LABELS_QUERY, "label"),
            self._fetch(_REL_TYPES_QUERY, "relationshipType"),
            self._fetch(_PROP_KEYS_QUERY, "propertyKey"),
        )
        visible_labels = [l for l in labels if l not in _INTERNAL_LABELS]

        return (
            "Các loại thực thể (label) có trong đồ thị:\n"
            f"  {', '.join(visible_labels) or '(chưa có)'}\n"
            "\n"
            "Các loại quan hệ có trong đồ thị:\n"
            f"  {', '.join(rel_types) or '(chưa có)'}\n"
            "\n"
            "Thuộc tính có thể có trên node và quan hệ:\n"
            f"  {', '.join(prop_keys) or '(chưa có)'}\n"
            "\n"
            "Mọi node đều có thuộc tính `id` là tên thực thể, và đó là khoá định danh."
        )

    async def _fetch(self, query: str, key: str) -> List[str]:
        """Chạy một truy vấn metadata và trả về danh sách giá trị của một cột.

        Args:
            query (str): Câu Cypher gọi procedure metadata.
            key (str): Tên cột cần lấy.

        Returns:
            List[str]: Giá trị theo thứ tự database trả về.
        """
        rows: List[Dict[str, Any]] = await asyncio.to_thread(self._graph.query, query)
        return [row[key] for row in rows]
