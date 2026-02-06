import json
import asyncio
import traceback
import uuid
from django.conf import settings
from langchain_openai import AzureChatOpenAI
from langchain_core.messages import BaseMessage, SystemMessage, HumanMessage, AIMessage
from langgraph.prebuilt import create_react_agent
from langGraph_workflow.tool_registry import get_all_tools, get_tool_by_name
from langGraph_workflow.prompts import ORCHESTRATOR_PROMPT
from projects.models import Project
from .state import ChatState
from .utils import get_chat_history, get_chat_history_sync
from langgraph.config import get_stream_writer


def get_llm():
    """Get LLM instance"""
    return AzureChatOpenAI(
        model="gpt-4.1-mini",
        temperature=0,
        openai_api_key=settings.AZURE_API_KEY,
        deployment_name="gpt-4.1-mini",
        azure_endpoint=settings.AZURE_ENDPOINT,
        openai_api_version="2024-12-01-preview",
        openai_api_type='azure',
    )


async def orchestration_node_async(state: ChatState) -> ChatState:
    """Orchestration node that routes queries and selects the appropriate tool."""
    try:
        # mcp_key = Project.objects.get(id=state['project_id']).mcp_key
        # if not mcp_key:
        #     state["next_action"] = "rag"
        #     return state
        llm = get_llm()
        project_id = state.get('project_id')
        try:
            mcp_tools_formatted = await get_all_tools(project_id)  # TODO: improve or cache
        except Exception as e:
            mcp_tools_formatted = []
        chat_history = await get_chat_history(state["conversation_id"]) if state.get("conversation_id") else "No conversation history."

        prompt = ORCHESTRATOR_PROMPT.format(chat_history=chat_history, mcp_tools=mcp_tools_formatted, query=state.get('query', ''))  # TODO: improve output response, try structured

        messages = [SystemMessage(content=prompt), HumanMessage(content=state.get('query', ''))]
        try:
            response = await llm.ainvoke(messages)  # Try structured output
        except Exception as e:
            state["error"] = f"Error in orchestration node LLM call: {str(e)}"
            state["next_action"] = "rag"
            return state
        decision = response.content.strip().lower()

        if decision.startswith("mcp:"):
            tool_name = decision.split(":", 1)[1].strip()
            state["next_action"] = "mcp_agent"
            state["tool_name"] = tool_name
        elif "rag" in decision:
            state["next_action"] = "rag"
        else:
            state["error"] = f"Unable to determine action: {decision}"
            state["next_action"] = "end"

    except Exception as e:
        # traceback.print_exc()
        state["error"] = f"Error in orchestration node: {str(e)}"
        state["next_action"] = "rag"

    return state


def orchestration_node(state: ChatState) -> ChatState:
    """Synchronous wrapper for the async orchestration node."""
    return asyncio.run(orchestration_node_async(state))


def route_after_mcp(state: ChatState):
    """Routes based on the next_action determined by MCP agent."""
    action = state.get("next_action", "end") if hasattr(state, 'get') else getattr(state, "next_action", "end")
    if action == "human_input":
        return "human_input"
    return "__end__"


def mcp_agent_node(state: ChatState) -> ChatState:
    """Synchronous wrapper for the async mcp_agent_node."""
    return asyncio.run(mcp_agent_node_async(state))


async def mcp_agent_node_async(state: ChatState) -> ChatState:
    """
    A focused MCP agent node that executes a single tool with specific instructions.
    """
    try:
        writer = get_stream_writer()
        writer({"t": "p", "m": "Generating response"})
        project_id = state['project_id']
        tool_name = state.get("tool_name")
        if not tool_name:
            state["error"] = "No tool was selected by the orchestrator."
            state["next_action"] = "end"
            return state

        try:
            tool = await get_tool_by_name(tool_name, project_id)
        except Exception as e:
            state["next_action"] = "rag"
            return state

        if not tool:
            state["error"] = f"The selected tool '{tool_name}' could not be found."
            state["next_action"] = "rag"
            return state

        llm = get_llm()
        tools = tool.tool_function

        if isinstance(tools, tuple):
            tools = list(tools[0]) if isinstance(tools[0], list) else list(tools)
        elif not isinstance(tools, list):
            tools = [tools]

        agent = create_react_agent(model=llm, tools=tools)

        # Get the full message history for the current session
        messages = state.get("messages", [])

        # Get the original user query that started this flow
        user_query = state.get("query", "")

        chat_history = await get_chat_history_sync(state.get("conversation_id")) or "No conversation history."

        # Dynamically select the prompt from the registry and format it.
        system_prompt = tool.prompt_template.format(user_query=user_query, chat_history=chat_history, mcp_tools=f"- **{tool.name}**: {tool.description}")  # Describe the single tool being used

        # The agent input combines the system prompt with the full message history of the current turn
        agent_input = {"messages": [SystemMessage(content=system_prompt)] + messages}
        try:
            result = await agent.ainvoke(agent_input, config={"recursion_limit": 50})
        except Exception as e:
            if "Recursion limit" in str(e):
                state["error"] = "Agent reached maximum steps without a final answer. It might be looping."
                state["next_action"] = "end"
                return state
            raise e
        # refresh_token_hook(result, project_id)

        full_response = result["messages"][-1].content
        print(f"🤖 Agent Response: {full_response}")

        # Check if any tools were actually called in this interaction
        # tool_calls_made = any(hasattr(msg, 'tool_calls') and msg.tool_calls for msg in result["messages"])

        # task_completed = (
        #     tool_calls_made or
        #     any(indicator in full_response.lower() for indicator in completion_indicators)
        # )

        # Check for explicit next action instructions in response
        clean_message = full_response
        if "next_action: human_input" in full_response.lower():
            parts = full_response.split("next_action: human_input")
            clean_message = parts[0].strip()
            next_action = "human_input"
        elif "next_action: end" in full_response.lower():
            parts = full_response.split("next_action: end")
            clean_message = parts[0].strip()
            next_action = "end"
        # elif task_completed:
        #     # Task is complete, end the conversation
        #     next_action = "end"
        #     state["answer"] = clean_message
        else:
            # Need more information from user
            next_action = "human_input"

        # print(f"🎯 Next Action: {next_action}, Task Completed: {task_completed}")

        state["messages"].append(AIMessage(content=clean_message))
        state["next_action"] = next_action

    except Exception as e:
        traceback.print_exc()
        state["error"] = f"Error in MCP agent node: {str(e)}"
        state["next_action"] = "end"

    return state


def human_input_node(state: ChatState) -> ChatState:
    """Marks state as needing human input without using interrupt"""
    # Get the AI's question from the last message
    last_ai_message = state["messages"][-1]
    ai_question = last_ai_message.content

    print(f"💬 Human Input Node - Question: {ai_question}")

    # Set flags for the API to detect human input is needed
    state["needs_human_input"] = True
    state["answer"] = ai_question
    state["next_action"] = "human_input"

    return state
