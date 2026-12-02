import uuid

from camunda_orchestration_sdk import (
    CamundaAsyncClient,
    ConnectedJobContext,
    JobError,
    MessagePublicationRequest,
    MessagePublicationRequestVariables,
    WorkerConfig,
)


async def process_payment(job: ConnectedJobContext) -> dict[str, object]:
    variables = job.variables.to_dict()

    try:
        quantity = int(variables.get("quantity", 1))
    except (TypeError, ValueError):
        raise ValueError("quantity must be a positive integer")
    if quantity < 1:
        raise ValueError("quantity must be a positive integer")

    method_value = variables.get("paymentType", variables.get("paymentMethod", "Cash"))
    method = str(method_value).strip() or "Cash"

    order_value = variables.get("orderNumber")
    if isinstance(order_value, str) and order_value.strip():
        order = order_value.strip()
    else:
        order = f"ORD-{uuid.uuid4().hex[:8].upper()}"

    try:
        attempts = int(variables.get("paymentAttempts", 0))
    except (TypeError, ValueError):
        attempts = 0
    attempts = max(attempts, 0)

    method_normalized = method.lower()
    if method_normalized in {"cash", "cash payment"}:
        status = "SUCCESS"
    else:
        decision_value = variables.get(
            "paymentDecision",
            variables.get("cardDecision", variables.get("paymentResult", "")),
        )
        decision = str(decision_value).strip().lower()

        if decision in {"approve", "approved", "success"}:
            status = "SUCCESS"
        elif decision in {"decline", "declined", "fail", "failed"}:
            attempts += 1
            if attempts >= 3:
                raise JobError(
                    "PAYMENT_RETRIES_EXCEEDED",
                    "Card payment declined after three attempts",
                )
            status = "FAILED"
        else:
            raise ValueError(
                "paymentDecision must be Approve or Decline for card payment"
            )

    return {
        "orderNumber": order,
        "totalAmount": quantity * 2,
        "paymentType": method,
        "paymentAttempts": attempts,
        "paymentStatus": status,
        "paymentMessage": "Simulated payment " + status.lower(),
    }


async def send_delay_notice(job: ConnectedJobContext) -> dict[str, object]:
    variables = job.variables.to_dict()
    order_number = variables.get("orderNumber")

    if not isinstance(order_number, str) or not order_number.strip():
        raise ValueError("orderNumber must be a non-empty string")
    order_number = order_number.strip()

    await job.client.publish_message(
        data=MessagePublicationRequest(
            name="delay_notification",
            correlation_key=order_number,
            message_id=f"delay_notification:{order_number}",
            time_to_live=60_000,
            variables=MessagePublicationRequestVariables.from_dict(
                {"orderNumber": order_number}
            ),
        )
    )

    job.log.info(f"Published delay_notification for {order_number}")
    return {"delayNoticeSent": True}


async def send_request_for_refund(
    job: ConnectedJobContext,
) -> dict[str, object]:
    variables = job.variables.to_dict()
    order_number = variables.get("orderNumber")

    if not isinstance(order_number, str) or not order_number.strip():
        raise ValueError("orderNumber must be a non-empty string")
    order_number = order_number.strip()

    job.log.info(f"REFUND WORKER ACTIVATED for {order_number}")
    await job.client.publish_message(
        data=MessagePublicationRequest(
            name="request_refund",
            correlation_key=order_number,
            message_id=f"request_refund:{order_number}",
            time_to_live=60_000,
            variables=MessagePublicationRequestVariables.from_dict(
                {"orderNumber": order_number}
            ),
        )
    )
    job.log.info(f"Published request_refund for {order_number}")

    return {"refundRequestSent": True}


async def process_refund(job: ConnectedJobContext) -> dict[str, object]:
    variables = job.variables.to_dict()
    total_amount = variables.get("totalAmount")

    try:
        refund_amount = int(total_amount)
    except (TypeError, ValueError):
        try:
            refund_amount = float(total_amount)
        except (TypeError, ValueError):
            raise ValueError("totalAmount must be a number")

    return {
        "refundStatus": "SUCCESS",
        "refundAmount": refund_amount,
        "refundMessage": "Simulated refund completed",
    }


def register_workers(client: CamundaAsyncClient) -> None:
    client.create_job_worker(
        config=WorkerConfig(
            job_type="ProcessPayment",
            job_timeout_milliseconds=30_000,
            max_concurrent_jobs=5,
            worker_name="coffee-ProcessPayment",
        ),
        callback=process_payment,
        execution_strategy="async",
    )
    client.create_job_worker(
        config=WorkerConfig(
            job_type="SendDelayNotice",
            job_timeout_milliseconds=30_000,
            max_concurrent_jobs=5,
            worker_name="coffee-delay-notification",
        ),
        callback=send_delay_notice,
        execution_strategy="async",
    )
    client.create_job_worker(
        config=WorkerConfig(
            job_type="send_request_for_refund",
            job_timeout_milliseconds=30_000,
            max_concurrent_jobs=5,
            worker_name="customer-send_request_for_refund",
        ),
        callback=send_request_for_refund,
        execution_strategy="async",
    )
    client.create_job_worker(
        config=WorkerConfig(
            job_type="process_refund",
            job_timeout_milliseconds=30_000,
            max_concurrent_jobs=5,
            worker_name="coffee-ProcessRefund",
        ),
        callback=process_refund,
        execution_strategy="async",
    )
