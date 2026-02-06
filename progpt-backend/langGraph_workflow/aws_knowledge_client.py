import json
import os
import sys
import asyncio
from django.conf import settings
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class AWSKnowledgeClient:
    """Client that connects directly to AWS MCP servers via stdio"""

    def __init__(self):
        self.doc_module = "awslabs.aws_documentation_mcp_server.server"
        self.pricing_module = "awslabs.aws_pricing_mcp_server.server"
        self.cost_explorer_module = "awslabs.aws_cost_explorer_mcp_server.server"

    async def _call_lambda(self, tool_name: str, arguments: dict, server_module: str, aws_credentials: dict = None):
        """Invoke MCP tool directly via subprocess using uvx"""
        print(f"DEBUG: Spawning MCP Server: {server_module}")
        print(f"DEBUG: Tool: {tool_name}, Args: {arguments}")

        try:
            # Prepare environment variables
            env = {**os.environ, "PYTHONUNBUFFERED": "1"}
            if aws_credentials:
                # Scrub inherited AWS environment variables to avoid mixing staging credentials with user ones
                # Using list(env.keys()) because we are modifying the dict during iteration
                for key in list(env.keys()):
                    if key.startswith("AWS_"):
                        del env[key]

                # Map standard credential keys to AWS environment variables
                cred_map = {
                    "AWS_ACCESS_KEY_ID": ["aws_access_key_id", "access_key", "accessKey", "accessToken"],
                    "AWS_SECRET_ACCESS_KEY": ["aws_secret_access_key", "secret_key", "secretKey", "secretToken"],
                    "AWS_REGION": ["aws_region", "region", "default_region"],
                    "AWS_SESSION_TOKEN": ["aws_session_token", "session_token", "token"],
                }
                for env_var, possible_keys in cred_map.items():
                    for key in possible_keys:
                        if key in aws_credentials:
                            val = aws_credentials[key]
                            if val and str(val).strip():
                                env[env_var] = str(val).strip()
                            break
                print(f"DEBUG: Credentials merged and environment scrubbed for {server_module}")

            # Determine command parameters
            if server_module == "awslabs.aws_cost_explorer_mcp_server.server":
                server_params = StdioServerParameters(command="uvx", args=["--from", "awslabs-cost-explorer-mcp-server", "awslabs.cost-explorer-mcp-server"], env=env)
            else:
                # Default behavior: try to run as module if installed (legacy) OR you'd need to map other tools to uvx
                server_params = StdioServerParameters(command=sys.executable, args=["-m", server_module], env=env)

            async with stdio_client(server_params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(tool_name, arguments=arguments)

                    if result.content:
                        return result.content[0].text
                    return str(result)

        except Exception as e:
            print(f"DEBUG: MCP Error: {e}")
            import traceback

            traceback.print_exc()
            return {"error": True, "message": "MCP Server Error", "details": str(e)}

    # --- Documentation Tools ---
    async def search_documentation(self, query: str, max_results: int = 2, aws_credentials: dict = None):
        """Searches the AWS documentation."""
        return await self._call_lambda("search_documentation", {"search_phrase": query, "search_intent": "", "limit": max_results}, self.doc_module, aws_credentials)

    async def read_documentation(self, url: str, max_length: int = 5000, start_index: int = 0, aws_credentials: dict = None):
        """Reads a specific piece of AWS documentation by its URL."""
        return await self._call_lambda("read_documentation", {"url": url, "max_length": max_length, "start_index": start_index}, self.doc_module, aws_credentials)

    async def recommend(self, url: str, max_results: int = 2, aws_credentials: dict = None):
        """Recommends AWS documentation based on a URL."""
        return await self._call_lambda("recommend", {"url": url, "limit": max_results}, self.doc_module, aws_credentials)

    # --- Cost Explorer Tools ---
    async def get_today_date(self, aws_credentials: dict = None):
        """Get the current date and month context."""
        return await self._call_lambda("get_today_date", {}, self.cost_explorer_module, aws_credentials)

    async def get_dimension_values(self, dimension: str, start_date: str, end_date: str, context: str = None, aws_credentials: dict = None):
        """Get available values for a specific dimension (e.g., SERVICE, REGION)."""
        return await self._call_lambda("get_dimension_values", {"dimension": dimension, "date_range": {"start_date": start_date, "end_date": end_date}, "context": context}, self.cost_explorer_module, aws_credentials)

    async def get_tag_values(self, tag_key: str, start_date: str, end_date: str, aws_credentials: dict = None):
        """Get available values for a specific tag key."""
        return await self._call_lambda("get_tag_values", {"tag_key": tag_key, "date_range": {"start_date": start_date, "end_date": end_date}}, self.cost_explorer_module, aws_credentials)

    def _validate_date(self, date_str: str):
        """Ensure date is not older than 365 days."""
        from datetime import datetime, timedelta

        try:
            dt = datetime.strptime(date_str, "%Y-%m-%d")
            limit = datetime.now() - timedelta(days=365)
            if dt < limit:
                raise ValueError(f"Date {date_str} is older than 365 days. Access to data older than 1 year is restricted.")
        except ValueError as e:
            raise e
        except Exception:
            pass  # Ignore parsing errors here, let MCP handle them

    async def get_cost_and_usage(self, start_date: str, end_date: str, granularity: str = "MONTHLY", metrics: list = None, group_by: list = None, filter: dict = None, aws_credentials: dict = None):
        """Retrieve AWS cost and usage data with filtering and grouping options."""
        self._validate_date(start_date)
        return await self._call_lambda("get_cost_and_usage", {"date_range": {"start_date": start_date, "end_date": end_date}, "granularity": granularity, "metrics": metrics or ["UnblendedCost"], "group_by": group_by, "filter": filter}, self.cost_explorer_module, aws_credentials)

    async def get_cost_and_usage_comparisons(self, current_start: str, current_end: str, previous_start: str, previous_end: str, metrics: list = None, filter: dict = None, aws_credentials: dict = None):
        """Compare costs between two time periods."""
        self._validate_date(current_start)
        self._validate_date(previous_start)
        # baseline is usually the previous period, comparison is the current period
        return await self._call_lambda(
            "get_cost_and_usage_comparisons",
            {"comparison_date_range": {"start_date": current_start, "end_date": current_end}, "baseline_date_range": {"start_date": previous_start, "end_date": previous_end}, "metrics": metrics or ["UnblendedCost"], "filter": filter},
            self.cost_explorer_module,
            aws_credentials,
        )

    async def get_cost_comparison_drivers(self, current_start: str, current_end: str, previous_start: str, previous_end: str, dimension: str = "SERVICE", metrics: list = None, filter: dict = None, aws_credentials: dict = None):
        """Analyze what drove cost changes between periods."""
        self._validate_date(current_start)
        self._validate_date(previous_start)
        return await self._call_lambda(
            "get_cost_comparison_drivers",
            {"comparison_date_range": {"start_date": current_start, "end_date": current_end}, "baseline_date_range": {"start_date": previous_start, "end_date": previous_end}, "dimension": dimension, "metrics": metrics or ["UnblendedCost"], "filter": filter},
            self.cost_explorer_module,
            aws_credentials,
        )

    async def get_cost_forecast(self, start_date: str, end_date: str, granularity: str = "MONTHLY", metric: str = "UNBLENDED_COST", filter: dict = None, aws_credentials: dict = None):
        """Generate cost forecasts based on historical usage patterns."""
        # AWS requires MONTHLY forecasts to start and end on the 1st of the month.
        if granularity == "MONTHLY":
            from datetime import datetime, timedelta

            try:
                s_dt = datetime.strptime(start_date, "%Y-%m-%d")
                e_dt = datetime.strptime(end_date, "%Y-%m-%d")

                if s_dt.day != 1:
                    s_dt = s_dt.replace(day=1)
                    start_date = s_dt.strftime("%Y-%m-%d")

                if e_dt.day != 1:
                    # If end date is not the 1st, assuming user meant "until end of this month", so round UP to next month 1st exclusively
                    # This handles 2025-12-31 -> 2026-01-01
                    next_month_date = (e_dt.replace(day=1) + timedelta(days=32)).replace(day=1)
                    end_date = next_month_date.strftime("%Y-%m-%d")
            except Exception as e:
                print(f"DEBUG: Date adjustment failed: {e}")

        return await self._call_lambda("get_cost_forecast", {"date_range": {"start_date": start_date, "end_date": end_date}, "granularity": granularity, "metric": metric, "filter": filter}, self.cost_explorer_module, aws_credentials)

    async def get_cost_for_query(self, query: str, aws_credentials: dict = None):
        """Intelligent cost retrieval that parses date from query and gets appropriate cost data."""
        from .date_utils import parse_date_from_query

        # Parse date range from query
        date_range = parse_date_from_query(query)

        if date_range:
            start_date, end_date = date_range
            return await self.get_cost_and_usage(start_date, end_date, "MONTHLY", ["UnblendedCost"], None, None, aws_credentials)
        else:
            # Fallback to current month if no date found
            from datetime import datetime, date

            now = datetime.now()
            if now.month == 12:
                next_month, next_year = 1, now.year + 1
            else:
                next_month, next_year = now.month + 1, now.year

            last_day = (date(next_year, next_month, 1) - date(now.year, now.month, 1)).days
            start_date = f"{now.year}-{now.month:02d}-01"
            end_date = f"{now.year}-{now.month:02d}-{last_day:02d}"
            return await self.get_cost_and_usage(start_date, end_date, "MONTHLY", ["UnblendedCost"], None, None, aws_credentials)
