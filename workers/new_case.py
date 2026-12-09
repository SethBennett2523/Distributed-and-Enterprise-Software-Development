"""Create a fresh local workflow case and print its worker-written MongoDB record."""

import argparse
import asyncio
import json
import os
import sys
from uuid import uuid4

from pymongo import AsyncMongoClient
from pymongo.errors import PyMongoError

from camunda_config import load_camunda_environment
from catalog import load_case_catalog
from start_process import main as start_process


def required(prompt):
    while True:
        value = input(f"{prompt}: ").strip()
        if value:
            return value
        print("Enter a value to continue.")


async def collect_case(kind, database):
    product_id = required("Product ID")
    catalog = await load_case_catalog(database, product_id, incident=kind == "incident")
    data = {
        "reportID": f"CASE-{uuid4().hex}",
        **catalog,
        "incidentDescription": required("What happened"),
        "customerAction": required("Action customers should take"),
    }
    if kind == "incident":
        data["reporter"] = required("Reported by")
    return data


async def run(kind):
    os.environ["CAMUNDA_ENV"] = "local"
    load_camunda_environment()
    if kind == "incident":
        process, collection, field = "food-quality-incident-producer", "IncidentManagement", "incidentRecord"
    else:
        process, collection, field = "customer-tracing-marketplace", "CustomerTracing", "affectedOrders"

    async with AsyncMongoClient(os.environ["MONGODB_URI"], timeoutMS=5000) as client:
        data = await collect_case(kind, client.DaESD)
        print(f"Loaded {len(data['orders'])} orders and {len(data['customers'])} customers from MongoDB.")
        print(f"Report ID: {data['reportID']}", flush=True)
        if await start_process(process, data):
            return 1
        query = {"reportID": data["reportID"], field: {"$exists": True}}
        for _ in range(60):
            record = await client.DaESD[collection].find_one(query)
            if record:
                print(f"Read back from DaESD.{collection}:")
                print(json.dumps(record, indent=2))
                return 0
            await asyncio.sleep(1)
    print("The workflow started. Check the local workers and look up the report ID above.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("incident", "tracing"))
    try:
        sys.exit(asyncio.run(run(parser.parse_args().kind)))
    except (EOFError, KeyboardInterrupt):
        sys.exit("Intake interrupted.")
    except ValueError as exc:
        sys.exit(f"Cannot start case: {exc}")
    except PyMongoError as exc:
        sys.exit(f"MongoDB operation failed: {exc}")
