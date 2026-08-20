"""Serde của checkpoint: `CypherQuery` phải sống sót qua msgpack mà không cảnh báo.

Không dựng service, không cần Mongo: đối tượng được test là `_CHECKPOINT_SERDE` — chính
instance mà `LangGraphChatService` truyền vào `MongoDBSaver(serde=...)`. Test nó trực tiếp
thay vì tạo lại một `JsonPlusSerializer` giống nó, vì một bản sao giống nhau không chứng
minh được gì về cấu hình đang chạy thật.
"""
import logging

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.serde import jsonplus as lg_jsonplus

from src.features.knowledge_graph.ai.providers.langgraph_chat_service import (
    _CHECKPOINT_SERDE,
)
from src.features.knowledge_graph.domain.entities.cypher_query import CypherQuery

# Logger mà `JsonPlusSerializer` dùng để cảnh báo về kiểu chưa khai báo hoặc bị chặn.
SERDE_LOGGER = "langgraph.checkpoint.serde.jsonplus"


def test_checkpoint_serde_round_trips_cypher_query_without_warning(caplog):
    """State thật đi qua `dumps_typed`/`loads_typed` phải trở về đúng kiểu, và im lặng.

    Vì sao cần khẳng định IM LẶNG, không chỉ khẳng định kiểu: `allowed_msgpack_modules`
    mặc định là permissive (`True`), và ở chế độ đó `CypherQuery` VẪN được giải mã đúng
    kiểu — chỉ kèm một dòng `logger.warning`: "Deserializing unregistered type ...
    CypherQuery ... This will be blocked in a future version." Một test chỉ kiểm
    `isinstance` sẽ xanh cả khi allowlist bị xoá khỏi `_CHECKPOINT_SERDE`, tức nó không
    chốt được gì. Cảnh báo đó đã quan sát thật trên log server khi chạy hội thoại đa lượt
    qua Mongo, và bản `langgraph` tương lai sẽ CHẶN hẳn kiểu chưa khai báo.

    TÁC DỤNG BẬC HAI của việc truyền allowlist tường minh, và là lý do chính test này tồn
    tại: nó chuyển deserializer RA KHỎI chế độ permissive. Từ lúc đó, một kiểu KHÔNG nằm
    trong allowlist không gây lỗi — `_check_allowed` trả về `False` và ext hook trả về DICT
    KWARGS THÔ (`return tup[2]`, xem `_create_msgpack_ext_hook` trong `jsonplus.py`). Nên
    bất kỳ kiểu tự định nghĩa nào được thêm vào `ChatGraphState` sau này sẽ ÂM THẦM thành
    `dict` khi đọc lại từ checkpoint, thay vì nổ ra chỗ sai. Test này là chỗ phát hiện điều
    đó: thêm kiểu mới vào state mà quên khai vào `allowed_msgpack_modules` thì mở rộng test
    này ra và nó sẽ đỏ.

    `AIMessage`/`HumanMessage` có trong state để chốt phần còn lại của lời hứa: allowlist
    tường minh KHÔNG làm hỏng các kiểu langchain/langgraph vốn đã an toàn, vì
    `SAFE_MSGPACK_TYPES` luôn được cho qua trước khi allowlist được xét.
    """
    # Hai set này dedup cảnh báo theo vòng đời PROCESS (`_warn_once`), nên một cảnh báo đã
    # phát ở test khác sẽ bị bỏ qua ở đây và làm khẳng định "im lặng" xanh một cách vô
    # nghĩa. Xoá dấu vết dedup trước khi đo.
    lg_jsonplus._warned_unregistered_types.clear()
    lg_jsonplus._warned_blocked_types.clear()

    state = {
        "messages": [
            HumanMessage(content="Ray Tune dùng để làm gì?"),
            AIMessage(content="Ray Tune dùng để tinh chỉnh siêu tham số."),
        ],
        "standalone_question": "Ray Tune dùng để làm gì?",
        "cypher_query": CypherQuery(
            text='MATCH (n {id: "Ray Tune"})-[r]-(m) RETURN n, type(r), m'
        ),
        "query_result": [{"m": "Hyperparameter Tuning"}],
        "attempt_count": 1,
        "failed_cypher": "",
        "failure_reason": "",
    }

    with caplog.at_level(logging.WARNING, logger=SERDE_LOGGER):
        type_name, payload = _CHECKPOINT_SERDE.dumps_typed(state)
        back = _CHECKPOINT_SERDE.loads_typed((type_name, payload))

    assert type_name == "msgpack"
    assert isinstance(back["cypher_query"], CypherQuery)
    assert back["cypher_query"].text == state["cypher_query"].text
    assert [type(m) for m in back["messages"]] == [HumanMessage, AIMessage]
    assert [record.getMessage() for record in caplog.records if record.name == SERDE_LOGGER] == []
