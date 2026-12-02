"""Stage step: replace every staging table in one transaction.

Either all files are staged or none is: a failed COPY or row-count check rolls back to the
previous load. The run itself is recorded outside that transaction, so failures stay visible.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from dataclasses import asdict

import psycopg
from psycopg import sql

from mtl_parking import __version__
from mtl_parking.loader.download import Downloaded
from mtl_parking.loader.validate import GEOM_COLUMN, Validated

log = logging.getLogger(__name__)


def _columns(v: Validated) -> list[str]:
    names = [col.target for col in v.source.columns]
    if GEOM_COLUMN in v.frame.columns:
        names.append("geom")
    return names


def _copy(cur: psycopg.Cursor, v: Validated) -> int:
    table = sql.Identifier("staging", v.source.key)
    cols = sql.SQL(", ").join(sql.Identifier(n) for n in ["src_row", *_columns(v)])
    count = 0
    with cur.copy(sql.SQL("COPY {} ({}) FROM STDIN").format(table, cols)) as copy:
        for count, row in enumerate(v.frame.iter_rows(), start=1):
            copy.write_row((count, *row))
    return count


def _start_run(conn: psycopg.Connection) -> int:
    with conn.transaction():
        row = conn.execute(
            "INSERT INTO meta.load_run (loader_version) VALUES (%s) RETURNING id", (__version__,)
        ).fetchone()
    if row is None:
        raise RuntimeError("INSERT ... RETURNING gave no row")
    return int(row[0])


def _finish_run(conn: psycopg.Connection, run_id: int, status: str, error: str | None) -> None:
    with conn.transaction():
        conn.execute(
            "UPDATE meta.load_run SET status = %s, error = %s, finished_at = now() WHERE id = %s",
            (status, error, run_id),
        )


def stage(
    conn: psycopg.Connection,
    validated: Sequence[Validated],
    downloads: dict[str, Downloaded] | None = None,
) -> int:
    """Stage all validated files; return the load run id. ``conn`` must be in autocommit."""
    failed = [v.report for v in validated if not v.report.ok]
    if failed:
        raise ValueError(f"refusing to stage, validation failed for: {[r.key for r in failed]}")
    downloads = downloads or {}
    run_id = _start_run(conn)
    try:
        with conn.transaction(), conn.cursor() as cur:
            tables = sql.SQL(", ").join(sql.Identifier("staging", v.source.key) for v in validated)
            cur.execute(sql.SQL("TRUNCATE {}").format(tables))
            for v in validated:
                copied = _copy(cur, v)
                cur.execute(
                    sql.SQL("SELECT count(*) FROM {}").format(
                        sql.Identifier("staging", v.source.key)
                    )
                )
                row = cur.fetchone()
                staged = int(row[0]) if row else -1
                if staged != v.report.rows or copied != v.report.rows:
                    raise RuntimeError(
                        f"{v.source.key}: {staged} rows staged, {v.report.rows} read"
                    )
                d = downloads.get(v.source.key)
                cur.execute(
                    """INSERT INTO meta.load_file (run_id, source_key, path, url,
                         portal_last_modified, downloaded_at, bytes, sha256, encoding, row_count,
                         issues)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (
                        run_id,
                        v.source.key,
                        v.source.path,
                        d.url if d else None,
                        d.portal_last_modified if d else None,
                        d.downloaded_at if d else None,
                        d.bytes if d else None,
                        d.sha256 if d else None,
                        v.report.encoding,
                        v.report.rows,
                        json.dumps([asdict(i) for i in v.report.issues], ensure_ascii=False),
                    ),
                )
                log.info("staged %-24s %8d rows", v.source.key, staged)
    except Exception as exc:
        _finish_run(conn, run_id, "failed", f"{type(exc).__name__}: {exc}")
        raise
    _finish_run(conn, run_id, "staged", None)
    return run_id
