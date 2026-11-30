"""Placeholder handlers for job types declared on the incident BPMN.

Marketplace service tasks that do not yet have a Zeebe task definition are
omitted until the diagram assigns them a type.
"""

from camunda_orchestration_sdk import (
    CamundaAsyncClient,
    ConnectedJobContext,
    WorkerConfig,
)


async def report_incident(job: ConnectedJobContext) -> dict[str, object]:
    job.log.info("ReportIncident")
    return {"workerStatus": "completed"}


async def provide_finding(job: ConnectedJobContext) -> dict[str, object]:
    job.log.info("ProvideFinding")
    return {"workerStatus": "completed"}


async def request_investigation(job: ConnectedJobContext) -> dict[str, object]:
    job.log.info("RequestInvestigation")
    return {"workerStatus": "completed"}


def register_workers(client: CamundaAsyncClient) -> None:
    handlers = (
        ("ReportIncident", report_incident),
        ("ProvideFinding", provide_finding),
        ("RequestInvestigation", request_investigation),
    )
    for job_type, callback in handlers:
        client.create_job_worker(
            config=WorkerConfig(
                job_type=job_type,
                job_timeout_milliseconds=30_000,
                max_concurrent_jobs=5,
                worker_name=f"incident-{job_type}",
            ),
            callback=callback,
            execution_strategy="async",
        )
