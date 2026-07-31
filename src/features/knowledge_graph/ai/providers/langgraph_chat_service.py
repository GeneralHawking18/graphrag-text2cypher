from typing import Any, AsyncIterator, Dict, List
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_neo4j import Neo4jGraph
from langgraph.checkpoint.mongodb import MongoDBSaver
from src.core.config import settings
from src.core.logging import logger
from src.features.knowledge_graph.ai.agents.langgraph.chat_graph import create_chat_graph_agent
from src.features.knowledge_graph.domain.interfaces.graph_qa_service import IGraphQAService
from src.features.knowledge_graph.domain.interfaces.read_only_graph_query import IReadOnlyGraphQuery
from src.features.knowledge_graph.domain.exceptions import GraphQueryError


class LangGraphChatService(IGraphQAService):
    """Chat QA service dùng LangGraph state machine + checkpoint Mongo cho bộ nhớ hội thoại.

    Lưu ý: bản `langgraph-checkpoint-mongodb` được cài (>=0.4.0) không còn cung cấp
    `AsyncMongoDBSaver` (module `langgraph.checkpoint.mongodb.aio` đã bị gỡ) — chỉ còn
    `MongoDBSaver` với các phương thức async (`aget_tuple`, `aput`, ...) chạy sync qua
    thread executor nội bộ. `from_conn_string` do đó là một sync `@contextmanager`, nên
    ta mở nó bằng `__enter__()` thường (không `await`), không phải `__aenter__()`.
    """

    def __init__(self, llm: BaseChatModel, qa_graph: Neo4jGraph, read_only_service: IReadOnlyGraphQuery) -> None:
        self._llm = llm
        self._qa_graph = qa_graph
        self._read_only_service = read_only_service
        self._checkpointer_cm = MongoDBSaver.from_conn_string(settings.MONGODB_URI)
        self._checkpointer = None
        self._agent = None

    async def _ensure_agent(self):
        # Mở checkpointer Mongo một lần, sống theo vòng đời của process (không gọi __exit__
        # tường minh — chấp nhận được vì service này là singleton sống suốt vòng đời app,
        # giống connection pool). Không có `await` nào giữa kiểm tra `is None` và gán, nên
        # hai lệnh gọi `stream_answer` đồng thời không thể chen ngang nhau ở đây.
        if self._agent is None:
            self._checkpointer = self._checkpointer_cm.__enter__()
            self._agent = create_chat_graph_agent(
                llm=self._llm,
                qa_graph=self._qa_graph,
                read_only_service=self._read_only_service,
                checkpointer=self._checkpointer,
            )
        return self._agent

    async def stream_answer(self, thread_id: str, question: str) -> AsyncIterator[Dict[str, Any]]:
        config = {"configurable": {"thread_id": thread_id}}
        try:
            agent = await self._ensure_agent()
            async for chunk, meta in agent.astream(
                {"messages": [HumanMessage(content=question)]},
                config,
                stream_mode="messages",
            ):
                if meta.get("langgraph_node") == "synthesize_answer" and chunk.content:
                    yield {"type": "token", "content": chunk.content}

            final_state = await agent.aget_state(config)
            values = final_state.values or {}
            yield {
                "type": "citation",
                "cypher_query": values.get("cypher_query", ""),
                "query_result": values.get("query_result", []),
            }
            yield {"type": "done"}
        except GraphQueryError as e:
            logger.error(f"[LangGraphChatService] Lỗi truy vấn: {e}")
            yield {"type": "error", "message": str(e)}
        except Exception as e:
            logger.error(f"[LangGraphChatService] Lỗi không xác định: {e}")
            yield {"type": "error", "message": "Đã xảy ra lỗi khi xử lý câu hỏi."}

    async def get_history(self, thread_id: str) -> List[Dict[str, Any]]:
        agent = await self._ensure_agent()
        config = {"configurable": {"thread_id": thread_id}}
        state = await agent.aget_state(config)
        messages = (state.values or {}).get("messages", [])
        return [{"role": m.type, "content": m.content} for m in messages]
