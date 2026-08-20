from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage

from src.features.knowledge_graph.ai.agents.langgraph.nodes.condense_question import (
    condense_question_node,
)
from src.features.knowledge_graph.ai.agents.langgraph.retry_policy import MAX_CYPHER_ATTEMPTS


async def test_condense_question_skips_llm_when_no_history():
    state = {"messages": [HumanMessage(content="Kubeflow là gì?")]}
    result = await condense_question_node(state, llm=None)
    assert result["standalone_question"] == "Kubeflow là gì?"


# --- Ngân sách thử lại phải được reset mỗi lượt hỏi.
# `attempt_count` và `failed_cypher` nằm trong state, và state được checkpointer lưu
# XUYÊN LƯỢT. Không reset thì lượt 2 khởi động với `attempt_count` đã bằng
# MAX_CYPHER_ATTEMPTS từ lượt 1, nên vòng thử lại chết im lặng kể từ lượt thứ hai —
# đúng loại bug mà test một lượt không bao giờ phát hiện được.


async def test_condense_question_resets_retry_budget_when_no_history():
    state = {"messages": [HumanMessage(content="Kubeflow là gì?")]}
    result = await condense_question_node(state, llm=None)
    assert result["attempt_count"] == 0
    assert result["failed_cypher"] == ""


async def test_condense_question_resets_retry_budget_on_followup_turn():
    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content="Kubeflow chạy trên nền tảng nào?"),
    ]))
    state = {
        "messages": [
            HumanMessage(content="Kubeflow là gì?"),
            AIMessage(content="Kubeflow là 1 nền tảng MLOps trên Kubernetes."),
            HumanMessage(content="còn cái đó thì sao?"),
        ],
        "attempt_count": MAX_CYPHER_ATTEMPTS,
        "failed_cypher": "MATCH (n:Sai {id: 'X'}) RETURN n",
    }
    result = await condense_question_node(state, llm=llm)
    assert result["attempt_count"] == 0
    assert result["failed_cypher"] == ""


async def test_condense_question_rewrites_followup_with_history():
    llm = GenericFakeChatModel(messages=iter([
        AIMessageChunk(content="Kubeflow chạy trên nền tảng nào?"),
    ]))
    state = {
        "messages": [
            HumanMessage(content="Kubeflow là gì?"),
            AIMessage(content="Kubeflow là 1 nền tảng MLOps trên Kubernetes."),
            HumanMessage(content="còn cái đó thì sao?"),
        ]
    }
    result = await condense_question_node(state, llm=llm)
    assert result["standalone_question"] == "Kubeflow chạy trên nền tảng nào?"


async def test_condense_question_flattens_list_shaped_content(list_shaped):
    llm = GenericFakeChatModel(messages=iter([
        AIMessage(content=list_shaped("Kubeflow chạy trên nền tảng nào?"), id="condense-1"),
    ]))
    state = {
        "messages": [
            HumanMessage(content="Kubeflow là gì?"),
            AIMessage(content="Kubeflow là 1 nền tảng MLOps trên Kubernetes."),
            HumanMessage(content="còn cái đó thì sao?"),
        ]
    }
    result = await condense_question_node(state, llm=llm)
    assert result["standalone_question"] == "Kubeflow chạy trên nền tảng nào?"
    assert isinstance(result["standalone_question"], str)
