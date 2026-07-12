# mcp-shop-agent

Learning project for the Model Context Protocol (MCP), using the official Python SDK.

## Part 1 — MCP fundamentals

- `server.py` — a minimal MCP server (FastMCP) exposing two tools (`add`, `reverse_text`) and one resource (`greeting://{name}`).
- `client.py` — a minimal MCP client that spawns `server.py` over stdio, lists its tools, calls them, and reads the resource.

```bash
uv run client.py
```

Or interact with it from a real MCP host:

```bash
uv run mcp dev server.py
```

## Part 2 — Shop Assistant: agent + MCP integration layer + streaming UI

A small full-stack demo of an agent that uses MCP as its integration layer
into a backend business system, with a streamed chat UI on top:

![Architecture: browser to web/app.py over SSE, to agent.py's tool-use loop, to Groq's API for the model and to shop_server.py over MCP stdio, to shopify_mock/api.py over HTTP with an access token](docs/architecture.svg)

- **`shopify_mock/`** — a local FastAPI app that mimics a slice of the real
  Shopify Admin API: products, customers, orders. Requires an
  `X-Shopify-Access-Token` header, and enforces business rules (an order
  can't be created for an unknown customer/product, or for more units than
  are in stock — checked atomically before any inventory is deducted).
- **`shop_server.py`** — the MCP integration layer. It holds `SHOP_API_KEY`
  in its own process environment and attaches it to every backend request.
  The agent on the other side of the MCP connection never sees the
  credential — it only sees tool names and JSON arguments/results. Tool
  errors from the backend (404, 409, ...) are turned into MCP tool errors
  so the agent can react instead of crashing.
- **`agent.py`** — connects to `shop_server.py` as an MCP client over
  stdio, converts the MCP tool list into the model's function-calling
  schema, and runs a streaming tool-use loop against an LLM (Groq's
  OpenAI-compatible API, `openai/gpt-oss-120b` by default) until it has a
  final answer. Yields structured events (`text_delta`, `tool_call`,
  `tool_result`, `final`, `error`) that both the CLI and the web UI consume.
- **`web/`** — a FastAPI app that streams those events to the browser over
  SSE and renders them live: assistant text streams in as it's generated,
  and each tool call/result appears as its own card — a lightweight take on
  "generative UI" (model output rendered as structured, streaming UI, not
  just a text blob).

### Demo

![Empty state](docs/demo-empty.png)

![Completed conversation](docs/demo-conversation.png)

> _(Save the two screenshots attached in the chat where this README was
> built as `docs/demo-empty.png` and `docs/demo-conversation.png` — see
> note in the PR/commit description. Images aren't auto-saved into the
> repo by the tooling that captured them.)_

A real run against the app (this is the actual streamed transcript behind
the "Completed conversation" screenshot above, one card per tool call):

> **user:** Do we have any wool beanies, and can you order 1 for amara@example.com?
>
> 🔧 `list_products({"title": "wool beanie"})`
> → `{"products": [{"id": 104, "title": "Wool Beanie", "price": "22.00", "inventory_quantity": 8}]}`
>
> 🔧 `find_customer_by_email({"email": "amara@example.com"})`
> → `{"customers": [{"id": 201, "name": "Amara Okafor", "email": "amara@example.com"}]}`
>
> 🔧 `create_order({"customer_id": 201, "line_items": [{"product_id": 104, "quantity": 1}]})`
> → `{"id": 301, "customer_id": 201, "customer_name": "Amara Okafor", "line_items": [{"product_id": 104, "title": "Wool Beanie", "quantity": 1, "price": "22.00"}], "total_price": "22.00", "status": "open"}`
>
> **assistant:** Your order has been placed successfully!
> **Order Details** — Order ID: 301 · Customer: Amara Okafor (amara@example.com) · Item: Wool Beanie – 1 × $22.00 · Total: $22.00

The model chained three tool calls on its own (find the product → resolve
the customer → place the order) — nothing here is a hard-coded plan.

### Setup

```bash
uv sync
cp .env.example .env   # fill in GROQ_API_KEY
```

### Run

Two processes:

```bash
# terminal 1 — the mock backend
SHOP_API_KEY=dev-shop-token uv run uvicorn shopify_mock.api:app --port 8100

# terminal 2 — the web UI (spawns shop_server.py itself over stdio)
uv run uvicorn web.app:app --port 8000
```

Then open http://127.0.0.1:8000 and try things like:

- "Do we have 2 Classic Tees in stock?"
- "Order 1 wool beanie for amara@example.com"
- "Order 2 ceramic mugs for jonas@example.com" (currently 0 in stock — watch
  the agent catch this and explain it instead of failing blindly)

Or skip the web UI and chat in the terminal:

```bash
uv run agent.py
```

### Known simplifications (portfolio project, not production)

- One shared `ShopAgent`/conversation for the whole web process — fine for
  a local single-user demo, not for concurrent multi-user sessions.
- The backend is mocked in-memory (data resets on restart) rather than a
  real Shopify store — swap `SHOP_API_BASE_URL`/`SHOP_API_KEY` for a real
  Admin API and the MCP layer doesn't need to change.
- Tool-call UI is hand-rolled SSE, not a standardized generative-UI
  protocol (AG-UI / MCP-UI). A natural next step if going further down
  that path.

## Next steps

- Swap the mock backend for a real Shopify (or commercetools) API.
- Add evals for the agent's tool-selection and business-rule adherence.
- Try MCP-UI or AG-UI instead of hand-rolled SSE for the generative UI piece.
