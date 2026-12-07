"""Demo incident operations over process variables; no external records change."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone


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


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def status_change(variables: Mapping[str, object], status: str) -> dict[str, object]:
    history = variables.get("incidentHistory", [])
    if not isinstance(history, list):
        raise ValueError("incidentHistory must be a list")
    return {
        "incidentStatus": status,
        "incidentHistory": [*history, {"status": status, "at": now_utc()}],
    }


def validate_incident_report(variables: Mapping[str, object]) -> dict[str, object]:
    require_text(variables, "reportID")
    require_text(variables, "incidentDescription")
    require_text(variables, "customerAction")
    require_records(variables, "products")
    require_records(variables, "producers")
    require_records(variables, "orders")
    require_records(variables, "customers")
    return {"reportValidated": True}


def register_incident(variables: Mapping[str, object]) -> dict[str, object]:
    require_text(variables, "reportID")
    return {"incidentRegisteredAt": now_utc()}


def create_incident_record(variables: Mapping[str, object]) -> dict[str, object]:
    result = status_change(variables, "OPEN")
    result["incidentRecord"] = {
        "reportID": require_text(variables, "reportID"),
        "productID": variables.get("productID", ""),
        "description": require_text(variables, "incidentDescription"),
        "reportedBy": variables.get("reporter", "producer"),
        "registeredAt": variables.get("incidentRegisteredAt", now_utc()),
    }
    return result


def identify_affected_product(variables: Mapping[str, object]) -> dict[str, object]:
    product_id = variables.get("productID")
    if not isinstance(product_id, str) or not product_id.strip():
        return {"productIdentified": False}
    for product in require_records(variables, "products"):
        if product.get("productID") == product_id.strip():
            return {
                "productIdentified": True,
                "affectedProductID": product_id.strip(),
                "productName": require_text(product, "name"),
                "producerID": require_text(product, "producerID"),
            }
    return {"productIdentified": False}


def identify_producer(variables: Mapping[str, object]) -> dict[str, object]:
    product_id = require_text(variables, "productID")
    product = next(
        (p for p in require_records(variables, "products") if p.get("productID") == product_id),
        None,
    )
    if product is None:
        raise ValueError(f"Product {product_id} is not present in products")
    producer_id = require_text(product, "producerID")
    producer = next(
        (p for p in require_records(variables, "producers") if p.get("producerID") == producer_id),
        None,
    )
    if producer is None:
        raise ValueError(f"Producer {producer_id} is not present in producers")
    return {
        "affectedProductID": product_id,
        "productName": require_text(product, "name"),
        "producerID": producer_id,
        "producerName": require_text(producer, "name"),
    }


def record_investigation_finding(variables: Mapping[str, object]) -> dict[str, object]:
    finding = require_text(variables, "findingSummary")
    result = status_change(variables, "INVESTIGATED")
    result["investigationFinding"] = {
        "summary": finding,
        "producerConfirmedRisk": require_bool(variables, "findingConfirmsRisk"),
        "evidence": variables.get("investigationEvidence", ""),
    }
    return result


def record_pending_identification(variables: Mapping[str, object]) -> dict[str, object]:
    return status_change(variables, "PENDING_IDENTIFICATION")


def record_no_confirmed_risk(variables: Mapping[str, object]) -> dict[str, object]:
    if require_bool(variables, "riskConfirmed"):
        raise ValueError("RecordNoConfirmedRisk cannot run when riskConfirmed is true")
    return status_change(variables, "NO_CONFIRMED_RISK")


def suspend_product(variables: Mapping[str, object]) -> dict[str, object]:
    if not require_bool(variables, "suspensionAuthorised"):
        raise ValueError("Product suspension requires human authorisation")
    product_id = require_text(variables, "affectedProductID")
    products = require_records(variables, "products")
    updated = []
    found = False
    for product in products:
        copy = dict(product)
        if copy.get("productID") == product_id:
            copy["availabilityStatus"] = "SUSPENDED"
            found = True
        updated.append(copy)
    if not found:
        raise ValueError(f"Product {product_id} is not present in products")
    return {
        "products": updated,
        "productStatus": "SUSPENDED",
        "productSuspendedAt": now_utc(),
    }


def record_suspension_decision(variables: Mapping[str, object]) -> dict[str, object]:
    if variables.get("productStatus") != "SUSPENDED":
        raise ValueError("Product must be suspended before recording the decision")
    return status_change(variables, "PRODUCT_SUSPENDED")


def record_outstanding_actions(variables: Mapping[str, object]) -> dict[str, object]:
    notes = require_text(variables, "furtherInvestigationNotes")
    result = status_change(variables, "FURTHER_INVESTIGATION_PENDING")
    result["outstandingActions"] = notes
    return result


def update_incident_status(variables: Mapping[str, object]) -> dict[str, object]:
    if not require_bool(variables, "readyForClosure") or not require_bool(
        variables, "closureApproved"
    ):
        raise ValueError("Closure requires review and approval")
    return status_change(variables, "CLOSED")
