"""Các node của LangGraph workflow trích xuất Knowledge Graph.

Mọi dependency đi qua interface ở `domain/interfaces/` — node không bao giờ
biết implementation cụ thể nào đứng sau.
"""
from typing import Any, Dict

from src.core.logging import logger
from src.features.knowledge_graph.ai.agents.langgraph.state import GraphExtractionState
from src.features.knowledge_graph.domain.entities.graph_entity import KnowledgeGraphEntity
from src.features.knowledge_graph.domain.exceptions import GraphExtractionError
from src.features.knowledge_graph.domain.interfaces.chunk_extractor import IChunkExtractor
from src.features.knowledge_graph.domain.interfaces.document_loader import IDocumentLoader
from src.features.knowledge_graph.domain.interfaces.graph_repository import IGraphRepository


async def load_and_split_node(
    state: GraphExtractionState, loader: IDocumentLoader
) -> Dict[str, Any]:
    """Node 1: Đọc tài liệu từ `source_path` và băm thành các chunk.

    Args:
        state (GraphExtractionState): State hiện tại, cần `source_path`.
        loader (IDocumentLoader): Interface tải và băm tài liệu.

    Returns:
        Dict[str, Any]: Cập nhật `chunks` và `status`.
    """
    source_path = state["source_path"]
    logger.info(f"[Node load_and_split] Đọc dữ liệu từ: {source_path}")
    chunks = await loader.load_and_split(source_path)
    return {"chunks": chunks, "status": "chunked"}


async def extract_knowledge_node(
    state: GraphExtractionState, extractor: IChunkExtractor
) -> Dict[str, Any]:
    """Node 2: Bóc tách đồ thị từ từng chunk, gộp kết quả và đếm chunk lỗi.

    Một chunk lỗi không làm mất cả batch — nhưng số chunk lỗi được đếm và đẩy
    lên tới response, nên thất bại một phần không bao giờ im lặng. Chỉ khi
    TOÀN BỘ chunk đều lỗi thì mới coi là thất bại hoàn toàn.

    Args:
        state (GraphExtractionState): State hiện tại, cần `chunks`.
        extractor (IChunkExtractor): Interface bóc tách từng chunk.

    Raises:
        GraphExtractionError: Khi mọi chunk đều thất bại.

    Returns:
        Dict[str, Any]: Cập nhật `extracted_nodes`, `extracted_edges`,
            `failed_chunks`, `status`.
    """
    chunks = state.get("chunks", [])
    logger.info(f"[Node extract_knowledge] Bắt đầu bóc tách {len(chunks)} chunks...")

    all_nodes = []
    all_edges = []
    failed_chunks = 0
    last_error: str | None = None

    for index, chunk in enumerate(chunks):
        logger.info(f"[Node extract_knowledge] Chunk {index + 1}/{len(chunks)}")
        try:
            graph_entity = await extractor.extract(chunk)
        except GraphExtractionError as e:
            failed_chunks += 1
            # `e.message` chứ không `str(e)`: `str(e)` đã có tiền tố "Lỗi bóc tách
            # đồ thị: ", và thông điệp này lại bị bọc thêm hai lần nữa
            # (GraphExtractionError rồi DocumentIngestionError). Dùng `.message`
            # cho ra một chuỗi sạch thay vì tiền tố lặp ba lần.
            last_error = e.message
            logger.error(f"[Node extract_knowledge] Chunk {index + 1} thất bại: {e}")
            continue
        all_nodes.extend(graph_entity.nodes)
        all_edges.extend(graph_entity.edges)

    if chunks and failed_chunks == len(chunks):
        # Giữ lại nguyên nhân gốc: nếu chỉ báo "toàn bộ N chunk thất bại" thì người
        # vận hành mất manh mối thật (hết quota, sai API key, timeout) và phải đi
        # đọc log để đoán. Thông điệp gốc phải đi kèm tới tận HTTP response.
        raise GraphExtractionError(
            f"Toàn bộ {failed_chunks} chunk đều bóc tách thất bại. Lỗi cuối: {last_error}"
        )

    logger.info(
        f"[Node extract_knowledge] Hoàn tất: {len(all_nodes)} nodes, "
        f"{len(all_edges)} edges, {failed_chunks} chunk lỗi."
    )
    return {
        "extracted_nodes": all_nodes,
        "extracted_edges": all_edges,
        "failed_chunks": failed_chunks,
        "status": "extracted",
    }


async def save_to_neo4j_node(
    state: GraphExtractionState, repo: IGraphRepository
) -> Dict[str, Any]:
    """Node 3: Lưu toàn bộ node và edge đã bóc tách xuống graph database.

    Args:
        state (GraphExtractionState): State hiện tại.
        repo (IGraphRepository): Interface lưu đồ thị.

    Raises:
        GraphRepositoryNotConnectedError: Khi không kết nối được database.
            Node để lỗi propagate thay vì đoán trạng thái kết nối của repo.

    Returns:
        Dict[str, Any]: Cập nhật `status`.
    """
    graph_entity = KnowledgeGraphEntity(
        nodes=state.get("extracted_nodes", []),
        edges=state.get("extracted_edges", []),
    )
    logger.info("[Node save_to_neo4j] Đang lưu đồ thị...")
    await repo.save_graph(graph_entity)
    logger.info("[Node save_to_neo4j] Lưu thành công.")
    return {"status": "saved"}
