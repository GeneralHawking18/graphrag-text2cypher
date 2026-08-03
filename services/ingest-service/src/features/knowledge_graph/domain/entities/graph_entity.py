"""Domain entity mô tả Knowledge Graph và tài liệu nguồn."""
from dataclasses import dataclass, field
from typing import Dict, Any, List

@dataclass
class NodeEntity:
    """Một thực thể (node) trong đồ thị.

    Attributes:
        id (str): Định danh thực thể, do LLM sinh ra từ văn bản.
        type (str): Loại thực thể, dùng làm label trong graph database.
        properties (Dict[str, Any]): Thuộc tính bổ sung, VD `description`.
    """
    id: str
    type: str
    properties: Dict[str, Any] = field(default_factory=dict)

@dataclass
class EdgeEntity:
    """Một mối quan hệ (edge) giữa hai thực thể.

    Attributes:
        source_id (str): ID thực thể nguồn, khớp với `NodeEntity.id`.
        target_id (str): ID thực thể đích, khớp với `NodeEntity.id`.
        type (str): Loại quan hệ, dùng làm relationship type.
        properties (Dict[str, Any]): Thuộc tính bổ sung.
    """
    source_id: str
    target_id: str
    type: str
    properties: Dict[str, Any] = field(default_factory=dict)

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
