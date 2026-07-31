from typing import List, Dict, Any
from langchain_neo4j import Neo4jGraph
from src.features.knowledge_graph.domain.entities.graph_entity import KnowledgeGraphEntity
from src.features.knowledge_graph.domain.interfaces.graph_repository import IGraphRepository
from src.core.config import settings
from src.core.logging import logger

class Neo4jGraphRepository(IGraphRepository):
    """Repository kết nối Neo4j sử dụng gói chuyên dụng langchain-neo4j (LangChain 1.x)."""

    def __init__(self) -> None:
        try:
            self.graph = Neo4jGraph(
                url=settings.NEO4J_URI,
                username=settings.NEO4J_USERNAME,
                password=settings.NEO4J_PASSWORD
            )
            logger.info("[Neo4jRepository] Kết nối Neo4j thành công.")
        except Exception as e:
            logger.warning(f"[Neo4jRepository] Chưa thể kết nối Neo4j: {e}")
            self.graph = None

    async def save_graph(self, graph_entity: KnowledgeGraphEntity) -> None:
        """Lưu danh sách Node và Edge vào Neo4j bằng câu lệnh Cypher MERGE chuẩn tối ưu."""
        if not self.graph:
            raise RuntimeError("Neo4j client chưa được kết nối!")

        # 1. Tạo Node với MERGE (tránh trùng lặp)
        for node in graph_entity.nodes:
            cypher = f"""
            MERGE (n:`{node.type}` {{id: $id}})
            SET n += $properties
            """
            params = {"id": node.id, "properties": node.properties}
            self.graph.query(cypher, params)

        # 2. Tạo Edge với MERGE
        for edge in graph_entity.edges:
            cypher = f"""
            MATCH (source {{id: $source_id}})
            MATCH (target {{id: $target_id}})
            MERGE (source)-[r:`{edge.type}`]->(target)
            SET r += $properties
            """
            params = {
                "source_id": edge.source_id,
                "target_id": edge.target_id,
                "properties": edge.properties
            }
            self.graph.query(cypher, params)

        logger.info(f"[Neo4jRepository] Đã MERGE {len(graph_entity.nodes)} nodes và {len(graph_entity.edges)} edges vào Neo4j.")

    async def execute_query(self, query: str, parameters: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        """Thực thi Cypher query trực tiếp trên Neo4j."""
        if not self.graph:
            raise RuntimeError("Neo4j client chưa được kết nối!")
        return self.graph.query(query, parameters or {})
