"""Start one instance of a deployed process.

Usage:
    python workers/start_process.py PROCESS_ID [--var key=value ...] [--vars '{"json": 1}']

Values given with --var are parsed as JSON when possible (numbers, true/false),
otherwise kept as strings. CAMUNDA_ENV=local|cloud selects the cluster.
"""

import argparse
import asyncio
import json
import sys

from camunda_orchestration_sdk import (
    CamundaAsyncClient,
    ProcessCreationById,
    ProcessInstanceCreationInstructionByIdVariables,
)
from camunda_orchestration_sdk.errors import ApiError

from camunda_config import CamundaConfigError, load_camunda_environment


def parse_variables(pairs: list[str], raw_json: str | None) -> dict[str, object]:
    variables: dict[str, object] = json.loads(raw_json) if raw_json else {}
    for pair in pairs:
        key, sep, value = pair.partition("=")
        if not sep or not key:
            raise SystemExit(f"--var expects key=value, got {pair!r}")
        try:
            variables[key] = json.loads(value)
        except json.JSONDecodeError:
            variables[key] = value
    return variables


async def main(process_id: str, variables: dict[str, object]) -> int:
    profile = load_camunda_environment()
    async with CamundaAsyncClient() as client:
        try:
            result = await client.create_process_instance(
                data=ProcessCreationById(
                    process_definition_id=process_id,
                    variables=ProcessInstanceCreationInstructionByIdVariables.from_dict(
                        variables
                    ),
                )
            )
        except ApiError as exc:
            print(f"Could not start {process_id} on {profile} ({exc.status_code}):", file=sys.stderr)
            print(exc.content.decode(errors="replace") if isinstance(exc.content, bytes) else exc.content, file=sys.stderr)
            return 1
    print(
        f"Started {process_id} on {profile}: instance {result.process_instance_key}"
        f" (definition version {result.process_definition_version})"
    )
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("process_id")
    parser.add_argument("--var", action="append", default=[], metavar="KEY=VALUE")
    parser.add_argument("--vars", metavar="JSON", help="variables as a JSON object")
    args = parser.parse_args()
    try:
        sys.exit(asyncio.run(main(args.process_id, parse_variables(args.var, args.vars))))
    except CamundaConfigError as exc:
        sys.exit(f"Configuration error: {exc}")
