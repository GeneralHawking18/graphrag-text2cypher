"""Trạng thái của luồng trích xuất Knowledge Graph trong LangGraph."""
from typing import List, TypedDict

from src.features.knowledge_graph.domain.entities.graph_entity import (
    DocumentChunk,
    EdgeEntity,
    NodeEntity,
)


class GraphExtractionState(TypedDict):
    """State cho luồng load → extract → save.

    Attributes:
        source_path (str): Đường dẫn tài liệu đầu vào.
        chunks (List[DocumentChunk]): Các đoạn văn bản sau khi băm.
        extracted_nodes (List[NodeEntity]): Node bóc tách được.
        extracted_edges (List[EdgeEntity]): Edge bóc tách được.
        failed_chunks (int): Số chunk bóc tách thất bại.
        status (str): Trạng thái hiện tại của luồng.
    """
    source_path: str
    chunks: List[DocumentChunk]
    extracted_nodes: List[NodeEntity]
    extracted_edges: List[EdgeEntity]
    failed_chunks: int
    status: str
