from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path

import polars as pl
import pytest

from mtl_parking.loader.sources import SOURCES, SOURCES_BY_KEY, Source
from mtl_parking.loader.validate import GEOM_COLUMN, decode, validate


@pytest.mark.parametrize("source", SOURCES, ids=lambda s: s.key)
def test_every_fixture_validates(source: Source, raw_dir: Path) -> None:
    v = validate(source, raw_dir, check_min_rows=False)
    assert v.report.ok, v.report.issues
    assert v.frame.height == v.report.rows > 0
    assert v.frame.columns[: len(source.columns)] == [c.target for c in source.columns]


def test_signs_are_typed(raw_dir: Path) -> None:
    v = validate(SOURCES_BY_KEY["sign"], raw_dir, check_min_rows=False)
    first = v.frame.row(0, named=True)
    assert first["poteau_id_pot"] == 59
    assert first["date_conception_pot"] == date(1999, 4, 15)
    assert first["description_rpa"] == "\\A EN TOUT TEMPS"
    assert first["x_mtm8"] == pytest.approx(300998.053)


def test_min_rows_floor_catches_truncated_files(raw_dir: Path) -> None:
    v = validate(SOURCES_BY_KEY["sign"], raw_dir)
    assert not v.report.ok
    assert any("truncated" in i.message for i in v.report.issues)


def test_windows_1252_files_are_decoded(raw_dir: Path) -> None:
    v = validate(SOURCES_BY_KEY["paid_place"], raw_dir, check_min_rows=False)
    assert v.report.encoding == "cp1252"
    assert v.frame["type_exploitation"][0] == "Régulier Payez-Partez"


def test_decode_prefers_utf8() -> None:
    assert decode("Réel".encode()) == ("Réel", "utf-8")
    assert decode("Réel".encode("cp1252")) == ("Réel", "cp1252")


def test_meter_quirks_are_warnings_not_errors(raw_dir: Path) -> None:
    v = validate(SOURCES_BY_KEY["paid_meter_off_street"], raw_dir, check_min_rows=False)
    assert v.report.ok
    assert "24:00:00" in v.frame["heure_fin"].to_list()  # valid in Postgres, kept as text
    assert [i.message for i in v.report.issues] == ["2 rows have 0,0 coordinates (no location)"]


def test_flags_parse(raw_dir: Path) -> None:
    v = validate(SOURCES_BY_KEY["paid_period"], raw_dir, check_min_rows=False)
    assert v.frame["lun"].dtype == pl.Boolean
    assert v.frame.row(0, named=True)["lun"] is True
    assert v.frame.row(0, named=True)["jeu"] is False


def test_geojson_becomes_ewkt(raw_dir: Path) -> None:
    v = validate(SOURCES_BY_KEY["street_segment"], raw_dir, check_min_rows=False)
    assert v.frame[GEOM_COLUMN][0].startswith("SRID=4326;LINESTRING(-73.74080484082164 ")
    assert v.frame["id_trc"][0] == 1010001


def _copy_with(raw_dir: Path, tmp_path: Path, rel: str, edit: str, replacement: str) -> Path:
    shutil.copytree(raw_dir, tmp_path, dirs_exist_ok=True)
    target = tmp_path / rel
    text = target.read_text()
    assert edit in text
    target.write_text(text.replace(edit, replacement, 1))
    return tmp_path


def test_missing_column_fails(raw_dir: Path, tmp_path: Path) -> None:
    raw = _copy_with(
        raw_dir, tmp_path, "signalisation-codification-rpa.csv", ",CODE_RPA\n", ",CODE\n"
    )
    v = validate(SOURCES_BY_KEY["rpa_code"], raw, check_min_rows=False)
    assert not v.report.ok
    assert v.report.issues[0].message == "missing columns: CODE_RPA"


def test_bad_number_fails_with_sample(raw_dir: Path, tmp_path: Path) -> None:
    raw = _copy_with(raw_dir, tmp_path, "poteaux-de-signalisation.csv", "\n51,", "\nabc,")
    v = validate(SOURCES_BY_KEY["pole"], raw, check_min_rows=False)
    messages = [i.message for i in v.report.issues]
    assert "POTEAU_ID_POT: 1 values are not int: ['abc']" in messages
    assert "POTEAU_ID_POT: 1 empty values (required)" in messages


def test_duplicate_key_fails(raw_dir: Path, tmp_path: Path) -> None:
    raw = _copy_with(raw_dir, tmp_path, "poteaux-de-signalisation.csv", "\n86,", "\n51,")
    v = validate(SOURCES_BY_KEY["pole"], raw, check_min_rows=False)
    assert any("must be unique" in i.message for i in v.report.issues)


def test_points_outside_montreal_fail(raw_dir: Path, tmp_path: Path) -> None:
    raw = _copy_with(
        raw_dir, tmp_path, "poteaux-de-signalisation.csv", "-73.548712,45.573509", "2.35,48.85"
    )
    v = validate(SOURCES_BY_KEY["pole"], raw, check_min_rows=False)
    assert not v.report.ok  # 1 of 25 rows is over the 1 % tolerance
    assert v.report.issues[0].message == "1 rows have coordinates outside the Montréal bbox"


def test_missing_file_is_an_error(tmp_path: Path) -> None:
    v = validate(SOURCES_BY_KEY["sign"], tmp_path)
    assert not v.report.ok
    assert "file not found" in v.report.issues[0].message
