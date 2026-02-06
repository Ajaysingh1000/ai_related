import asyncio
from dataclasses import dataclass
from typing import Callable, Any, List, Dict
from langchain_core.tools import StructuredTool
from langGraph_workflow.prompts import GENERIC_MCP_PROMPT, AWS_DOCS_MCP_PROMPT, AWS_COST_MCP_PROMPT

from .aws_knowledge_client import AWSKnowledgeClient


@dataclass
class Tool:
    name: str
    description: str
    tool_function: Callable[..., Any]
    prompt_template: str = GENERIC_MCP_PROMPT


# Cache for tools to avoid re-calculating.
_tool_cache: List[Tool] = []
_tool_map_cache: dict[str, Tool] = {}


def _get_aws_knowledge_tools(aws_credentials: dict = None) -> List[Tool]:
    """Extracts tools from the AWS Knowledge client."""
    client = AWSKnowledgeClient()

    # Create wrappers to pass credentials
    async def search_wrapper(search_phrase: str, limit: int = 2):
        return await client.search_documentation(search_phrase, limit, aws_credentials)

    async def read_wrapper(url: str, max_length: int = 5000, start_index: int = 0):
        return await client.read_documentation(url, max_length, start_index, aws_credentials)

    async def recommend_wrapper(url: str, limit: int = 2):
        return await client.recommend(url, limit, aws_credentials)

    search_tool = StructuredTool.from_function(coroutine=search_wrapper, name="search_documentation", description="Searches AWS documentation using a search phrase.")
    read_tool = StructuredTool.from_function(coroutine=read_wrapper, name="read_documentation", description="Reads a specific piece of AWS documentation by its URL.")
    recommend_tool = StructuredTool.from_function(coroutine=recommend_wrapper, name="recommend", description="Recommends related AWS documentation based on a documentation URL.")

    return [
        Tool(name="search_documentation", description="Searches AWS documentation using a search phrase.", tool_function=search_tool, prompt_template=AWS_DOCS_MCP_PROMPT),
        Tool(name="read_documentation", description="Reads a specific piece of AWS documentation by its URL.", tool_function=read_tool, prompt_template=AWS_DOCS_MCP_PROMPT),
        Tool(name="recommend", description="Recommends related AWS documentation based on a documentation URL.", tool_function=recommend_tool, prompt_template=AWS_DOCS_MCP_PROMPT),
    ]


def _get_aws_cost_explorer_tools(aws_credentials: dict = None) -> List[Tool]:
    """Extracts tools from the AWS Cost Explorer client."""
    client = AWSKnowledgeClient()

    # Create wrappers to pass credentials
    async def get_today_date_wrapper():
        return await client.get_today_date(aws_credentials)

    async def get_dimension_values_wrapper(dimension: str, start_date: str, end_date: str, context: str = None):
        return await client.get_dimension_values(dimension, start_date, end_date, context, aws_credentials)

    async def get_tag_values_wrapper(tag_key: str, start_date: str, end_date: str):
        return await client.get_tag_values(tag_key, start_date, end_date, aws_credentials)

    async def get_cost_and_usage_wrapper(start_date: str, end_date: str, granularity: str = "MONTHLY", metrics: list = None, group_by: list = None, filter: dict = None):
        return await client.get_cost_and_usage(start_date, end_date, granularity, metrics, group_by, filter, aws_credentials)

    async def get_cost_and_usage_comparisons_wrapper(current_start: str, current_end: str, previous_start: str, previous_end: str, metrics: list = None, filter: dict = None):
        return await client.get_cost_and_usage_comparisons(current_start, current_end, previous_start, previous_end, metrics, filter, aws_credentials)

    async def get_cost_comparison_drivers_wrapper(current_start: str, current_end: str, previous_start: str, previous_end: str, dimension: str = "SERVICE", metrics: list = None, filter: dict = None):
        return await client.get_cost_comparison_drivers(current_start, current_end, previous_start, previous_end, dimension, metrics, filter, aws_credentials)

    async def get_cost_forecast_wrapper(start_date: str, end_date: str, granularity: str = "MONTHLY", metric: str = "UNBLENDED_COST", filter: dict = None):
        return await client.get_cost_forecast(start_date, end_date, granularity, metric, filter, aws_credentials)

    async def get_cost_for_query_wrapper(query: str):
        return await client.get_cost_for_query(query, aws_credentials)

    return [
        Tool(
            name="get_cost_for_query",
            description="Get AWS cost data for any time period mentioned in the query (e.g., 'current month', 'September 2025', 'December 2024'). This is the primary tool for billing questions.",
            tool_function=StructuredTool.from_function(coroutine=get_cost_for_query_wrapper, name="get_cost_for_query", description="Get AWS cost data for any time period mentioned in the query."),
            prompt_template=AWS_COST_MCP_PROMPT,
        ),
        Tool(name="get_today_date", description="Get the current date and month context.", tool_function=StructuredTool.from_function(coroutine=get_today_date_wrapper, name="get_today_date", description="Get the current date and month context."), prompt_template=AWS_COST_MCP_PROMPT),
        Tool(
            name="get_dimension_values",
            description="Get available values for a specific dimension (e.g., SERVICE, REGION).",
            tool_function=StructuredTool.from_function(coroutine=get_dimension_values_wrapper, name="get_dimension_values", description="Get available values for a specific dimension."),
            prompt_template=AWS_COST_MCP_PROMPT,
        ),
        Tool(name="get_tag_values", description="Get available values for a specific tag key.", tool_function=StructuredTool.from_function(coroutine=get_tag_values_wrapper, name="get_tag_values", description="Get available values for a specific tag key."), prompt_template=AWS_COST_MCP_PROMPT),
        Tool(
            name="get_cost_and_usage",
            description="Retrieve AWS cost and usage data with filtering and grouping options.",
            tool_function=StructuredTool.from_function(coroutine=get_cost_and_usage_wrapper, name="get_cost_and_usage", description="Retrieve AWS cost and usage data."),
            prompt_template=AWS_COST_MCP_PROMPT,
        ),
        Tool(
            name="get_cost_and_usage_comparisons",
            description="Compare costs between two time periods.",
            tool_function=StructuredTool.from_function(coroutine=get_cost_and_usage_comparisons_wrapper, name="get_cost_and_usage_comparisons", description="Compare costs between two time periods."),
            prompt_template=AWS_COST_MCP_PROMPT,
        ),
        # Tool(
        #     name="get_cost_comparison_drivers",
        #     description="Analyze what drove cost changes between periods.",
        #     tool_function=StructuredTool.from_function(coroutine=get_cost_comparison_driver_wrapper if 'get_cost_comparison_driver_wrapper' in locals() else get_cost_comparison_drivers_wrapper, name="get_cost_comparison_drivers", description="Analyze what drove cost changes between periods."),
        #     prompt_template=AWS_COST_MCP_PROMPT,
        # ),
        Tool(name="get_cost_forecast", description="Generate cost forecasts based on historical usage patterns.", tool_function=StructuredTool.from_function(coroutine=get_cost_forecast_wrapper, name="get_cost_forecast", description="Generate cost forecasts."), prompt_template=AWS_COST_MCP_PROMPT),
    ]


