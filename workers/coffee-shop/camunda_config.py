"""Load and validate the remote Camunda connection settings."""

import os
from pathlib import Path

from dotenv import load_dotenv


def load_camunda_environment() -> None:
    env_file = Path(__file__).resolve().parents[1] / "credentials.env"
    if env_file.is_file():
        load_dotenv(env_file, override=False)

    rest_address = (
        os.environ.get("CAMUNDA_REST_ADDRESS")
        or os.environ.get("ZEEBE_REST_ADDRESS")
        or ""
    ).strip()
    if not rest_address:
        raise RuntimeError(
            "Set CAMUNDA_REST_ADDRESS in "
            "workers/credentials.env or in the environment."
        )
