"""A minimal MCP server exposing a couple of tools and a resource."""

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("learning-server")


@mcp.tool()
def add(a: int, b: int) -> int:
    """Add two numbers together."""
    return a + b


@mcp.tool()
def reverse_text(text: str) -> str:
    """Reverse a string."""
    return text[::-1]


@mcp.resource("greeting://{name}")
def get_greeting(name: str) -> str:
    """Return a personalized greeting."""
    return f"Hello, {name}! This resource was served over MCP."


if __name__ == "__main__":
    mcp.run(transport="stdio")