def _get_github_tools(credentials: dict = None) -> List[Tool]:
    """
    Creates and returns a list of GitHub-related tools.
    """

    def placeholder_search_repos(query: str):
        return f"Placeholder: Would search GitHub repos for '{query}' using credentials {credentials}"

    github_search_tool = StructuredTool.from_function(func=placeholder_search_repos, name="search_github_repositories", description="Searches for repositories on GitHub.")

    return [
        Tool(name="search_github_repositories", description="Searches for repositories on GitHub.", tool_function=github_search_tool),
    ]


# This maps MCP provider names to the function that provides the tool.
# Provider names should match the 'name' field in McpProvider model.
TOOL_PROVIDER_MAPPING = {
    'AWS Knowledge': _get_aws_knowledge_tools,
    'AWS Cost Explorer': _get_aws_cost_explorer_tools,
    'GitHub': _get_github_tools,
}


async def get_all_tools(project_id: str) -> List[Tool]:
    """
    Gathers a list of tools based on the project's enabled MCP configurations.
    """
    from projects.models import ProjectMcpBinding

    enabled_bindings_map = {}
    try:
        # Get enabled MCP bindings for the project
        enabled_bindings = ProjectMcpBinding.objects.filter(project_id=project_id, is_enabled=True).select_related('mcp_provider')

        # Store as a map of provider name to credentials
        enabled_bindings_map = {binding.mcp_provider.name: binding.credentials async for binding in enabled_bindings}
    except Exception:
        enabled_bindings_map = {}

    all_tools = []
    try:
        for tool_key, provider_func in TOOL_PROVIDER_MAPPING.items():
            if tool_key in enabled_bindings_map:
                # If the tool is enabled for the project, call its provider function with credentials.
                credentials = enabled_bindings_map[tool_key]
                if asyncio.iscoroutinefunction(provider_func):
                    tools = await provider_func(credentials)
                else:
                    tools = provider_func(credentials)
                all_tools.extend(tools)
    except Exception as e:
        print(f"Error getting tools: {e}")
        return []

    # Clear and update the cache with the dynamically loaded tools.
    _tool_cache.clear()
    _tool_map_cache.clear()
    _tool_cache.extend(all_tools)
    _tool_map_cache.update({tool.name: tool for tool in all_tools})

    return all_tools


async def get_tool_by_name(name: str, project_id: str = "") -> Tool | None:
    """
    Retrieves a single tool by its name.
    If the cache is empty, it will be primed using the project_id.
    """
    # Check cache first. If not populated, and we have a project_id, populate it.
    if not _tool_map_cache and project_id:
        await get_all_tools(project_id)

    return _tool_map_cache.get(name)
