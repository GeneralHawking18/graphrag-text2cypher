from typing import Dict, Any
from dependency_injector.wiring import inject, Provide
from src.features.knowledge_graph.ai.agents.langgraph.state import GraphExtractionState
from src.features.knowledge_graph.domain.interfaces.document_loader import IDocumentLoader
from src.features.knowledge_graph.domain.interfaces.graph_repository import IGraphRepository
from src.features.knowledge_graph.ai.providers.llm_extractor import GeminiGraphExtractor
from src.features.knowledge_graph.domain.entities.graph_entity import KnowledgeGraphEntity
from src.features.knowledge_graph.presentation.di_container import KGContainer
from src.core.logging import logger

@inject
async def load_and_split_node(
    state: GraphExtractionState,
    loader: IDocumentLoader = Provide[KGContainer.document_loader]
) -> Dict[str, Any]:
    """Node 1: Đọc tất cả file Markdown từ source_path và cắt thành các DocumentChunk."""
    source_path = state["source_path"]
    logger.info(f"[LangGraph Node: load_and_split] Bắt đầu đọc dữ liệu từ: {source_path}")
    chunks = await loader.load_and_split(source_path)
    return {"chunks": chunks, "status": "chunked"}

@inject
async def extract_knowledge_node(
    state: GraphExtractionState,
    extractor: GeminiGraphExtractor = Provide[KGContainer.graph_extractor]
) -> Dict[str, Any]:
    """Node 2: Lần lượt trích xuất đồ thị (Nodes/Edges) từ từng DocumentChunk bằng Gemini."""
    chunks = state.get("chunks", [])
    logger.info(f"[LangGraph Node: extract_knowledge] Bắt đầu trích xuất cho {len(chunks)} chunks...")

    all_nodes = []
    all_edges = []

    for i, chunk in enumerate(chunks):
        logger.info(f"[LangGraph] Processing chunk {i+1}/{len(chunks)}...")
        graph_entity = await extractor.extract(chunk.content)
        all_nodes.extend(graph_entity.nodes)
        all_edges.extend(graph_entity.edges)

    logger.info(f"[LangGraph Node: extract_knowledge] Hoàn tất trích xuất: {len(all_nodes)} nodes, {len(all_edges)} edges.")
    return {"extracted_nodes": all_nodes, "extracted_edges": all_edges, "status": "extracted"}

@inject
async def save_to_neo4j_node(
    state: GraphExtractionState,
    repo: IGraphRepository = Provide[KGContainer.graph_repository]
) -> Dict[str, Any]:
    """Node 3: Lưu toàn bộ Node và Edge đã trích xuất vào Neo4j Graph Database."""
    if repo.graph is None:
        logger.warning("[LangGraph Node: save_to_neo4j] Bỏ qua lưu Neo4j do chưa khởi động DB.")
        return {"status": "skipped_neo4j"}

    graph_entity = KnowledgeGraphEntity(
        nodes=state.get("extracted_nodes", []),
        edges=state.get("extracted_edges", [])
    )

    logger.info("[LangGraph Node: save_to_neo4j] Đang lưu đồ thị xuống Neo4j...")
    await repo.save_graph(graph_entity)
    logger.info("[LangGraph Node: save_to_neo4j] Lưu Neo4j thành công!")
    return {"status": "saved"}
