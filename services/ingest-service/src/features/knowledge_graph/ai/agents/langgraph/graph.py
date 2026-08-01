"""Dựng và biên dịch LangGraph workflow trích xuất Knowledge Graph."""
import functools

from langgraph.graph import END, START, StateGraph

from src.features.knowledge_graph.ai.agents.langgraph.nodes import (
    extract_knowledge_node,
    load_and_split_node,
    save_to_neo4j_node,
)
from src.features.knowledge_graph.ai.agents.langgraph.state import GraphExtractionState
from src.features.knowledge_graph.domain.interfaces.chunk_extractor import IChunkExtractor
from src.features.knowledge_graph.domain.interfaces.document_loader import IDocumentLoader
from src.features.knowledge_graph.domain.interfaces.graph_repository import IGraphRepository


def create_knowledge_graph_agent(
    loader: IDocumentLoader,
    extractor: IChunkExtractor,
    repo: IGraphRepository,
):
    """Tạo và biên dịch workflow load → extract → save.

    Args:
        loader (IDocumentLoader): Interface tải và băm tài liệu.
        extractor (IChunkExtractor): Interface bóc tách đồ thị từng chunk.
        repo (IGraphRepository): Interface lưu đồ thị.

    Returns:
        CompiledStateGraph: Workflow đã biên dịch, gọi qua `ainvoke`.
    """
    workflow = StateGraph(GraphExtractionState)

    workflow.add_node("load_and_split", functools.partial(load_and_split_node, loader=loader))
    workflow.add_node("extract_knowledge", functools.partial(extract_knowledge_node, extractor=extractor))
    workflow.add_node("save_to_neo4j", functools.partial(save_to_neo4j_node, repo=repo))

    workflow.add_edge(START, "load_and_split")
    workflow.add_edge("load_and_split", "extract_knowledge")
    workflow.add_edge("extract_knowledge", "save_to_neo4j")
    workflow.add_edge("save_to_neo4j", END)

    return workflow.compile()
