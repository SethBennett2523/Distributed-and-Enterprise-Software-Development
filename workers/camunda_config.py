"""Shared Camunda connection settings for every worker and script.

CAMUNDA_ENV picks which settings file is loaded:

- ``cloud`` (default): ``workers/credentials.env``. Gitignored. Decrypt it from
  ``workers/credentials.enc.env`` with ``make decrypt`` (see docs/SECRETS.md),
  or create it from ``workers/credentials.env.example``.
- ``local``: ``workers/local.env``. Committed, holds no secrets, and points at
  the local Camunda started from ``local/docker-compose.yaml``.

Variables already exported in the shell take precedence over the file.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

WORKERS_DIR = Path(__file__).resolve().parent

PROFILES: dict[str, Path] = {
    "cloud": WORKERS_DIR / "credentials.env",
    "local": WORKERS_DIR / "local.env",
}

OAUTH_REQUIRED = ("CAMUNDA_CLIENT_ID", "CAMUNDA_CLIENT_SECRET", "CAMUNDA_OAUTH_URL")


class CamundaConfigError(RuntimeError):
    """Raised when the selected environment is missing required settings."""


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def load_camunda_environment() -> str:
    """Load the selected profile into os.environ, validate it, and return its name."""
    profile = (_env("CAMUNDA_ENV") or "cloud").lower()
    if profile not in PROFILES:
        raise CamundaConfigError(
            f"CAMUNDA_ENV={profile!r} is not recognised; use one of: "
            + ", ".join(sorted(PROFILES))
        )

    env_file = PROFILES[profile]
    if env_file.is_file():
        load_dotenv(env_file, override=False)

    rest_address = _env("CAMUNDA_REST_ADDRESS") or _env("ZEEBE_REST_ADDRESS")
    if not rest_address:
        hint = (
            "Run `make decrypt` (docs/SECRETS.md) or create it from "
            "workers/credentials.env.example, or set CAMUNDA_ENV=local."
            if profile == "cloud"
            else "Restore workers/local.env from git."
        )
        raise CamundaConfigError(
            f"Set CAMUNDA_REST_ADDRESS in {env_file.relative_to(WORKERS_DIR.parent)} "
            f"or in the environment (CAMUNDA_ENV={profile}). {hint}"
        )

    strategy = _env("CAMUNDA_AUTH_STRATEGY").upper()
    if strategy == "OAUTH":
        missing = [name for name in OAUTH_REQUIRED if not _env(name)]
        if missing:
            raise CamundaConfigError(
                "CAMUNDA_AUTH_STRATEGY=OAUTH but these are not set: "
                + ", ".join(missing)
            )

    return profile

