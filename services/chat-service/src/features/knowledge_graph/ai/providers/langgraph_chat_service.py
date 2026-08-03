"""Hiện thực IGraphQuestionAnswerer bằng LangGraph + checkpoint MongoDB."""
import asyncio
from typing import AsyncIterator, List

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.mongodb import MongoDBSaver

from src.core.config import settings
from src.core.logging import logger
from src.features.knowledge_graph.ai.agents.langgraph.chat_graph import create_chat_graph_agent
from src.features.knowledge_graph.domain.entities.chat_event import (
    ChatEvent,
    CitationEvent,
    DoneEvent,
    ErrorEvent,
    TokenEvent,
)
from src.features.knowledge_graph.domain.entities.chat_message import ChatMessage
from src.features.knowledge_graph.domain.exceptions import GraphQueryError
from src.features.knowledge_graph.domain.interfaces.graph_question_answerer import (
    IGraphQuestionAnswerer,
)
from src.features.knowledge_graph.domain.interfaces.graph_schema_provider import (
    IGraphSchemaProvider,
)
from src.features.knowledge_graph.domain.interfaces.read_only_graph_query import (
    IReadOnlyGraphQuery,
)


class LangGraphChatService(IGraphQuestionAnswerer):
    """Chat QA service dùng LangGraph state machine + checkpoint Mongo cho bộ nhớ hội thoại.

    Lưu ý: bản `langgraph-checkpoint-mongodb` được cài (>=0.4.0) không còn cung cấp
    `AsyncMongoDBSaver` (module `langgraph.checkpoint.mongodb.aio` đã bị gỡ) — chỉ còn
    `MongoDBSaver` với các phương thức async (`aget_tuple`, `aput`, ...) chạy sync qua
    thread executor nội bộ. `from_conn_string` do đó là một sync `@contextmanager`, nên
    ta mở nó bằng `__enter__()` thường (không phải `__aenter__()`), và tự đẩy lệnh gọi
    đó ra thread pool qua `asyncio.to_thread` (xem `_ensure_agent`) để không chặn event
    loop bằng I/O đồng bộ của pymongo.
    """

    def __init__(
        self,
        llm: BaseChatModel,
        schema_provider: IGraphSchemaProvider,
        read_only_service: IReadOnlyGraphQuery,
    ) -> None:
        """Khởi tạo service.

        Args:
            llm (BaseChatModel): Model dùng cho các node.
            schema_provider (IGraphSchemaProvider): Interface lấy schema đồ thị.
            read_only_service (IReadOnlyGraphQuery): Interface truy vấn chỉ-đọc.
        """
        self._llm = llm
        self._schema_provider = schema_provider
        self._read_only_service = read_only_service
        self._checkpointer_cm = MongoDBSaver.from_conn_string(settings.MONGODB_URI)
        self._checkpointer = None
        self._agent = None
        # Chỉ cần cho lần khởi tạo đầu tiên: bảo vệ đoạn có `await` (mở checkpointer trong
        # thread riêng) khỏi bị hai lệnh gọi đầu tiên chạy đồng thời cùng khởi tạo trùng lặp.
        self._init_lock = asyncio.Lock()

    async def _ensure_agent(self):
        """Mở checkpointer và dựng agent một lần, dùng lại cho các lượt sau.

        Returns:
            CompiledStateGraph: Agent đã biên dịch, gắn checkpointer Mongo.
        """
        # Mở checkpointer Mongo một lần, sống theo vòng đời của process (không gọi __exit__
        # tường minh — chấp nhận được vì service này là singleton sống suốt vòng đời app,
        # giống connection pool).
        #
        # `MongoDBSaver.from_conn_string(...).__enter__()` thực hiện I/O đồng bộ (kết nối
        # pymongo + `_create_saver_indexes` gọi `list_indexes()`/`create_index()` trên cả hai
        # collection). Chạy trực tiếp trong coroutine này sẽ chặn (block) toàn bộ event loop —
        # kể cả các request khác đang chạy — trong lúc chờ Mongo. Dùng `asyncio.to_thread` để
        # đẩy việc này ra thread pool, không chặn loop.
        #
        # Vì bước trên có `await`, việc kiểm tra `self._agent is None` và gán không còn là một
        # khối nguyên tử nữa — hai lệnh gọi đầu tiên chạy đồng thời có thể cùng vượt qua kiểm
        # tra rồi cùng mở checkpointer. `_init_lock` (double-checked locking) ngăn việc đó mà
        # không phải khoá các lệnh gọi sau này (khi `_agent` đã sẵn sàng, không cần vào lock).
        if self._agent is None:
            async with self._init_lock:
                if self._agent is None:
                    self._checkpointer = await asyncio.to_thread(self._checkpointer_cm.__enter__)
                    self._agent = create_chat_graph_agent(
                        llm=self._llm,
                        schema_provider=self._schema_provider,
                        read_only_service=self._read_only_service,
                        checkpointer=self._checkpointer,
                    )
        return self._agent

    async def stream_answer(self, thread_id: str, question: str) -> AsyncIterator[ChatEvent]:
        """Trả lời câu hỏi dạng streaming, phát ra typed event.

        Args:
            thread_id (str): Định danh phiên hội thoại.
            question (str): Câu hỏi tự nhiên.

        Yields:
            ChatEvent: `TokenEvent` nhiều lần, rồi `CitationEvent`, rồi `DoneEvent`.
                Hoặc `ErrorEvent` nếu thất bại.
        """
        config = {"configurable": {"thread_id": thread_id}}
        try:
            agent = await self._ensure_agent()
            async for chunk, meta in agent.astream(
                {"messages": [HumanMessage(content=question)]},
                config,
                stream_mode="messages",
            ):
                if meta.get("langgraph_node") == "synthesize_answer" and chunk.text:
                    yield TokenEvent(content=chunk.text)

            final_state = await agent.aget_state(config)
            values = final_state.values or {}
            # `cypher_query` là `CypherQuery` chứ không phải str, và có thể vắng nếu
            # luồng dừng sớm — nên phải lấy `.text` một cách phòng thủ.
            cypher = values.get("cypher_query")
            yield CitationEvent(
                query=cypher.text if cypher is not None else "",
                rows=values.get("query_result", []),
            )
            yield DoneEvent()
        except GraphQueryError as e:
            logger.error(f"[LangGraphChatService] Lỗi truy vấn: {e}")
            yield ErrorEvent(message=str(e))
        except Exception as e:
            logger.error(f"[LangGraphChatService] Lỗi không xác định: {e}")
            yield ErrorEvent(message="Đã xảy ra lỗi khi xử lý câu hỏi.")

    async def get_history(self, thread_id: str) -> List[ChatMessage]:
        """Lấy lại lịch sử hội thoại từ checkpoint Mongo.

        Args:
            thread_id (str): Định danh phiên hội thoại.

        Returns:
            List[ChatMessage]: Lịch sử theo thứ tự thời gian.
        """
        agent = await self._ensure_agent()
        config = {"configurable": {"thread_id": thread_id}}
        state = await agent.aget_state(config)
        messages = (state.values or {}).get("messages", [])
        # `.text` (không phải `.content`) đảm bảo client luôn nhận chuỗi phẳng, kể cả khi
        # message được lưu với content dạng list content-block (Gemini) thay vì string.
        return [ChatMessage(role=m.type, content=m.text) for m in messages]
