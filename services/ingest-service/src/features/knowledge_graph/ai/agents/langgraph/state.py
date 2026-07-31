from typing import List, TypedDict, Annotated
import operator
from src.features.knowledge_graph.domain.entities.graph_entity import DocumentChunk, NodeEntity, EdgeEntity

class GraphExtractionState(TypedDict):
    """Trạng thái (State) quản lý luồng trích xuất Knowledge Graph trong LangGraph 1.x."""
    source_path: str
    chunks: List[DocumentChunk]
    extracted_nodes: Annotated[List[NodeEntity], operator.add]
    extracted_edges: Annotated[List[EdgeEntity], operator.add]
    status: str
