"""MCP integration layer for the mock Shopify backend.

This is the piece the commercetools JD calls "the integration layer (via
MCP) that lets agents securely call backend systems and business APIs".

The backend access token (SHOP_API_KEY) is read from this process's own
environment and attached to every outbound request. The MCP client/agent
on the other side only ever sees tool names and JSON arguments — it never
has the credential.
"""

import os

import httpx
from mcp.server.fastmcp import FastMCP

SHOP_API_BASE_URL = os.environ.get("SHOP_API_BASE_URL", "http://127.0.0.1:8100")
SHOP_API_KEY = os.environ.get("SHOP_API_KEY", "dev-shop-token")

mcp = FastMCP("shopify-integration")

_client = httpx.AsyncClient(
    base_url=SHOP_API_BASE_URL,
    headers={"X-Shopify-Access-Token": SHOP_API_KEY},
    timeout=10.0,
)


def _raise_for_backend_error(resp: httpx.Response) -> None:
    if resp.status_code >= 400:
        try:
            detail = resp.json().get("detail", resp.text)
        except ValueError:
            detail = resp.text
        raise ValueError(f"Shopify backend error ({resp.status_code}): {detail}")


@mcp.tool()
async def list_products(title: str | None = None) -> dict:
    """List products in the store, optionally filtered by a title substring."""
    resp = await _client.get("/admin/products.json", params={"title": title} if title else None)
    _raise_for_backend_error(resp)
    return {"products": resp.json()["products"]}


@mcp.tool()
async def get_product(product_id: int) -> dict:
    """Get a single product by its id."""
    resp = await _client.get(f"/admin/products/{product_id}.json")
    _raise_for_backend_error(resp)
    return resp.json()["product"]


@mcp.tool()
async def find_customer_by_email(email: str) -> dict:
    """Look up a customer by exact email address."""
    resp = await _client.get("/admin/customers.json", params={"email": email})
    _raise_for_backend_error(resp)
    return {"customers": resp.json()["customers"]}


@mcp.tool()
async def list_orders() -> dict:
    """List all orders placed so far."""
    resp = await _client.get("/admin/orders.json")
    _raise_for_backend_error(resp)
    return {"orders": resp.json()["orders"]}


@mcp.tool()
async def get_order(order_id: int) -> dict:
    """Get a single order by its id."""
    resp = await _client.get(f"/admin/orders/{order_id}.json")
    _raise_for_backend_error(resp)
    return resp.json()["order"]


@mcp.tool()
async def create_order(customer_id: int, line_items: list[dict]) -> dict:
    """Create an order.

    line_items is a list of {"product_id": int, "quantity": int}.
    Fails with a clear error if the customer doesn't exist, a product
    doesn't exist, or there isn't enough inventory — the caller should
    surface that error rather than retry blindly.
    """
    resp = await _client.post(
        "/admin/orders.json",
        json={"customer_id": customer_id, "line_items": line_items},
    )
    _raise_for_backend_error(resp)
    return resp.json()["order"]


if __name__ == "__main__":
    mcp.run(transport="stdio")
