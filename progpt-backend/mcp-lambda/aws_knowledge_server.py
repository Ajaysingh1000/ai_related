#!/usr/bin/env python3
"""
AWS Knowledge MCP Server using FastMCP
Runs on port 8080 with SSE transport
this file is for reference only the actual file used is lambda_function.py
"""
import traceback
from fastmcp import FastMCP
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# Create FastMCP server
mcp = FastMCP("AWS Knowledge Server")


async def call_aws_mcp(tool_name: str, arguments: dict) -> str:
    """Call AWS Documentation MCP server via stdio
    for install use this "curl -LsSf https://astral.sh/uv/install.sh | sh"
    /Users/apple/.local/bin/uvx" update this path according to installed uvx path to get the path run "which uvx"
    """
    try:
        server_params = StdioServerParameters(command="python", args=["-m" , "awslabs.aws-documentation-mcp-server@latest"])
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool_name, arguments=arguments)
                return result.content[0].text if result.content else str(result)
    except Exception as e:
        traceback.format_exc()
        return f"Error calling AWS MCP: {str(e)}"


@mcp.tool()
async def search_documentation(query: str, max_results: int = 2) -> str:
    """
    Searches AWS documentation using AWS MCP.
    """
    return await call_aws_mcp("search_documentation", {"search_phrase": query, "search_intent": "", "limit": max_results})  # required optional field


@mcp.tool()
async def read_documentation(doc_url: str, max_results: int = 2) -> str:
    """
    Reads specific AWS documentation using AWS MCP.
    """
    return await call_aws_mcp("read_documentation", {"url": doc_url, "max_length": 5000, "start_index": 0, "limit": max_results})


@mcp.tool()
async def recommend(doc_url: str, max_results: int = 2) -> str:
    return await call_aws_mcp("recommend", {"url": doc_url, "limit": max_results})


if __name__ == "__main__":
    mcp.run(transport="sse", port=8080)
