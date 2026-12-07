"""Pure customer tracing operations over the current demo's process variables."""

from __future__ import annotations

from collections.abc import Mapping
import re


def require_text(data: Mapping[str, object], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a non-empty string")
    return value.strip()


def require_bool(data: Mapping[str, object], key: str) -> bool:
    value = data.get(key)
    if not isinstance(value, bool):
        raise ValueError(f"{key} must be a boolean")
    return value


def require_records(data: Mapping[str, object], key: str) -> list[dict[str, object]]:
    value = data.get(key)
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise ValueError(f"{key} must be a list of objects")
    return value


def identify_orders_data(variables: Mapping[str, object]) -> dict[str, object]:
    product_id = require_text(variables, "affectedProductID")
    orders = require_records(variables, "orders")
    matches: list[dict[str, object]] = []
    seen: set[str] = set()
    for order in orders:
        items = require_records(order, "items")
        if not any(item.get("productID") == product_id for item in items):
            continue
        order_id = require_text(order, "orderID")
        customer_id = require_text(order, "customerID")
        if order_id in seen:
            raise ValueError(f"Duplicate matching orderID: {order_id}")
        seen.add(order_id)
        matches.append({"orderID": order_id, "customerID": customer_id})
    return {"affectedOrders": matches, "affectedOrderIDs": [item["orderID"] for item in matches]}


def identify_customers_data(variables: Mapping[str, object]) -> dict[str, object]:
    affected_orders = require_records(variables, "affectedOrders")
    update_text = variables.get("orderIDsToUpdate")
    applied_change: dict[str, object] | None = None
    if update_text is not None:
        if not isinstance(update_text, str):
            raise ValueError("orderIDsToUpdate must be comma- or newline-separated text")
        order_ids_to_update = list(
            dict.fromkeys(value.strip() for value in re.split(r"[,\n]+", update_text) if value.strip())
        )
        if order_ids_to_update:
            action = require_text(variables, "orderUpdateAction")
            if action not in {"Add", "Remove"}:
                raise ValueError("orderUpdateAction must be Add or Remove")
            by_id = {require_text(order, "orderID"): order for order in affected_orders}
            if action == "Add":
                source_orders = {
                    require_text(order, "orderID"): order
                    for order in require_records(variables, "orders")
                }
                for order_id in order_ids_to_update:
                    if order_id not in source_orders:
                        raise ValueError(f"Order {order_id} is not present in orders")
                    by_id[order_id] = {
                        "orderID": order_id,
                        "customerID": require_text(source_orders[order_id], "customerID"),
                    }
            else:
                for order_id in order_ids_to_update:
                    by_id.pop(order_id, None)
            affected_orders = list(by_id.values())
            applied_change = {"action": action, "orderIDs": order_ids_to_update}

    customers = require_records(variables, "customers")
    by_id: dict[str, dict[str, object]] = {}
    for customer in customers:
        customer_id = require_text(customer, "customerID")
        if customer_id in by_id:
            raise ValueError(f"Duplicate customerID: {customer_id}")
        by_id[customer_id] = customer
    order_ids_by_customer: dict[str, list[str]] = {}
    for order in affected_orders:
        order_ids_by_customer.setdefault(require_text(order, "customerID"), []).append(
            require_text(order, "orderID")
        )

    affected_customers: list[dict[str, object]] = []
    missing_customer_ids: list[str] = []
    for customer_id, order_ids in order_ids_by_customer.items():
        customer = by_id.get(customer_id)
        if customer is None or not isinstance(customer.get("email"), str) or not customer["email"].strip():
            missing_customer_ids.append(customer_id)
            continue
        record: dict[str, object] = {
            "customerID": customer_id,
            "name": customer.get("name", "Customer"),
            "email": customer["email"].strip(),
            "orderIDs": order_ids,
        }
        if isinstance(customer.get("demoResponseText"), str):
            record["demoResponseText"] = customer["demoResponseText"]
        affected_customers.append(record)
    result: dict[str, object] = {
        "affectedOrders": affected_orders,
        "affectedOrderIDs": [require_text(order, "orderID") for order in affected_orders],
        "affectedCustomers": affected_customers,
        "missingCustomerIDs": missing_customer_ids,
    }
    if applied_change is not None:
        history = variables.get("manualOrderHistory", [])
        if not isinstance(history, list):
            raise ValueError("manualOrderHistory must be a list")
        result.update(
            {
                "manualOrderHistory": [*history, applied_change],
                "orderIDsToUpdate": "",
                "orderUpdateAction": "",
            }
        )
    return result


def check_orders_data(variables: Mapping[str, object]) -> dict[str, object]:
    affected_orders = require_records(variables, "affectedOrders")
    affected_customers = require_records(variables, "affectedCustomers")
    contactable = {require_text(customer, "customerID") for customer in affected_customers}
    unaccounted = {
        require_text(order, "orderID")
        for order in affected_orders
        if require_text(order, "customerID") not in contactable
    }
    expected = variables.get("expectedOrderIDs")
    if expected is not None:
        if not isinstance(expected, list) or not all(
            isinstance(value, str) and value.strip() for value in expected
        ):
            raise ValueError("expectedOrderIDs must be a list of non-empty strings")
        actual = {require_text(order, "orderID") for order in affected_orders}
        unaccounted.update(set(expected) - actual)
    return {
        "allOrdersAccountedFor": bool(affected_orders) and not unaccounted,
        "unaccountedOrderIDs": sorted(unaccounted),
    }


def load_template_data(variables: Mapping[str, object]) -> dict[str, object]:
    report_id = require_text(variables, "reportID")
    product = variables.get("productName") or require_text(variables, "affectedProductID")
    if not isinstance(product, str):
        raise ValueError("productName must be a string")
    description = require_text(variables, "incidentDescription")
    action = require_text(variables, "customerAction")
    customers = require_records(variables, "affectedCustomers")
    if not customers:
        raise ValueError("There are no contactable affected customers")

    notifications: list[dict[str, object]] = []
    for customer in customers:
        customer_id = require_text(customer, "customerID")
        email = require_text(customer, "email")
        order_ids = customer.get("orderIDs")
        if not isinstance(order_ids, list) or not order_ids or not all(
            isinstance(value, str) and value.strip() for value in order_ids
        ):
            raise ValueError("Each affected customer needs non-empty orderIDs")
        name = customer.get("name")
        greeting = name.strip() if isinstance(name, str) and name.strip() else "Customer"
        notification: dict[str, object] = {
            "notificationID": f"{report_id}:{customer_id}",
            "customerID": customer_id,
            "orderIDs": order_ids,
            "to": email,
            "subject": f"Product safety notice: {product}",
            "body": (
                f"Hello {greeting},\n\n"
                f"We are contacting you about {product} in order(s) {', '.join(order_ids)}.\n"
                f"Concern: {description}\n"
                f"What to do: {action}\n\n"
                f"Reference: {report_id}"
            ),
        }
        if "demoResponseText" in customer:
            notification["demoResponseText"] = customer["demoResponseText"]
        notifications.append(notification)
    return {"preparedNotifications": notifications}


def set_response_type_data(variables: Mapping[str, object]) -> dict[str, object]:
    if not require_bool(variables, "requiresResponse"):
        raise ValueError("SetResponseType must only run when requiresResponse is true")
    return {"ResponseID": require_text(variables, "reportID")}


def log_notifications_data(variables: Mapping[str, object]) -> dict[str, object]:
    attempts = require_records(variables, "notificationAttempts")
    if not attempts:
        raise ValueError("notificationAttempts is empty")
    if any(attempt.get("status") != "SIMULATED" for attempt in attempts):
        raise ValueError("Unexpected notification status in demo")
    return {
        "notificationLog": attempts,
        "notificationCount": len(attempts),
        "deliveryMode": "SIMULATED",
    }
