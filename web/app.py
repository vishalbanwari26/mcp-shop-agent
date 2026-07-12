"""FastAPI web UI: a chat surface that streams the agent's text, tool
calls, and tool results as they happen (SSE over a POST fetch stream).

This is the "generative UI" piece from the JD — model output (including
tool calls, not just text) rendered live as the agent works, rather than
waiting for one final blob of text.
"""

import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel

from agent import ShopAgent

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with ShopAgent() as agent:
        app.state.agent = agent
        yield


app = FastAPI(lifespan=lifespan)


class ChatRequest(BaseModel):
    message: str


@app.get("/")
def index() -> HTMLResponse:
    return HTMLResponse((STATIC_DIR / "index.html").read_text())


@app.post("/chat")
async def chat(req: ChatRequest, request: Request) -> StreamingResponse:
    agent: ShopAgent = request.app.state.agent

    async def event_stream():
        async for event in agent.chat(req.message):
            yield f"data: {json.dumps(event)}\n\n"
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
