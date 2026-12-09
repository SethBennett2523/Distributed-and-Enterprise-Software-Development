"""Database-backed intake and sample catalogue checks."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "workers"))

from catalog import load_case_catalog  # noqa: E402
from new_case import collect_case  # noqa: E402
from seed_catalog import read_catalog  # noqa: E402


class Cursor:
    def __init__(self, records):
        self.records = records

    def __aiter__(self):
        async def values():
            for record in self.records:
                yield record

        return values()


def database():
    catalog = read_catalog(ROOT / "local" / "catalog.demo.json")
    db = MagicMock()
    db.Products.find_one = AsyncMock(return_value=catalog["products"][0])
    db.Producers.find_one = AsyncMock(return_value=catalog["producers"][0])
    db.Orders.find.return_value = Cursor(catalog["orders"])
    db.Customers.find.return_value = Cursor(catalog["customers"])
    return db


class CatalogTests(unittest.IsolatedAsyncioTestCase):
    async def test_tracing_intake_uses_stored_orders_without_order_prompts(self):
        db = database()
        with patch("builtins.input", side_effect=["P-ALMOND-1", "broken", "bin"]) as prompt:
            case = await collect_case("tracing", db)

        self.assertEqual(prompt.call_count, 3)
        self.assertEqual([order["orderID"] for order in case["orders"]], ["ORD-101", "ORD-102"])
        self.assertEqual(case["customers"][0]["customerID"], "C-001")
        self.assertEqual(case["productName"], "Oat biscuits")
        db.Orders.find.assert_called_once_with(
            {"items.productID": "P-ALMOND-1"}, {"_id": 0}
        )
        db.Customers.find.assert_called_once_with(
            {"customerID": {"$in": ["C-001"]}}, {"_id": 0}
        )

    async def test_incident_intake_loads_product_and_producer(self):
        db = database()
        with patch("builtins.input", side_effect=["P-ALMOND-1", "broken", "bin", "Reporter"]):
            case = await collect_case("incident", db)
        self.assertEqual(case["products"][0]["productID"], "P-ALMOND-1")
        self.assertEqual(case["producers"][0]["producerID"], "PROD-001")
        self.assertEqual(case["reporter"], "Reporter")

    async def test_tracing_refuses_product_without_orders(self):
        db = database()
        db.Orders.find.return_value = Cursor([])
        with self.assertRaisesRegex(ValueError, "No orders for product"):
            await load_case_catalog(db, "P-ALMOND-1", incident=False)
