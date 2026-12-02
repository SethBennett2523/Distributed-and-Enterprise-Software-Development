"""Job workers for the coffee-shop example process."""

import asyncio

from camunda_orchestration_sdk import CamundaAsyncClient

from camunda_config import load_camunda_environment
from workers import register_workers


async def main() -> None:
    load_camunda_environment()
    async with CamundaAsyncClient() as client:
        register_workers(client)
        print("Coffee-shop workers registered. Waiting for Camunda jobs...")
        await client.run_workers()


if __name__ == "__main__":
    asyncio.run(main())
