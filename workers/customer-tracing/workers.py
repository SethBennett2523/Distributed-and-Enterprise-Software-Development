"""Camunda job handlers for the customer tracing demonstration.

Order and customer records come from process variables. ``SendEmail`` publishes
a BPMN message to the simulated customer process; it never sends real email.
The data operations live in ``logic.py`` so a database and email adapter can be
added without changing the job type registration.
"""

from __future__ import annotations

from datetime import datetime, timezone

from camunda_orchestration_sdk import (
    CamundaAsyncClient,
    ConnectedJobContext,
    MessagePublicationRequest,
    MessagePublicationRequestVariables,
    WorkerConfig,
)

from logic import (
    check_orders_data,
    identify_customers_data,
    identify_orders_data,
    load_template_data,
    log_notifications_data,
    require_bool,
    require_records,
    require_text,
    set_response_type_data,
)

MESSAGE_TTL_MS = 8 * 24 * 60 * 60 * 1000


async def identify_orders(job: ConnectedJobContext) -> dict[str, object]:
    result = identify_orders_data(job.variables.to_dict())
    job.log.info("Identified {} affected orders", len(result["affectedOrders"]))
    return result


async def identify_affected_cust(job: ConnectedJobContext) -> dict[str, object]:
    result = identify_customers_data(job.variables.to_dict())
    job.log.info("Identified {} contactable customers", len(result["affectedCustomers"]))
    return result


async def check_orders(job: ConnectedJobContext) -> dict[str, object]:
    result = check_orders_data(job.variables.to_dict())
    job.log.info("Order coverage complete: {}", result["allOrdersAccountedFor"])
    return result


async def load_template_content(job: ConnectedJobContext) -> dict[str, object]:
    result = load_template_data(job.variables.to_dict())
    job.log.info("Prepared {} notifications", len(result["preparedNotifications"]))
    return result


async def set_response_type(job: ConnectedJobContext) -> dict[str, object]:
    return set_response_type_data(job.variables.to_dict())


async def send_email(job: ConnectedJobContext) -> dict[str, object]:
    """Publish simulated notifications with stable message IDs for retry safety."""
    variables = job.variables.to_dict()
    notifications = require_records(variables, "preparedNotifications")
    report_id = require_text(variables, "reportID")
    requires_response = require_bool(variables, "requiresResponse")
    if not notifications:
        raise ValueError("preparedNotifications must contain at least one customer")
    if requires_response and len(notifications) != 1:
        raise ValueError(
            "The current BPMN waits for one customer response; response-required "
            "cases must have exactly one affected customer"
        )

    response_id = require_text(variables, "ResponseID") if requires_response else report_id
    prepared = []
    seen_customers: set[str] = set()
    for notification in notifications:
        customer_id = require_text(notification, "customerID")
        if customer_id in seen_customers:
            raise ValueError(f"Duplicate prepared notification for customer {customer_id}")
        seen_customers.add(customer_id)
        order_ids = notification.get("orderIDs")
        if not isinstance(order_ids, list) or not order_ids or not all(
            isinstance(value, str) and value.strip() for value in order_ids
        ):
            raise ValueError("Each notification needs non-empty orderIDs")
        prepared.append(
            (
                customer_id,
                order_ids,
                require_text(notification, "notificationID"),
                require_text(notification, "to"),
                require_text(notification, "subject"),
                require_text(notification, "body"),
                notification.get("demoResponseText"),
            )
        )

    attempts: list[dict[str, object]] = []
    for customer_id, order_ids, notification_id, recipient, subject, body, reply in prepared:
        message_id = f"recall:{report_id}:{customer_id}"
        will_respond = requires_response and isinstance(reply, str) and bool(reply.strip())
        await job.client.publish_message(
            data=MessagePublicationRequest(
                name="RecallNotification",
                correlation_key=order_ids[0],
                message_id=message_id,
                time_to_live=MESSAGE_TTL_MS,
                variables=MessagePublicationRequestVariables.from_dict(
                    {
                        "reportID": report_id,
                        "orderID": order_ids[0],
                        "orderIDs": order_ids,
                        "customerID": customer_id,
                        "recipientEmail": recipient,
                        "notificationSubject": subject,
                        "notificationBody": body,
                        "ResponseID": response_id,
                        "requiresResponse": requires_response,
                        "willRespond": will_respond,
                        "responseText": reply.strip() if will_respond else "",
                    }
                ),
            )
        )
        attempts.append(
            {
                "reportID": report_id,
                "customerID": customer_id,
                "orderIDs": order_ids,
                "notificationID": notification_id,
                "status": "SIMULATED",
                "channel": "BPMN_MESSAGE",
                "messageID": message_id,
                "attemptedAt": datetime.now(timezone.utc).isoformat(),
            }
        )

    job.log.info("Published {} simulated recall notifications", len(attempts))
    return {"notificationAttempts": attempts, "allNotificationsPublished": True}


async def log_sent_emails(job: ConnectedJobContext) -> dict[str, object]:
    return log_notifications_data(job.variables.to_dict())


async def customer_response(job: ConnectedJobContext) -> dict[str, object]:
    """Publish a fixture response from the simulated customer process."""
    variables = job.variables.to_dict()
    response_id = require_text(variables, "ResponseID")
    response_text = require_text(variables, "responseText")
    customer_id = require_text(variables, "customerID")
    report_id = require_text(variables, "reportID")
    await job.client.publish_message(
        data=MessagePublicationRequest(
            name="CustomerResponse",
            correlation_key=response_id,
            message_id=f"response:{response_id}:{customer_id}",
            time_to_live=MESSAGE_TTL_MS,
            variables=MessagePublicationRequestVariables.from_dict(
                {
                    "ResponseID": response_id,
                    "reportID": report_id,
                    "customerID": customer_id,
                    "responseText": response_text,
                    "respondedAt": datetime.now(timezone.utc).isoformat(),
                }
            ),
        )
    )
    job.log.info("Published simulated customer response")
    return {"responsePublished": True}


def register_workers(client: CamundaAsyncClient, record_writer=None) -> None:
    handlers = (
        ("IdentifyOrders", identify_orders),
        ("IdentifyAffectedCust", identify_affected_cust),
        ("CheckOrders", check_orders),
        ("LoadTemplateContent", load_template_content),
        ("SendEmail", send_email),
        ("LogSentEmails", log_sent_emails),
        ("SetResponseType", set_response_type),
        ("CustomerResponse", customer_response),
    )
    for job_type, callback in handlers:
        client.create_job_worker(
            config=WorkerConfig(
                job_type=job_type,
                job_timeout_milliseconds=30_000,
                max_concurrent_jobs=5,
                worker_name=f"customer-tracing-{job_type}",
            ),
            callback=record_writer(callback) if record_writer else callback,
            execution_strategy="async",
        )
