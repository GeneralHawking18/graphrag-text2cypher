"""Implementation of IGraphQAService using LangChain and Neo4j."""
from langchain_neo4j import Neo4jGraph, GraphCypherQAChain
from src.core.config import settings
from src.core.logging import logger
from src.features.knowledge_graph.domain.interfaces.graph_qa_service import IGraphQAService
from src.features.knowledge_graph.domain.exceptions import GraphQueryError
from langchain.chat_models import init_chat_model

class LangchainGraphQAService(IGraphQAService):
    """Langchain adapter cho Graph QA."""
    
    def __init__(self) -> None:
        try:
            self.graph = Neo4jGraph(
                url=settings.NEO4J_URI,
                username=settings.NEO4J_USERNAME,
                password=settings.NEO4J_PASSWORD
            )
            self.llm = init_chat_model(settings.LLM_MODEL, temperature=0.0)
            self.chain = GraphCypherQAChain.from_llm(
                llm=self.llm,
                graph=self.graph,
                verbose=True,
                allow_dangerous_requests=True
            )
        except Exception as e:
            logger.error(f"[LangchainGraphQAService] Lỗi khi khởi tạo: {e}")
            self.chain = None

    async def ask_question(self, question: str) -> str:
        """Thực hiện hỏi đáp đồ thị."""
        if not self.chain:
            raise GraphQueryError("Dịch vụ QA chưa được khởi tạo thành công do lỗi kết nối.")
            
        try:
            result = await self.chain.ainvoke({"query": question})
            return result.get("result", "Không tìm thấy thông tin phù hợp trong Knowledge Graph.")

        except Exception as e:
            logger.error(f"[LangchainGraphQAService] Lỗi khi truy vấn đồ thị: {e}")
            raise GraphQueryError(str(e)) from e
