import functools
from langgraph.graph import StateGraph, START, END
from src.features.knowledge_graph.ai.agents.langgraph.state import GraphExtractionState
from src.features.knowledge_graph.ai.agents.langgraph.nodes import (
    load_and_split_node,
    extract_knowledge_node,
    save_to_neo4j_node
)

def create_knowledge_graph_agent(loader, extractor, repo):
    """Tạo và biên dịch (compile) LangGraph Workflow cho Knowledge Graph Extraction."""
    workflow = StateGraph(GraphExtractionState)

    workflow.add_node("load_and_split", functools.partial(load_and_split_node, loader=loader))
    workflow.add_node("extract_knowledge", functools.partial(extract_knowledge_node, extractor=extractor))
    workflow.add_node("save_to_neo4j", functools.partial(save_to_neo4j_node, repo=repo))

    workflow.add_edge(START, "load_and_split")
    workflow.add_edge("load_and_split", "extract_knowledge")
    workflow.add_edge("extract_knowledge", "save_to_neo4j")
    workflow.add_edge("save_to_neo4j", END)

    return workflow.compile()
