"""Forward-only SQL migrations.

Files named ``NNNN_name.sql`` in ``mtl_parking/db/migrations`` run in order, each in its own
transaction, and are recorded with a checksum. Editing a migration that already ran is an error:
add a new one instead.
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from importlib.resources import files

import psycopg

log = logging.getLogger(__name__)

NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")
LOCK_ID = 0x6D746C5F70617263  # "mtl_parc": one migrator at a time


@dataclass(frozen=True, slots=True)
class Migration:
    version: int
    name: str
    sql: str

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.sql.encode()).hexdigest()


def available() -> list[Migration]:
    folder = files("mtl_parking.db") / "migrations"
    found: list[Migration] = []
    for entry in folder.iterdir():
        match = NAME.match(entry.name)
        if match:
            found.append(Migration(int(match.group(1)), entry.name, entry.read_text("utf-8")))
    found.sort(key=lambda m: m.version)
    versions = [m.version for m in found]
    if len(set(versions)) != len(versions):
        raise RuntimeError(f"duplicate migration versions: {versions}")
    return found


def migrate(conn: psycopg.Connection) -> list[str]:
    """Apply pending migrations; return the names applied. ``conn`` must be in autocommit."""
    if not conn.autocommit:
        raise ValueError("migrate() needs an autocommit connection (one transaction per file)")
    conn.execute("SELECT pg_advisory_lock(%s)", (LOCK_ID,))
    try:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS public.schema_migration (
                 version    integer PRIMARY KEY,
                 name       text NOT NULL,
                 checksum   text NOT NULL,
                 applied_at timestamptz NOT NULL DEFAULT now())"""
        )
        rows = conn.execute(
            "SELECT version, name, checksum FROM public.schema_migration"
        ).fetchall()
        applied: dict[int, tuple[str, str]] = {int(v): (str(n), str(c)) for v, n, c in rows}
        done: list[str] = []
        for m in available():
            if m.version in applied:
                name, checksum = applied[m.version]
                if checksum != m.checksum:
                    raise RuntimeError(f"{m.name} changed after it was applied (as {name})")
                continue
            log.info("applying %s", m.name)
            with conn.transaction():
                conn.execute(m.sql.encode())  # bytes: run as a plain multi-statement script
                conn.execute(
                    "INSERT INTO public.schema_migration (version, name, checksum) "
                    "VALUES (%s, %s, %s)",
                    (m.version, m.name, m.checksum),
                )
            done.append(m.name)
        return done
    finally:
        conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK_ID,))
