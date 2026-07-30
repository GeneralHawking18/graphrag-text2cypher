from typing import Annotated, Any, Dict, List
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages


class ChatGraphState(TypedDict):
    """Trạng thái (State) cho luồng hỏi-đáp Text-to-Cypher đa lượt trong LangGraph."""
    messages: Annotated[list, add_messages]
    standalone_question: str
    cypher_query: str
    query_result: List[Dict[str, Any]]
