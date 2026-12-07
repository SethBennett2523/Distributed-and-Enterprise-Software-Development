"""Deploy the executable models in processes/ to the selected Camunda environment.

Usage (from the repository root or workers/):
    python workers/deploy.py                 # every .bpmn/.dmn/.form below processes/
    python workers/deploy.py path/a.bpmn ... # specific files

CAMUNDA_ENV=local|cloud selects the cluster (see camunda_config.py).
"""

import argparse
import asyncio
import sys
from pathlib import Path

from camunda_orchestration_sdk import CamundaAsyncClient
from camunda_orchestration_sdk.errors import ApiError

from camunda_config import WORKERS_DIR, CamundaConfigError, load_camunda_environment

PROCESSES_DIR = WORKERS_DIR.parent / "processes"
SUFFIXES = (".bpmn", ".dmn", ".form")


def default_resources() -> list[Path]:
    resources = (p for p in PROCESSES_DIR.rglob("*") if p.is_file() and p.suffix in SUFFIXES)
    # Each process folder's forms precede its BPMN. Customer tracing is first
    # because the incident process calls it.
    return sorted(resources, key=lambda p: (str(p.parent), p.suffix != ".form", p.name))


def print_error(exc: ApiError) -> None:
    content = exc.content
    if isinstance(content, bytes):
        content = content.decode(errors="replace")
    print(f"    rejected ({exc.status_code}): {content}", file=sys.stderr, flush=True)


async def main(files: list[Path]) -> int:
    profile = load_camunda_environment()
    if not files:
        print(f"Nothing to deploy in {PROCESSES_DIR}", file=sys.stderr)
        return 1
    # One deployment per file, so one broken model does not block the others.
    failures = 0
    async with CamundaAsyncClient() as client:
        for path in files:
            print(f"Deploying {path.name} to {profile}", flush=True)
            try:
                result = await client.deploy_resources_from_files([path])
            except ApiError as exc:
                print_error(exc)
                failures += 1
                continue
            for proc in result.processes:
                print(f"    process {proc.process_definition_id} v{proc.process_definition_version}")
            for form in result.forms:
                print(f"    form {form.form_id} v{form.version}")
            for decision in result.decisions:
                print(f"    decision {decision.decision_definition_id} v{decision.version}")
    if failures:
        print(f"{failures} of {len(files)} file(s) failed to deploy.", file=sys.stderr)
    return 1 if failures else 0

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("files", nargs="*", type=Path)
    args = parser.parse_args()
    try:
        sys.exit(asyncio.run(main(args.files or default_resources())))
    except CamundaConfigError as exc:
        sys.exit(f"Configuration error: {exc}")
