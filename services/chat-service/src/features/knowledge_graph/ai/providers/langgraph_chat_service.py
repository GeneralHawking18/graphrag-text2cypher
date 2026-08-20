"""Hiện thực IGraphQuestionAnswerer bằng LangGraph + checkpoint MongoDB."""
import asyncio
from typing import AsyncIterator, List

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.mongodb import MongoDBSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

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
from src.features.knowledge_graph.domain.entities.cypher_query import CypherQuery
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

# `cypher_query` trong `ChatGraphState` là `CypherQuery` — value object tự validate lúc
# khởi tạo (xem `CypherQuery.__post_init__`), không phải `str`. Vì đây không phải một
# trong các kiểu "an toàn" mà `JsonPlusSerializer` biết sẵn (`langchain_core.messages.*`,
# dict/list/str/số, các kiểu nội bộ của `langgraph`, ...), mặc định permissive của nó
# (`allowed_msgpack_modules=True`) vẫn cho phép giải mã `CypherQuery` từ checkpoint
# nhưng in cảnh báo mỗi lần: "Deserializing unregistered type ... CypherQuery ... This
# will be blocked in a future version." Quan sát thật trên log server khi chạy hội thoại
# đa lượt qua Mongo. Bản `langgraph` tương lai sẽ CHẶN hẳn kiểu chưa khai báo này, lúc đó
# hội thoại đa lượt vỡ vì không đọc lại được `cypher_query` từ checkpoint cũ.
#
# Khai `CypherQuery` vào allowlist tường minh thay vì bật `LANGGRAPH_STRICT_MSGPACK=true`:
# bật cờ đó chuyển sang chế độ chỉ-cho-phép-`SAFE_MSGPACK_TYPES`, tức phải tự liệt kê lại
# toàn bộ kiểu langchain/langgraph mà state đang dùng (`HumanMessage`, `AIMessage`, ...) —
# rủi ro liệt kê thiếu, hội thoại đa lượt vỡ ngay khi thiếu một kiểu. Trong khi đó, mọi
# kiểu nằm trong `SAFE_MSGPACK_TYPES` (đọc `langgraph.checkpoint.serde._msgpack`) LUÔN được
# cho qua trước khi allowlist tường minh được xét (`_check_allowed` trong `jsonplus.py`),
# nên chỉ cần khai thêm đúng một kiểu tự định nghĩa — `CypherQuery` — là đủ, không phải
# liệt kê lại các kiểu đã an toàn sẵn.
#
# TUYỆT ĐỐI không đổi `cypher_query` sang `str` để né cảnh báo: kiểu `CypherQuery` là nơi
# duy nhất đảm bảo không có câu lệnh ghi nào lọt xuống DB (validate ngay lúc khởi tạo, kể
# cả khi đọc lại từ checkpoint — `EXT_CONSTRUCTOR_KW_ARGS` của `ormsgpack` tái tạo đối
# tượng bằng `CypherQuery(**kwargs)`, tức chạy lại `__post_init__`).
_CHECKPOINT_SERDE = JsonPlusSerializer(allowed_msgpack_modules=(CypherQuery,))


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
        self._checkpointer_cm = MongoDBSaver.from_conn_string(
            settings.MONGODB_URI, serde=_CHECKPOINT_SERDE
        )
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
