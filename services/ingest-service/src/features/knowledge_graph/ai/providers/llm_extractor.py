from typing import List, Dict, Any
from pydantic import BaseModel, Field
from langchain.chat_models import init_chat_model
from langchain_core.prompts import ChatPromptTemplate
from src.features.knowledge_graph.ai.providers.prompts import (
    EXTRACTOR_SYSTEM_PROMPT, 
    EXTRACTOR_HUMAN_PROMPT
)
from src.features.knowledge_graph.domain.entities.graph_entity import KnowledgeGraphEntity, NodeEntity, EdgeEntity
from src.core.config import settings
from src.core.logging import logger

class PydanticNode(BaseModel):
    id: str = Field(description="Tên thực thể (viết hoa chữ cái đầu hoặc nguyên bản định danh), VD: Kubeflow, Model Serving")
    type: str = Field(description="Loại thực thể, VD: Technology, Concept, Process, Metric, Framework")
    description: str = Field(default="", description="Mô tả ngắn gọn thực thể trong bối cảnh văn bản")

class PydanticEdge(BaseModel):
    source_id: str = Field(description="ID thực thể nguồn (khớp với node.id)")
    target_id: str = Field(description="ID thực thể đích (khớp với node.id)")
    relation: str = Field(description="Loại mối quan hệ giữa 2 thực thể (dạng SNAKE_CASE ngắn gọn), VD: BUILT_ON, DEPLOYS, USES, PART_OF")
    description: str = Field(default="", description="Mô tả mối quan hệ")

class PydanticGraph(BaseModel):
    """Schema Pydantic chuẩn để ép LLM trả về danh sách Node và Edge theo định dạng JSON."""
    nodes: List[PydanticNode] = Field(default_factory=list, description="Danh sách các thực thể tìm thấy")
    edges: List[PydanticEdge] = Field(default_factory=list, description="Danh sách các mối quan hệ giữa thực thể")

class GeminiGraphExtractor:
    """Class gọi Gemini với LangChain 1.x Structured Output để bóc tách Knowledge Graph."""

    def __init__(self, model_name: str = None) -> None:
        self.llm = init_chat_model(model_name or settings.LLM_MODEL, temperature=0.0)
        self.structured_llm = self.llm.with_structured_output(PydanticGraph)
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", EXTRACTOR_SYSTEM_PROMPT),
            ("human", EXTRACTOR_HUMAN_PROMPT)
        ])
        self.chain = self.prompt | self.structured_llm

    async def extract(self, text: str) -> KnowledgeGraphEntity:
        """Thực hiện gọi Gemini để bóc tách đồ thị."""
        try:
            result: PydanticGraph = await self.chain.ainvoke({"text": text})
            
            domain_nodes = [
                NodeEntity(id=n.id, type=n.type, properties={"description": n.description})
                for n in result.nodes
            ]
            domain_edges = [
                EdgeEntity(source_id=e.source_id, target_id=e.target_id, type=e.relation, properties={"description": e.description})
                for e in result.edges
            ]
            return KnowledgeGraphEntity(nodes=domain_nodes, edges=domain_edges)

        except Exception as e:
            logger.error(f"[GeminiGraphExtractor] Lỗi khi trích xuất graph: {e}")
            return KnowledgeGraphEntity(nodes=[], edges=[])
