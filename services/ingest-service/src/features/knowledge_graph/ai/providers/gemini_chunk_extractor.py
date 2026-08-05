"""Bóc tách Knowledge Graph từ văn bản bằng Gemini + LangChain structured output."""
from typing import List, Optional

from langchain.chat_models import init_chat_model
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from src.core.config import settings
from src.core.logging import logger
from src.features.knowledge_graph.ai.providers.prompts import (
    EXTRACTOR_HUMAN_PROMPT,
    EXTRACTOR_SYSTEM_PROMPT,
)
from src.features.knowledge_graph.domain.entities.graph_entity import (
    DocumentChunk,
    EdgeEntity,
    KnowledgeGraphEntity,
    NodeEntity,
)
from src.features.knowledge_graph.domain.exceptions import GraphExtractionError
from src.features.knowledge_graph.domain.interfaces.chunk_extractor import IChunkExtractor


class PydanticNode(BaseModel):
    """Schema node để ép LLM trả về JSON đúng cấu trúc."""
    id: str = Field(description="Tên thực thể, VD: Kubeflow, Model Serving")
    type: str = Field(description="Loại thực thể, VD: Technology, Concept, Process, Metric")
    description: str = Field(default="", description="Mô tả ngắn thực thể trong bối cảnh văn bản")


class PydanticEdge(BaseModel):
    """Schema edge để ép LLM trả về JSON đúng cấu trúc."""
    source_id: str = Field(description="ID thực thể nguồn (khớp với node.id)")
    target_id: str = Field(description="ID thực thể đích (khớp với node.id)")
    relation: str = Field(
        description="Quan hệ, PHẢI chọn từ danh sách đóng nêu trong system prompt "
        "(USES, PART_OF, BUILT_ON, PROVIDES, CREATED_BY, USED_FOR, SUPPORTS, REQUIRES, "
        "INTEGRATES_WITH, ALTERNATIVE_TO, IS_A, MEASURES, PRODUCES, RUNS_ON, STORES)"
    )
    description: str = Field(default="", description="Mô tả mối quan hệ")


class PydanticGraph(BaseModel):
    """Schema tổng để ép LLM trả về danh sách node và edge."""
    nodes: List[PydanticNode] = Field(default_factory=list, description="Các thực thể tìm thấy")
    edges: List[PydanticEdge] = Field(default_factory=list, description="Các mối quan hệ")


class GeminiChunkExtractor(IChunkExtractor):
    """Hiện thực IChunkExtractor bằng Gemini qua LangChain structured output."""

    def __init__(self, model_name: Optional[str] = None) -> None:
        """Khởi tạo chain prompt → LLM có structured output.

        Args:
            model_name (Optional[str]): Tên model. Mặc định lấy `settings.LLM_MODEL`.
        """
        llm = init_chat_model(model_name or settings.LLM_MODEL, temperature=0.0)
        prompt = ChatPromptTemplate.from_messages([
            ("system", EXTRACTOR_SYSTEM_PROMPT),
            ("human", EXTRACTOR_HUMAN_PROMPT),
        ])
        self.chain = prompt | llm.with_structured_output(PydanticGraph)

    async def extract(self, chunk: DocumentChunk) -> KnowledgeGraphEntity:
        """Bóc tách node và edge từ một chunk.

        Args:
            chunk (DocumentChunk): Đoạn văn bản kèm metadata.

        Raises:
            GraphExtractionError: Khi LLM thất bại. KHÔNG bao giờ trả graph rỗng
                để che lỗi — chunk rỗng thật và chunk lỗi phải phân biệt được.

        Returns:
            KnowledgeGraphEntity: Node và edge tìm thấy.
        """
        try:
            result = await self.chain.ainvoke({"text": chunk.content})
            # `with_structured_output` có thể trả `None` khi model không phát ra
            # tool call nào. Nếu để nguyên, `result.nodes` phía dưới nổ
            # `AttributeError` thô — đúng loại exception mà chuẩn kiến trúc cấm,
            # và trái với hợp đồng `Raises: GraphExtractionError` của method này.
            if result is None:
                raise GraphExtractionError("LLM không trả về structured output nào")

            # Xuất xứ đến từ metadata của chunk, không từ LLM: LLM không biết nó đang
            # đọc file nào, và không được phép bịa ra thông tin đó. Với bộ tài liệu
            # nhiều file, đây là thứ duy nhất cho phép truy một sự thật trong graph
            # về đúng tài liệu đã sinh ra nó.
            source_file = chunk.metadata.get("source_file")

            # Việc map phải nằm TRONG `try`: mọi lỗi hình dạng dữ liệu từ LLM đều
            # phải thoát ra dưới dạng GraphExtractionError, không phải lỗi thô.
            nodes = [
                NodeEntity(
                    id=n.id,
                    type=n.type,
                    properties={"description": n.description},
                    source_file=source_file,
                )
                for n in result.nodes
            ]
            edges = [
                EdgeEntity(
                    source_id=e.source_id,
                    target_id=e.target_id,
                    type=e.relation,
                    properties={"description": e.description},
                    source_file=source_file,
                )
                for e in result.edges
            ]
        except GraphExtractionError:
            raise
        except Exception as e:
            logger.error(f"[GeminiChunkExtractor] Lỗi khi bóc tách chunk: {e}")
            raise GraphExtractionError(str(e)) from e

        return KnowledgeGraphEntity(nodes=nodes, edges=edges)
