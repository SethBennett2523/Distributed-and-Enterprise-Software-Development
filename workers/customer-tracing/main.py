"""Job workers for the customer-tracing process."""

import asyncio
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))  # workers/, for camunda_config

from camunda_orchestration_sdk import CamundaAsyncClient

from camunda_config import load_camunda_environment
from mongo_records import record_writer
from workers import register_workers


async def main() -> None:
    profile = load_camunda_environment()
    async with CamundaAsyncClient() as client, record_writer(profile, "CustomerTracing") as writer:
        register_workers(client, writer)
        print(f"Customer-tracing workers registered. Waiting for Camunda jobs ({profile})...", flush=True)
        await client.run_workers()


if __name__ == "__main__":
    asyncio.run(main())
