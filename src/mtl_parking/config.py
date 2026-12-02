"""Settings from the environment (and an optional ``.env`` file for local runs)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import psycopg

DEFAULT_DATABASE_URL = "postgresql://parking:parking@localhost:5434/parking"  # docker-compose.yml


@dataclass(frozen=True, slots=True)
class Settings:
    database_url: str
    # File holding the password (a Docker secret on the homelab). Overrides any password in the URL.
    database_password_file: Path | None
    raw_dir: Path


def read_dotenv(path: Path) -> dict[str, str]:
    """Minimal KEY=VALUE reader: comments, blank lines and optional quotes."""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text().splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        values[key.strip()] = value.strip().strip("\"'")
    return values


def load_settings(env: Mapping[str, str] | None = None, dotenv: Path | None = None) -> Settings:
    merged = {**read_dotenv(dotenv or Path(".env")), **(env if env is not None else os.environ)}
    password_file = merged.get("DATABASE_PASSWORD_FILE")
    return Settings(
        database_url=merged.get("DATABASE_URL", DEFAULT_DATABASE_URL),
        database_password_file=Path(password_file) if password_file else None,
        raw_dir=Path(merged.get("RAW_DATA_DIR", "data/raw")),
    )


def connect(settings: Settings, *, autocommit: bool = False) -> psycopg.Connection:
    password = None
    if settings.database_password_file:
        password = settings.database_password_file.read_text().strip()
    return psycopg.connect(
        settings.database_url,
        autocommit=autocommit,
        application_name="mtl-parking-loader",
        password=password,  # None is dropped: the URL's password (if any) applies
    )
