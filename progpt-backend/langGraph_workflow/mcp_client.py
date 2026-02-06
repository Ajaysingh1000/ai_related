import httpx
from django.conf import settings
from langchain_mcp_adapters.client import MultiServerMCPClient

# Global MCP client instance
_mcp_client = None


async def get_mcp_client():
    global _mcp_client
    if _mcp_client is None:
        available_servers = {}

        # Check AWS Knowledge Lambda server
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                # Test Lambda function with a simple health check
                response = await client.post(
                    settings.MCP_SERVER_URL,
                    json={"tool": "search_documentation", "arguments": {"search_phrase": "test", "limit": 1}},
                    headers={"Content-Type": "application/json"}
                )
                if response.status_code == 200:
                    # Note: Lambda doesn't use SSE, but we keep this structure for compatibility
                    available_servers["aws_knowledge"] = {"url": settings.MCP_SERVER_URL, "transport": "http"}
        except Exception as e:
            print(f"AWS Knowledge Lambda server not available: {e}")

        if available_servers:
            _mcp_client = MultiServerMCPClient(available_servers)
        else:
            print("AWS Knowledge Lambda server not available")
            return None
    return _mcp_client
