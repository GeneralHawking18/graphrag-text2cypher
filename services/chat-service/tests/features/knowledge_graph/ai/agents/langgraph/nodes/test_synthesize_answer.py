from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, AIMessageChunk

from src.features.knowledge_graph.ai.agents.langgraph.nodes.synthesize_answer import (
    synthesize_answer_node,
)


async def test_synthesize_answer_node_returns_ai_message():
    llm = GenericFakeChatModel(messages=iter([AIMessageChunk(content="Kubeflow chạy trên Kubernetes.")]))
    state = {"standalone_question": "Kubeflow chạy trên gì?", "query_result": [{"platform": "Kubernetes"}]}
    result = await synthesize_answer_node(state, llm=llm)
    assert len(result["messages"]) == 1
    assert isinstance(result["messages"][0], AIMessage)
    assert result["messages"][0].content == "Kubeflow chạy trên Kubernetes."


async def test_synthesize_answer_node_flattens_list_shaped_content_to_plain_string(list_shaped):
    llm = GenericFakeChatModel(messages=iter([
        AIMessage(content=list_shaped("Kubeflow chạy trên Kubernetes."), id="answer-1"),
    ]))
    state = {"standalone_question": "Kubeflow chạy trên gì?", "query_result": [{"platform": "Kubernetes"}]}
    result = await synthesize_answer_node(state, llm=llm)
    message = result["messages"][0]
    assert message.content == "Kubeflow chạy trên Kubernetes."
    assert isinstance(message.content, str)
    # `id` must survive verbatim — LangGraph's streaming dedupe is keyed on message.id;
    # losing it double-emits the whole answer to the client.
    assert message.id == "answer-1"
