"""Command line: ``mtl-parking-loader {download,validate,migrate,stage,build,all}``.

``all`` is the one command that rebuilds everything from the portal: download, validate every
file, apply migrations, stage everything in one transaction, then build the serving tables
(parsed rules, snapped poles, curb stretches) in another.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

from mtl_parking.config import Settings, connect, load_settings
from mtl_parking.db.migrate import migrate
from mtl_parking.loader.build import build
from mtl_parking.loader.download import download_all, read_manifest
from mtl_parking.loader.sources import SOURCES
from mtl_parking.loader.stage import stage
from mtl_parking.loader.validate import Validated, validate

log = logging.getLogger("mtl_parking.loader")


def _validate_all(raw_dir: Path, *, check_min_rows: bool) -> list[Validated]:
    results = [validate(s, raw_dir, check_min_rows=check_min_rows) for s in SOURCES]
    for v in results:
        r = v.report
        status = "ok" if r.ok else "FAILED"
        log.info("%-24s %-6s %8d rows  %-6s %s", r.key, status, r.rows, r.encoding, r.path)
        for issue in r.issues:
            log.log(
                logging.ERROR if issue.level == "error" else logging.WARNING, "  %s", issue.message
            )
    return results


def _migrate(settings: Settings) -> None:
    with connect(settings, autocommit=True) as conn:
        applied = migrate(conn)
    log.info("migrations applied: %s", ", ".join(applied) if applied else "none pending")


def _stage(settings: Settings, results: list[Validated]) -> int:
    if not all(v.report.ok for v in results):
        log.error("validation failed: nothing staged, the previous load stays in place")
        return 1
    with connect(settings, autocommit=True) as conn:
        run_id = stage(conn, results, read_manifest(settings.raw_dir))
    log.info("load run %d staged", run_id)
    return _build(settings, run_id)


def _build(settings: Settings, load_run_id: int | None = None) -> int:
    with connect(settings, autocommit=True) as conn:
        if load_run_id is None:
            row = conn.execute(
                "SELECT max(id) FROM meta.load_run WHERE status = 'staged'"
            ).fetchone()
            load_run_id = row[0] if row else None
        if load_run_id is None:
            log.error("nothing staged yet: run stage first")
            return 1
        run_id = build(conn, load_run_id)
    log.info("build run %d done", run_id)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mtl-parking-loader", description=__doc__)
    parser.add_argument(
        "command", choices=["download", "validate", "migrate", "stage", "build", "all"]
    )
    parser.add_argument("--raw-dir", type=Path, help="raw data folder (default: RAW_DATA_DIR)")
    parser.add_argument(
        "--no-min-rows", action="store_true", help="skip the truncated-file row floors (tests)"
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s")

    settings = load_settings()
    if args.raw_dir:
        settings = Settings(settings.database_url, settings.database_password_file, args.raw_dir)
    started = time.perf_counter()
    check = not args.no_min_rows
    code = 0
    match args.command:
        case "download":
            download_all(settings.raw_dir)
        case "validate":
            code = (
                0
                if all(v.report.ok for v in _validate_all(settings.raw_dir, check_min_rows=check))
                else 1
            )
        case "migrate":
            _migrate(settings)
        case "stage":
            _migrate(settings)
            code = _stage(settings, _validate_all(settings.raw_dir, check_min_rows=check))
        case "build":
            _migrate(settings)
            code = _build(settings)
        case "all":
            download_all(settings.raw_dir)
            results = _validate_all(settings.raw_dir, check_min_rows=check)
            _migrate(settings)
            code = _stage(settings, results)
        case _:  # pragma: no cover - argparse restricts choices
            code = 2
    log.info("%s finished in %.1f s (exit %d)", args.command, time.perf_counter() - started, code)
    return code


if __name__ == "__main__":
    sys.exit(main())
