
from typing import Any, Optional, List, TypedDict, Annotated
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class ChatState(TypedDict):
    query: str
    messages: Annotated[List[BaseMessage], add_messages]
    error: Optional[str]
    next_action: str
    conversation_id: str
    answer: Optional[str]
    project_id: str
    name: str
    thread_id: Optional[str]
    # Human input handling
    needs_human_input: Optional[bool]
    ai_question: Optional[str]

    # # MCP parameters
    # github_owner: Optional[str]
    # github_repo: Optional[str]
    # github_token: Optional[str]
    # aws_access_key_id: Optional[str]
    # aws_secret_access_key: Optional[str]
    # aws_session_token: Optional[str]

    # Legacy fields for backward compatibility
    intent: Optional[str]
    category: Any
    docs: Any
    chat_history: Optional[str]
    user_email: Optional[str]
    parameters: Optional[dict]
    tool_name: Optional[str]  # Added to store the selected tool name
