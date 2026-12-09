"""Job workers for the process-variable food quality incident demonstration."""

from __future__ import annotations

from collections.abc import Callable

from camunda_orchestration_sdk import (
    CamundaAsyncClient,
    ConnectedJobContext,
    MessagePublicationRequest,
    MessagePublicationRequestVariables,
    WorkerConfig,
)

from incident_logic import (
    create_incident_record,
    identify_affected_product,
    identify_producer,
    record_investigation_finding,
    record_no_confirmed_risk,
    record_outstanding_actions,
    record_pending_identification,
    record_suspension_decision,
    register_incident,
    require_bool,
    require_text,
    suspend_product,
    update_incident_status,
    validate_incident_report,
)

MESSAGE_TTL_MS = 8 * 24 * 60 * 60 * 1000


async def publish(job: ConnectedJobContext, name: str, payload: dict[str, object]) -> None:
    report_id = require_text(payload, "reportID")
    await job.client.publish_message(
        data=MessagePublicationRequest(
            name=name,
            correlation_key=report_id,
            message_id=f"{name}:{report_id}",
            time_to_live=MESSAGE_TTL_MS,
            variables=MessagePublicationRequestVariables.from_dict(payload),
        )
    )
    job.log.info("Published {} for incident {}", name, report_id)


async def report_incident(job: ConnectedJobContext) -> dict[str, object]:
    variables = job.variables.to_dict()
    validate_incident_report(variables)
    fields = (
        "reportID", "productID", "incidentDescription", "customerAction", "reporter",
        "products", "producers", "orders", "customers", "expectedOrderIDs",
    )
    payload = {key: variables[key] for key in fields if key in variables}
    await publish(job, "FoodQualityIncidentReported", payload)
    return {"incidentReportPublished": True}


async def provide_finding(job: ConnectedJobContext) -> dict[str, object]:
    variables = job.variables.to_dict()
    payload: dict[str, object] = {
        "reportID": require_text(variables, "reportID"),
        "findingSummary": require_text(variables, "findingSummary"),
        "findingConfirmsRisk": require_bool(variables, "findingConfirmsRisk"),
        "investigationEvidence": variables.get("investigationEvidence", ""),
    }
    await publish(job, "IncidentInvestigationFinding", payload)
    return {"findingPublished": True}


async def request_investigation(job: ConnectedJobContext) -> dict[str, object]:
    variables = job.variables.to_dict()
    payload = {
        "reportID": require_text(variables, "reportID"),
        "productID": require_text(variables, "affectedProductID"),
        "producerID": require_text(variables, "producerID"),
        "incidentDescription": require_text(variables, "incidentDescription"),
    }
    await publish(job, "IncidentInvestigationRequest", payload)
    return {"investigationRequested": True}


async def notify_producer_suspension(job: ConnectedJobContext) -> dict[str, object]:
    variables = job.variables.to_dict()
    if variables.get("productStatus") != "SUSPENDED":
        raise ValueError("A suspension notice requires productStatus=SUSPENDED")
    payload = {
        "reportID": require_text(variables, "reportID"),
        "productID": require_text(variables, "affectedProductID"),
        "producerID": require_text(variables, "producerID"),
        "productStatus": "SUSPENDED",
        "suspensionReason": variables.get("suspensionReason", ""),
    }
    await publish(job, "ProductSuspended", payload)
    return {"suspensionNoticePublished": True}


def wrap_operation(
    operation: Callable[[dict[str, object]], dict[str, object]],
) -> Callable[[ConnectedJobContext], object]:
    async def callback(job: ConnectedJobContext) -> dict[str, object]:
        return operation(job.variables.to_dict())

    return callback


OPERATIONS = {
    "ValidateIncidentReport": validate_incident_report,
    "RegisterIncident": register_incident,
    "CreateIncidentRecord": create_incident_record,
    "IdentifyAffectedProduct": identify_affected_product,
    "IdentifyProducer": identify_producer,
    "RecordInvestigationFinding": record_investigation_finding,
    "RecordPendingIdentification": record_pending_identification,
    "RecordNoConfirmedRisk": record_no_confirmed_risk,
    "SuspendProduct": suspend_product,
    "RecordSuspensionDecision": record_suspension_decision,
    "RecordOutstandingActions": record_outstanding_actions,
    "UpdateIncidentStatus": update_incident_status,
}


def register_workers(client: CamundaAsyncClient, record_writer=None) -> None:
    handlers = {
        "ReportIncident": report_incident,
        "ProvideFinding": provide_finding,
        "RequestInvestigation": request_investigation,
        "NotifyProducerSuspension": notify_producer_suspension,
        **{name: wrap_operation(operation) for name, operation in OPERATIONS.items()},
    }
    for job_type, callback in handlers.items():
        client.create_job_worker(
            config=WorkerConfig(
                job_type=job_type,
                job_timeout_milliseconds=30_000,
                max_concurrent_jobs=5,
                worker_name=f"incident-{job_type}",
            ),
            callback=record_writer(callback) if record_writer else callback,
            execution_strategy="async",
        )
