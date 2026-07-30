from langgraph.graph import StateGraph, START, END
from src.features.knowledge_graph.ai.agents.langgraph.state import GraphExtractionState
from src.features.knowledge_graph.ai.agents.langgraph.nodes import (
    load_and_split_node,
    extract_knowledge_node,
    save_to_neo4j_node
)

def create_knowledge_graph_agent():
    """Tạo và biên dịch (compile) LangGraph Workflow cho Knowledge Graph Extraction."""
    workflow = StateGraph(GraphExtractionState)

    # Thêm các Node vào đồ thị xử lý
    workflow.add_node("load_and_split", load_and_split_node)
    workflow.add_node("extract_knowledge", extract_knowledge_node)
    workflow.add_node("save_to_neo4j", save_to_neo4j_node)

    # Nối các Cạnh (Edges) điều hướng luồng
    workflow.add_edge(START, "load_and_split")
    workflow.add_edge("load_and_split", "extract_knowledge")
    workflow.add_edge("extract_knowledge", "save_to_neo4j")
    workflow.add_edge("save_to_neo4j", END)

    # Biên dịch LangGraph app
    app = workflow.compile()
    return app
