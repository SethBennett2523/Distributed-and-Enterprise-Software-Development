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
from start_process import main as start_process


def required(prompt):
    while True:
        value = input(f"{prompt}: ").strip()
        if value:
            return value
        print("Enter a value to continue.")


def collect_case(kind):
    report_id = f"CASE-{uuid4().hex}"
    product_id = required("Product ID")
    product_name = required("Product name")
    data = {
        "reportID": report_id,
        "affectedProductID": product_id,
        "productName": product_name,
        "incidentDescription": required("What happened"),
        "customerAction": required("Action customers should take"),
        "orders": [],
        "customers": [],
    }
    if kind == "incident":
        producer_name = required("Producer name")
        producer_id = f"PROD-{uuid4().hex}"
        data.update(
            productID=product_id,
            reporter=required("Reported by"),
            producers=[{"producerID": producer_id, "name": producer_name}],
            products=[{"productID": product_id, "name": product_name,
                       "producerID": producer_id, "availabilityStatus": "ACTIVE"}],
        )

    order_ids = set()
    customers = {}
    while True:
        order_id = input("Affected order ID (Enter to finish): ").strip()
        if not order_id:
            if kind == "tracing" and not order_ids:
                print("Enter at least one order for customer tracing.")
                continue
            break
        if order_id in order_ids:
            print("That order is already included.")
            continue
        customer_id = required("Customer ID")
        if customer_id not in customers:
            customers[customer_id] = {"customerID": customer_id, "name": required("Customer name"),
                                      "email": required("Customer email")}
        data["orders"].append({"orderID": order_id, "customerID": customer_id,
                               "items": [{"productID": product_id}]})
        order_ids.add(order_id)
    data["customers"] = list(customers.values())
    return data


async def run(kind):
    os.environ["CAMUNDA_ENV"] = "local"
    load_camunda_environment()
    data = collect_case(kind)
    if kind == "incident":
        process, collection, field = "food-quality-incident-producer", "IncidentManagement", "incidentRecord"
    else:
        process, collection, field = "customer-tracing-marketplace", "CustomerTracing", "affectedOrders"

    print(f"Report ID: {data['reportID']}", flush=True)
    if await start_process(process, data):
        return 1
    async with AsyncMongoClient(os.environ["MONGODB_URI"], timeoutMS=5000) as client:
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
    except PyMongoError as exc:
        sys.exit(f"MongoDB readback failed: {exc}")
