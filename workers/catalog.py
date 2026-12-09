"""Read the local marketplace catalogue used to start demo cases."""

from __future__ import annotations


def _text(record: dict[str, object], key: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Catalogue record needs a non-empty {key}")
    return value.strip()


async def load_case_catalog(database, product_id: str, *, incident: bool) -> dict[str, object]:
    """Load product, matching orders and their customers from MongoDB."""
    product = await database.Products.find_one({"productID": product_id}, {"_id": 0})
    if product is None:
        raise ValueError(f"Product {product_id!r} is not in DaESD.Products; seed the catalogue first")
    product_name = _text(product, "name")

    orders = [
        order async for order in database.Orders.find(
            {"items.productID": product_id}, {"_id": 0}
        )
    ]
    orders.sort(key=lambda order: _text(order, "orderID"))
    if not incident and not orders:
        raise ValueError(f"No orders for product {product_id!r} in DaESD.Orders")

    customer_ids = sorted({_text(order, "customerID") for order in orders})
    customers = [
        customer async for customer in database.Customers.find(
            {"customerID": {"$in": customer_ids}}, {"_id": 0}
        )
    ] if customer_ids else []
    customers.sort(key=lambda customer: _text(customer, "customerID"))

    data: dict[str, object] = {
        "affectedProductID": product_id,
        "productName": product_name,
        "orders": orders,
        "customers": customers,
    }
    if incident:
        producer_id = _text(product, "producerID")
        producer = await database.Producers.find_one(
            {"producerID": producer_id}, {"_id": 0}
        )
        if producer is None:
            raise ValueError(f"Producer {producer_id!r} is not in DaESD.Producers")
        data.update(productID=product_id, products=[product], producers=[producer])
    return data
