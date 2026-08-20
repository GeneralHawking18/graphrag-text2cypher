"""Domain entity mô tả Knowledge Graph và tài liệu nguồn."""
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional

@dataclass
class NodeEntity:
    """Một thực thể (node) trong đồ thị.

    Attributes:
        id (str): Định danh thực thể, do LLM sinh ra từ văn bản.
        type (str): Loại thực thể, dùng làm label trong graph database.
        properties (Dict[str, Any]): Thuộc tính bổ sung, VD `description`.
        source_file (Optional[str]): File tài liệu mà thực thể này được bóc ra từ đó.
            Là trường riêng chứ không nhét vào `properties`, vì `properties` được ghi
            đè bằng `SET n += $properties` — thực thể xuất hiện trong 10 file sẽ chỉ
            còn dấu vết của file cuối. Xuất xứ phải được GỘP, không phải ghi đè.
            `None` nghĩa là nguồn không xác định.
    """
    id: str
    type: str
    properties: Dict[str, Any] = field(default_factory=dict)
    source_file: Optional[str] = None

@dataclass
class EdgeEntity:
    """Một mối quan hệ (edge) giữa hai thực thể.

    Attributes:
        source_id (str): ID thực thể nguồn, khớp với `NodeEntity.id`.
        target_id (str): ID thực thể đích, khớp với `NodeEntity.id`.
        type (str): Loại quan hệ, dùng làm relationship type.
        properties (Dict[str, Any]): Thuộc tính bổ sung.
        source_file (Optional[str]): File tài liệu mà quan hệ này được bóc ra từ đó.
            Xem `NodeEntity.source_file` để biết vì sao không nằm trong `properties`.
    """
    source_id: str
    target_id: str
    type: str
    properties: Dict[str, Any] = field(default_factory=dict)
    source_file: Optional[str] = None

@dataclass
class DocumentChunk:
    """Một đoạn văn bản sau khi băm, kèm metadata.

    Attributes:
        content (str): Nội dung văn bản.
        metadata (Dict[str, Any]): Metadata như header và `source_file`.
    """
    content: str
    metadata: Dict[str, Any] = field(default_factory=dict)

@dataclass
class KnowledgeGraphEntity:
    """Tập hợp node và edge bóc tách được.

    Attributes:
        nodes (List[NodeEntity]): Các thực thể.
        edges (List[EdgeEntity]): Các mối quan hệ.
    """
    nodes: List[NodeEntity] = field(default_factory=list)
    edges: List[EdgeEntity] = field(default_factory=list)
