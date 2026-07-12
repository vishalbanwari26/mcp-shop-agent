"""LLM-powered agent that orchestrates tool calls against shop_server.py.

This is the "agent loop" piece of the JD: the model plans, calls MCP tools
to touch the backend, reacts to tool results (including errors), and keeps
going until it has a final answer. The agent never talks to the backend
directly or sees SHOP_API_KEY — it only ever sees MCP tool names and JSON.

Uses Groq's OpenAI-compatible chat completions API as the model backend.
"""

import json
import os
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any, AsyncIterator

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from openai import AsyncOpenAI

load_dotenv()

MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
MAX_TOOL_ITERATIONS = 8

SYSTEM_PROMPT = """\
You are a helpful assistant for a Shopify-style store. You can look up \
products, customers, and orders, and create new orders, using the tools \
provided. Always use tools to check real data (inventory, prices, ids) \
instead of guessing. If a tool call fails (e.g. insufficient inventory, \
unknown customer), explain the problem to the user clearly instead of \
retrying blindly. Keep responses concise."""


def _simplify_schema(schema: Any) -> Any:
    """Flatten `anyOf: [{type: X}, {type: null}]` (from `X | None` params) down
    to plain `{type: X}`. Groq's tool-calling models reject the anyOf/null
    form that FastMCP generates for optional parameters."""
    if isinstance(schema, dict):
        if "anyOf" in schema:
            non_null = [s for s in schema["anyOf"] if s.get("type") != "null"]
            if len(non_null) == 1:
                schema = {k: v for k, v in schema.items() if k != "anyOf"} | non_null[0]
        return {
            k: _simplify_schema(v)
            for k, v in schema.items()
            if not (k == "default" and v is None)
        }
    if isinstance(schema, list):
        return [_simplify_schema(x) for x in schema]
    return schema


def mcp_tools_to_openai(tools: list[Any]) -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description or "",
                "parameters": _simplify_schema(t.inputSchema),
            },
        }
        for t in tools
    ]


def tool_result_to_text(result: Any) -> str:
    parts = [block.text for block in result.content if getattr(block, "text", None)]
    return "\n".join(parts) if parts else "(no output)"


class ShopAgent:
    """One conversation with the shop assistant, backed by a live MCP session."""

    def __init__(self) -> None:
        self._stack = AsyncExitStack()
        self._session: ClientSession | None = None
        self._client = AsyncOpenAI(
            api_key=os.environ["GROQ_API_KEY"],
            base_url="https://api.groq.com/openai/v1",
        )
        self._tools: list[dict] = []
        self.history: list[dict] = []

    async def __aenter__(self) -> "ShopAgent":
        project_dir = Path(__file__).parent
        server_params = StdioServerParameters(
            command="python3", args=["shop_server.py"], cwd=project_dir
        )
        read, write = await self._stack.enter_async_context(stdio_client(server_params))
        self._session = await self._stack.enter_async_context(ClientSession(read, write))
        await self._session.initialize()
        listed = await self._session.list_tools()
        self._tools = mcp_tools_to_openai(listed.tools)
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self._stack.aclose()

    async def chat(self, user_message: str) -> AsyncIterator[dict]:
        """Run one user turn to completion, yielding streamed events.

        Event shapes:
          {"type": "text_delta", "text": str}
          {"type": "tool_call", "name": str, "input": dict}
          {"type": "tool_result", "name": str, "output": str, "is_error": bool}
          {"type": "final", "text": str}
          {"type": "error", "message": str}
        """
        assert self._session is not None, "use 'async with ShopAgent() as agent'"
        self.history.append({"role": "user", "content": user_message})

        for _ in range(MAX_TOOL_ITERATIONS):
            content_parts: list[str] = []
            tool_calls: dict[int, dict] = {}

            stream = await self._client.chat.completions.create(
                model=MODEL,
                max_tokens=1024,
                messages=[{"role": "system", "content": SYSTEM_PROMPT}] + self.history,
                tools=self._tools,
                tool_choice="auto",
                stream=True,
            )
            async for chunk in stream:
                delta = chunk.choices[0].delta
                if delta.content:
                    content_parts.append(delta.content)
                    yield {"type": "text_delta", "text": delta.content}
                for tc in delta.tool_calls or []:
                    slot = tool_calls.setdefault(tc.index, {"id": "", "name": "", "arguments": ""})
                    if tc.id:
                        slot["id"] = tc.id
                    if tc.function and tc.function.name:
                        slot["name"] = tc.function.name
                    if tc.function and tc.function.arguments:
                        slot["arguments"] += tc.function.arguments

            if not tool_calls:
                final_text = "".join(content_parts)
                self.history.append({"role": "assistant", "content": final_text})
                yield {"type": "final", "text": final_text}
                return

            ordered_calls = [tool_calls[i] for i in sorted(tool_calls)]
            self.history.append(
                {
                    "role": "assistant",
                    "content": "".join(content_parts) or None,
                    "tool_calls": [
                        {
                            "id": c["id"],
                            "type": "function",
                            "function": {"name": c["name"], "arguments": c["arguments"]},
                        }
                        for c in ordered_calls
                    ],
                }
            )

            for call in ordered_calls:
                try:
                    args = json.loads(call["arguments"]) if call["arguments"] else {}
                except json.JSONDecodeError:
                    args = {}
                yield {"type": "tool_call", "name": call["name"], "input": args}
                result = await self._session.call_tool(call["name"], args)
                output_text = tool_result_to_text(result)
                yield {"type": "tool_result", "name": call["name"], "output": output_text, "is_error": result.isError}
                self.history.append(
                    {"role": "tool", "tool_call_id": call["id"], "content": output_text}
                )

        yield {"type": "error", "message": "Stopped after too many tool-call iterations."}


async def _cli() -> None:
    print("Shop assistant (type 'exit' to quit)")
    async with ShopAgent() as agent:
        while True:
            try:
                user_message = input("\nyou> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not user_message or user_message.lower() in {"exit", "quit"}:
                break
            async for event in agent.chat(user_message):
                if event["type"] == "text_delta":
                    print(event["text"], end="", flush=True)
                elif event["type"] == "tool_call":
                    print(f"\n  [tool call] {event['name']}({json.dumps(event['input'])})")
                elif event["type"] == "tool_result":
                    tag = "error" if event["is_error"] else "result"
                    print(f"  [tool {tag}] {event['output']}")
                elif event["type"] == "error":
                    print(f"\n[error] {event['message']}")
            print()


if __name__ == "__main__":
    import asyncio

    asyncio.run(_cli())
