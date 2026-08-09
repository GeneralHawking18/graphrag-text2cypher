"""Dựng và biên dịch LangGraph workflow hỏi-đáp Text-to-Cypher đa lượt."""
import functools

from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, START, StateGraph

from src.features.knowledge_graph.ai.agents.langgraph.chat_nodes import (
    generate_cypher_node,
    synthesize_answer_node,
)
from src.features.knowledge_graph.ai.agents.langgraph.chat_state import ChatGraphState
from src.features.knowledge_graph.ai.agents.langgraph.nodes import (
    condense_question_node,
    execute_cypher_node,
)
from src.features.knowledge_graph.ai.agents.langgraph.retry_policy import (
    GIVE_UP,
    RETRY,
    decide_after_execute,
)
from src.features.knowledge_graph.domain.interfaces.graph_schema_provider import (
    IGraphSchemaProvider,
)
from src.features.knowledge_graph.domain.interfaces.read_only_graph_query import (
    IReadOnlyGraphQuery,
)


def create_chat_graph_agent(
    llm: BaseChatModel,
    schema_provider: IGraphSchemaProvider,
    read_only_service: IReadOnlyGraphQuery,
    checkpointer=None,
):
    """Tạo và biên dịch workflow condense → generate → execute → synthesize.

    Args:
        llm (BaseChatModel): Model dùng cho cả bốn node.
        schema_provider (IGraphSchemaProvider): Interface lấy schema đồ thị. Trước đây
            tham số này là `Neo4jGraph` — một DB client lọt vào signature của layer AI.
        read_only_service (IReadOnlyGraphQuery): Interface truy vấn chỉ-đọc.
        checkpointer: Checkpointer LangGraph để nhớ hội thoại giữa các lượt. `None`
            nghĩa là không nhớ.

    Returns:
        CompiledStateGraph: Workflow đã biên dịch.
    """
    workflow = StateGraph(ChatGraphState)

    workflow.add_node("condense_question", functools.partial(condense_question_node, llm=llm))
    workflow.add_node(
        "generate_cypher",
        functools.partial(generate_cypher_node, llm=llm, schema_provider=schema_provider),
    )
    workflow.add_node(
        "execute_cypher",
        functools.partial(execute_cypher_node, read_only_service=read_only_service),
    )
    workflow.add_node("synthesize_answer", functools.partial(synthesize_answer_node, llm=llm))

    workflow.add_edge(START, "condense_question")
    workflow.add_edge("condense_question", "generate_cypher")
    workflow.add_edge("generate_cypher", "execute_cypher")
    # Không phải cạnh thẳng: query trả 0 dòng thì quay lại sinh Cypher một lần nữa, kèm
    # câu đã thất bại làm phản hồi. Rẽ nhánh có điều kiện như thế này là lý do dùng
    # StateGraph — luồng thẳng bốn node thì một chain thường cũng làm được.
    #
    # `decide_after_execute` trả về NHÃN, không phải tên node; ánh xạ nhãn sang node thật
    # nằm ở đây. Nhờ vậy chèn thêm node vào nhánh thử lại không phải sửa `retry_policy`.
    workflow.add_conditional_edges(
        "execute_cypher",
        decide_after_execute,
        {RETRY: "generate_cypher", GIVE_UP: "synthesize_answer"},
    )
    workflow.add_edge("synthesize_answer", END)

    return workflow.compile(checkpointer=checkpointer)
