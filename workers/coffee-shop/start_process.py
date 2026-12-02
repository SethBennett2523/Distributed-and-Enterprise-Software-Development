import asyncio

from camunda_orchestration_sdk import (
    CamundaAsyncClient,
    ProcessCreationById,
    ProcessInstanceCreationInstructionByIdVariables,
)

from camunda_config import load_camunda_environment


async def main() -> None:
    load_camunda_environment()
    async with CamundaAsyncClient() as client:
        result = await client.create_process_instance(
            data=ProcessCreationById(
                process_definition_id="DESD_Coffee_Shop",
                variables=ProcessInstanceCreationInstructionByIdVariables.from_dict(
                    {}
                ),
            )
        )
        print("Started process instance:", result)


if __name__ == "__main__":
    asyncio.run(main())
