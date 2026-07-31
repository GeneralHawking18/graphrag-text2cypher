import functools
from langgraph.graph import StateGraph, START, END
from langchain_core.language_models import BaseChatModel
from langchain_neo4j import Neo4jGraph
from src.features.knowledge_graph.ai.agents.langgraph.chat_state import ChatGraphState
from src.features.knowledge_graph.ai.agents.langgraph.chat_nodes import (
    condense_question_node,
    generate_cypher_node,
    execute_cypher_node,
    synthesize_answer_node,
)
from src.features.knowledge_graph.domain.interfaces.read_only_graph_query import IReadOnlyGraphQuery


def create_chat_graph_agent(
    llm: BaseChatModel,
    qa_graph: Neo4jGraph,
    read_only_service: IReadOnlyGraphQuery,
    checkpointer=None,
):
    """Tạo và biên dịch LangGraph Workflow cho luồng hỏi-đáp Text-to-Cypher đa lượt."""
    workflow = StateGraph(ChatGraphState)

    workflow.add_node("condense_question", functools.partial(condense_question_node, llm=llm))
    workflow.add_node("generate_cypher", functools.partial(generate_cypher_node, llm=llm, graph=qa_graph))
    workflow.add_node("execute_cypher", functools.partial(execute_cypher_node, read_only_service=read_only_service))
    workflow.add_node("synthesize_answer", functools.partial(synthesize_answer_node, llm=llm))

    workflow.add_edge(START, "condense_question")
    workflow.add_edge("condense_question", "generate_cypher")
    workflow.add_edge("generate_cypher", "execute_cypher")
    workflow.add_edge("execute_cypher", "synthesize_answer")
    workflow.add_edge("synthesize_answer", END)

    return workflow.compile(checkpointer=checkpointer)
