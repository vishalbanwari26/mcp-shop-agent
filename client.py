"""A minimal MCP client that spawns server.py over stdio and calls its tools."""

import asyncio

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

server_params = StdioServerParameters(command="python3", args=["server.py"])


async def main() -> None:
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            print("Available tools:", [t.name for t in tools.tools])

            add_result = await session.call_tool("add", {"a": 2, "b": 3})
            print("add(2, 3) =", add_result.content[0].text)

            reverse_result = await session.call_tool("reverse_text", {"text": "mcp"})
            print("reverse_text('mcp') =", reverse_result.content[0].text)

            resource = await session.read_resource("greeting://world")
            print("resource greeting://world =", resource.contents[0].text)


if __name__ == "__main__":
    asyncio.run(main())
