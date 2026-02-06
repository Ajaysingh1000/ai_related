import json
import asyncio
import traceback
import sys
import os
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def call_aws_mcp(tool_name: str, arguments: dict, server_module: str = "awslabs.aws_documentation_mcp_server.server", aws_credentials: dict = None) -> str:
    """Call an AWS MCP server via stdio with optional credentials"""
    try:
        print(f"Starting AWS MCP call for module: {server_module}...")

        # Prepare environment variables
        env = {**os.environ, "PYTHONUNBUFFERED": "1"}
        if aws_credentials:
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
                        env[env_var] = str(aws_credentials[key])
                        break
            print(f"Credentials merged into environment for {server_module}")

        # Usage of uvx for cost explorer server for local testing
        if server_module == "awslabs.aws_cost_explorer_mcp_server.server":
            # Start the stdio server using uvx
            server_params = StdioServerParameters(command="uvx", args=["--from", "awslabs-cost-explorer-mcp-server", "awslabs.cost-explorer-mcp-server"], env=env)
        else:
            server_params = StdioServerParameters(command=sys.executable, args=["-m", server_module], env=env)
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool_name, arguments=arguments)
                print(f"AWS MCP ({server_module}) Response:", result.content[0].text if result.content else str(result))
                return result.content[0].text if result.content else str(result)
    except Exception as e:
        traceback.print_exc()
        print(f"Error calling AWS MCP ({server_module}): {str(e)}")
        return f"Error calling AWS MCP ({server_module}): {str(e)}"


def lambda_handler(event, context):
    """Lambda function handler - dynamically routes any AWS MCP tool and server module"""
    try:
        print(f"Received event: {json.dumps(event, indent=2)}")

        # Parse request body
        # Check if 'body' is in event (API Gateway / Function URL)
        if 'body' in event:
            if isinstance(event['body'], str):
                try:
                    body = json.loads(event['body'])
                except json.JSONDecodeError:
                    return {'statusCode': 400, 'headers': {'Content-Type': 'application/json'}, 'body': json.dumps({'error': 'Invalid JSON in request body'})}
            else:
                # Body might be already parsed or dict (if not proxy integration)
                body = event['body']
        else:
            # Direct invocation or other event type where payload is at root
            body = event

        tool_name = body.get('tool')
        arguments = body.get('arguments', {})
        server_module = body.get('server_module', "awslabs.aws_documentation_mcp_server.server")
        aws_credentials = body.get('aws_credentials')

        print(f"Server module 📦: {server_module}")
        print(f"Tool name 🧰: {tool_name}")
        print(f"Arguments 🍟: {arguments}")
        if aws_credentials:
            print(f"AWS Credentials provided: {list(aws_credentials.keys())}")

        if not tool_name:
            print("Tool name is missing or empty")
            return {'statusCode': 400, 'headers': {'Content-Type': 'application/json'}, 'body': json.dumps({'error': 'Missing tool parameter'})}

        # Call AWS MCP directly with any tool and server module
        result = asyncio.run(call_aws_mcp(tool_name, arguments, server_module, aws_credentials))

        return {'statusCode': 200, 'headers': {'Content-Type': 'application/json'}, 'body': json.dumps({'result': result})}

    except Exception as e:
        return {'statusCode': 500, 'headers': {'Content-Type': 'application/json'}, 'body': json.dumps({'error': str(e)})}
