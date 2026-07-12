"""In-memory seed data shaped like Shopify Admin API resources."""

products: dict[int, dict] = {
    101: {
        "id": 101,
        "title": "Classic Tee",
        "price": "24.00",
        "inventory_quantity": 42,
    },
    102: {
        "id": 102,
        "title": "Canvas Tote Bag",
        "price": "18.50",
        "inventory_quantity": 15,
    },
    103: {
        "id": 103,
        "title": "Ceramic Mug",
        "price": "12.00",
        "inventory_quantity": 0,
    },
    104: {
        "id": 104,
        "title": "Wool Beanie",
        "price": "22.00",
        "inventory_quantity": 8,
    },
}

customers: dict[int, dict] = {
    201: {"id": 201, "name": "Amara Okafor", "email": "amara@example.com"},
    202: {"id": 202, "name": "Jonas Weber", "email": "jonas@example.com"},
}

orders: dict[int, dict] = {}

_next_order_id = 301


def next_order_id() -> int:
    global _next_order_id
    order_id = _next_order_id
    _next_order_id += 1
    return order_id
