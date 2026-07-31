from dataclasses import dataclass, field
from typing import Dict, Any, List

@dataclass
class NodeEntity:
    """Đại diện cho một thực thể (Node) trong đồ thị."""
    id: str
    type: str
    properties: Dict[str, Any] = field(default_factory=dict)

@dataclass
class EdgeEntity:
    """Đại diện cho một mối quan hệ (Edge) giữa 2 thực thể."""
    source_id: str
    target_id: str
    type: str
    properties: Dict[str, Any] = field(default_factory=dict)

@dataclass
class DocumentChunk:
    """Đoạn văn bản sau khi cắt, đi kèm metadata."""
    content: str
    metadata: Dict[str, Any] = field(default_factory=dict)

@dataclass
class KnowledgeGraphEntity:
    """Chứa danh sách các Node và Edge trích xuất được."""
    nodes: List[NodeEntity] = field(default_factory=list)
    edges: List[EdgeEntity] = field(default_factory=list)
