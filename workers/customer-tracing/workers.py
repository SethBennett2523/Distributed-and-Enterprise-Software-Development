"""Placeholder handlers for job types declared on the customer-tracing BPMN."""

from camunda_orchestration_sdk import (
    CamundaAsyncClient,
    ConnectedJobContext,
    WorkerConfig,
)


async def identify_orders(job: ConnectedJobContext) -> dict[str, object]:
    job.log.info("IdentifyOrders")
    return {"workerStatus": "completed"}


async def identify_affected_cust(job: ConnectedJobContext) -> dict[str, object]:
    job.log.info("IdentifyAffectedCust")
    return {"workerStatus": "completed"}


async def check_orders(job: ConnectedJobContext) -> dict[str, object]:
    job.log.info("CheckOrders")
    return {"workerStatus": "completed"}


async def load_template_content(job: ConnectedJobContext) -> dict[str, object]:
    job.log.info("LoadTemplateContent")
    return {"workerStatus": "completed"}


async def send_email(job: ConnectedJobContext) -> dict[str, object]:
    job.log.info("SendEmail")
    return {"workerStatus": "completed"}


async def log_sent_emails(job: ConnectedJobContext) -> dict[str, object]:
    job.log.info("LogSentEmails")
    return {"workerStatus": "completed"}


async def set_response_type(job: ConnectedJobContext) -> dict[str, object]:
    job.log.info("SetResponseType")
    return {"workerStatus": "completed"}


async def customer_response(job: ConnectedJobContext) -> dict[str, object]:
    job.log.info("CustomerResponse")
    return {"workerStatus": "completed"}


def register_workers(client: CamundaAsyncClient) -> None:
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
            callback=callback,
            execution_strategy="async",
        )
