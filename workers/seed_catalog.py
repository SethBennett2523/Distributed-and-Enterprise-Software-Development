"""Load demo or user-supplied marketplace records into local MongoDB."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from pymongo import AsyncMongoClient
from pymongo.errors import PyMongoError


ROOT = Path(__file__).resolve().parents[1]
COLLECTIONS = {
    "products": ("Products", "productID"),
    "producers": ("Producers", "producerID"),
    "orders": ("Orders", "orderID"),
    "customers": ("Customers", "customerID"),
}


def read_catalog(path: Path) -> dict[str, list[dict[str, object]]]:
    data = json.loads(path.read_text())
    if not isinstance(data, dict):
        raise ValueError("Catalogue JSON must be an object")
    validated: dict[str, list[dict[str, object]]] = {}
    for section, (_, id_field) in COLLECTIONS.items():
        records = data.get(section)
        if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
            raise ValueError(f"{section} must be a list of objects")
        ids = [item.get(id_field) for item in records]
        if any(not isinstance(value, str) or not value.strip() for value in ids):
            raise ValueError(f"Each {section} record needs a non-empty {id_field}")
        if len(ids) != len(set(ids)):
            raise ValueError(f"Duplicate {id_field} in {section}")
        validated[section] = records
    return validated


async def seed(path: Path) -> None:
    data = read_catalog(path)
    load_dotenv(ROOT / "workers" / "local.env", override=False)
    async with AsyncMongoClient(os.environ["MONGODB_URI"], timeoutMS=5000) as client:
        database = client.DaESD
        for section, (collection_name, id_field) in COLLECTIONS.items():
            for record in data[section]:
                await database[collection_name].replace_one(
                    {id_field: record[id_field]}, record, upsert=True
                )
            print(f"Loaded {len(data[section])} into DaESD.{collection_name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "file", nargs="?", type=Path, default=ROOT / "local" / "catalog.demo.json",
        help="JSON catalogue to upsert (default: local/catalog.demo.json)",
    )
    args = parser.parse_args()
    try:
        asyncio.run(seed(args.file))
    except (OSError, ValueError, KeyError, PyMongoError) as exc:
        parser.exit(1, f"Could not seed catalogue: {exc}\n")
