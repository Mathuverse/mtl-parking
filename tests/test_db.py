"""Migrations and staging against a real PostGIS (Testcontainers)."""

from __future__ import annotations

from pathlib import Path
from typing import LiteralString, cast

import psycopg
import pytest
from psycopg import sql

from mtl_parking.db.migrate import available, migrate
from mtl_parking.loader.build import build
from mtl_parking.loader.sources import SOURCES
from mtl_parking.loader.stage import stage
from mtl_parking.loader.validate import Validated, validate

pytestmark = pytest.mark.integration


def _validated(raw_dir: Path) -> list[Validated]:
    return [validate(s, raw_dir, check_min_rows=False) for s in SOURCES]


def _count(db: psycopg.Connection, table: str) -> int:
    query = sql.SQL("SELECT count(*) FROM {}").format(sql.SQL(cast("LiteralString", table)))
    row = db.execute(query).fetchone()
    assert row is not None
    return int(row[0])


def test_migrations_apply_once(db: psycopg.Connection) -> None:
    assert migrate(db) == [m.name for m in available()]
    assert migrate(db) == []


def test_edited_migration_is_refused(db: psycopg.Connection) -> None:
    migrate(db)
    db.execute("UPDATE public.schema_migration SET checksum = 'x' WHERE version = 1")
    with pytest.raises(RuntimeError, match="changed after it was applied"):
        migrate(db)


def test_migration_needs_postgis(postgis_url: str) -> None:
    with psycopg.connect(postgis_url, autocommit=True) as admin:
        admin.execute("DROP DATABASE IF EXISTS nogis WITH (FORCE)")
        admin.execute("CREATE DATABASE nogis")
    with (
        psycopg.connect(postgis_url, dbname="nogis", autocommit=True) as conn,
        pytest.raises(psycopg.errors.RaiseException, match="PostGIS is not installed"),
    ):
        migrate(conn)


def test_staging_tables_match_the_source_registry(db: psycopg.Connection) -> None:
    migrate(db)
    for s in SOURCES:
        rows = db.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'staging' AND table_name = %s",
            (s.key,),
        ).fetchall()
        columns = {r[0] for r in rows}
        expected = {c.target for c in s.columns} | {"src_row"}
        assert expected <= columns, (s.key, expected - columns)
        assert columns - expected <= {"geom", "geom_mtm8"}, (s.key, columns - expected)


def test_stage_loads_every_fixture_with_geometry(db: psycopg.Connection, raw_dir: Path) -> None:
    migrate(db)
    validated = _validated(raw_dir)
    run_id = stage(db, validated)
    for v in validated:
        assert _count(db, f"staging.{v.source.key}") == v.report.rows
    row = db.execute(
        "SELECT ST_Distance(geom_mtm8, ST_Transform(geom, 32188)) "
        "FROM staging.sign WHERE src_row = 1"
    ).fetchone()
    assert row is not None and row[0] < 0.1  # given MTM8 X/Y agrees with lon/lat
    assert _count(db, "staging.street_segment WHERE ST_Length(geom_mtm8) > 0") == 17
    assert _count(db, "staging.paid_meter_off_street WHERE geom IS NULL") == 2  # the 0,0 rows
    status = db.execute("SELECT status FROM meta.load_run WHERE id = %s", (run_id,)).fetchone()
    assert status == ("staged",)
    assert _count(db, f"meta.load_file WHERE run_id = {run_id}") == len(SOURCES)


def test_a_failed_stage_keeps_the_previous_load(db: psycopg.Connection, raw_dir: Path) -> None:
    migrate(db)
    good = _validated(raw_dir)
    stage(db, good)
    before = _count(db, "staging.sign")

    broken = _validated(raw_dir)
    broken[-1].report.rows += 1  # the last table's row-count check will fail mid-transaction
    with pytest.raises(RuntimeError, match="rows staged"):
        stage(db, broken)

    assert _count(db, "staging.sign") == before
    statuses = [r[0] for r in db.execute("SELECT status FROM meta.load_run ORDER BY id")]
    assert statuses == ["staged", "failed"]


def test_invalid_files_are_never_staged(db: psycopg.Connection, tmp_path: Path) -> None:
    migrate(db)
    with pytest.raises(ValueError, match="validation failed"):
        stage(db, [validate(SOURCES[0], tmp_path)])
    assert _count(db, "meta.load_run") == 0


def test_build_fills_the_serving_tables(db: psycopg.Connection, raw_dir: Path) -> None:
    migrate(db)
    run = stage(db, _validated(raw_dir))
    build_id = build(db, run)
    live = _count(db, "staging.sign WHERE description_rep = 'Réel'")
    plates = _count(
        db,
        "staging.road_sign r WHERE description_rep = 'Réel' AND description_cat = 'STAT-PANONCEAUX'"
        " AND poteau_id_pot IN (SELECT poteau_id_pot FROM staging.sign"
        " WHERE description_rep = 'Réel')",
    )
    assert plates >= 1  # the fixture has a permit plate on a parking pole
    live += plates
    assert _count(db, "serving.sign") == live
    assert _count(db, "serving.sign WHERE source = 'road_sign'") == plates
    assert _count(db, "serving.pole") == _count(
        db, "(SELECT DISTINCT poteau_id_pot FROM staging.sign WHERE description_rep = 'Réel') p"
    )
    assert _count(db, "serving.curb_stretch WHERE geom IS NULL") == 0
    assert _count(db, "serving.curb_stretch") >= 2  # at least both curbs of one segment
    row = db.execute(
        "SELECT status, stats FROM meta.build_run WHERE id = %s", (build_id,)
    ).fetchone()
    assert row is not None and row[0] == "built"
    assert row[1]["live_signs"] == live
    # rebuilding replaces, never duplicates
    build(db, run)
    assert _count(db, "serving.sign") == live
