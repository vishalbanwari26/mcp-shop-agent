"""A local mock of a subset of the Shopify Admin API.

Requires an X-Shopify-Access-Token header on every request, just like the
real Admin API would. This lets the MCP server demonstrate holding a
backend credential server-side, out of the agent's reach.
"""

import os

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from shopify_mock import data

SHOP_API_KEY = os.environ.get("SHOP_API_KEY", "dev-shop-token")

app = FastAPI(title="Mock Shopify Admin API")


def require_token(x_shopify_access_token: str | None = Header(default=None)) -> None:
    if x_shopify_access_token != SHOP_API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing access token")


class LineItem(BaseModel):
    product_id: int
    quantity: int


class CreateOrderRequest(BaseModel):
    customer_id: int
    line_items: list[LineItem]


@app.get("/admin/products.json")
def list_products(title: str | None = None, x_shopify_access_token: str | None = Header(default=None)):
    require_token(x_shopify_access_token)
    items = list(data.products.values())
    if title:
        items = [p for p in items if title.lower() in p["title"].lower()]
    return {"products": items}


@app.get("/admin/products/{product_id}.json")
def get_product(product_id: int, x_shopify_access_token: str | None = Header(default=None)):
    require_token(x_shopify_access_token)
    product = data.products.get(product_id)
    if not product:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found")
    return {"product": product}


@app.get("/admin/customers.json")
def list_customers(email: str | None = None, x_shopify_access_token: str | None = Header(default=None)):
    require_token(x_shopify_access_token)
    items = list(data.customers.values())
    if email:
        items = [c for c in items if c["email"].lower() == email.lower()]
    return {"customers": items}


@app.get("/admin/orders.json")
def list_orders(x_shopify_access_token: str | None = Header(default=None)):
    require_token(x_shopify_access_token)
    return {"orders": list(data.orders.values())}


@app.get("/admin/orders/{order_id}.json")
def get_order(order_id: int, x_shopify_access_token: str | None = Header(default=None)):
    require_token(x_shopify_access_token)
    order = data.orders.get(order_id)
    if not order:
        raise HTTPException(status_code=404, detail=f"Order {order_id} not found")
    return {"order": order}


@app.post("/admin/orders.json")
def create_order(req: CreateOrderRequest, x_shopify_access_token: str | None = Header(default=None)):
    require_token(x_shopify_access_token)

    customer = data.customers.get(req.customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail=f"Customer {req.customer_id} not found")

    if not req.line_items:
        raise HTTPException(status_code=422, detail="Order must contain at least one line item")

    resolved_items = []
    total = 0.0
    for item in req.line_items:
        product = data.products.get(item.product_id)
        if not product:
            raise HTTPException(status_code=404, detail=f"Product {item.product_id} not found")
        if item.quantity <= 0:
            raise HTTPException(status_code=422, detail="Quantity must be positive")
        if product["inventory_quantity"] < item.quantity:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Insufficient inventory for '{product['title']}': "
                    f"requested {item.quantity}, available {product['inventory_quantity']}"
                ),
            )
        resolved_items.append(
            {
                "product_id": product["id"],
                "title": product["title"],
                "quantity": item.quantity,
                "price": product["price"],
            }
        )
        total += float(product["price"]) * item.quantity

    # Business rule enforcement: only commit inventory deductions after every
    # line item in the order has been validated above.
    for item in req.line_items:
        data.products[item.product_id]["inventory_quantity"] -= item.quantity

    order_id = data.next_order_id()
    order = {
        "id": order_id,
        "customer_id": customer["id"],
        "customer_name": customer["name"],
        "line_items": resolved_items,
        "total_price": f"{total:.2f}",
        "status": "open",
    }
    data.orders[order_id] = order
    return {"order": order}
