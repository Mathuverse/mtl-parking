"""Validate step: read a raw file, check its shape and types, return a typed frame.

Errors stop the load (nothing is staged). Warnings are data quirks worth reporting but not worth
refusing a file for; they are recorded with the load run.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, cast

import polars as pl

from mtl_parking.loader.sources import MTL_BBOX, Col, Kind, Source

Level = Literal["error", "warning"]

GEOM_COLUMN = "geom_ewkt"
# Outside-the-bbox points are tolerated up to this share of rows (then they fail the file).
MAX_OUT_OF_BBOX_SHARE = 0.01
TIME_PATTERN = r"^(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d$|^24:00:00$"
FLAG_VALUES: dict[str, bool] = {
    **dict.fromkeys(("1", "True", "true", "TRUE"), True),
    **dict.fromkeys(("0", "False", "false", "FALSE"), False),
}


@dataclass(frozen=True, slots=True)
class Issue:
    level: Level
    message: str


@dataclass(slots=True)
class FileReport:
    key: str
    path: str
    encoding: str = ""
    rows: int = 0
    issues: list[Issue] = field(default_factory=list[Issue])

    @property
    def ok(self) -> bool:
        return not any(i.level == "error" for i in self.issues)

    def error(self, message: str) -> None:
        self.issues.append(Issue("error", message))

    def warning(self, message: str) -> None:
        self.issues.append(Issue("warning", message))


@dataclass(frozen=True, slots=True)
class Validated:
    source: Source
    frame: pl.DataFrame  # target column names, typed; GeoJSON adds GEOM_COLUMN
    report: FileReport


def decode(raw: bytes) -> tuple[str, str]:
    """The Agence de mobilité durable files mix UTF-8 and Windows-1252 within one dataset."""
    try:
        return raw.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        return raw.decode("cp1252"), "cp1252"


def _read_csv(source: Source, raw_dir: Path, report: FileReport) -> pl.DataFrame | None:
    text, report.encoding = decode((raw_dir / source.path).read_bytes())
    frame = pl.read_csv(text.encode(), infer_schema=False)
    expected = [col.source for col in source.columns]
    missing = [name for name in expected if name not in frame.columns]
    extra = [name for name in frame.columns if name not in expected]
    if missing:
        report.error(f"missing columns: {', '.join(missing)}")
        return None
    if extra:
        report.warning(f"ignored new columns: {', '.join(extra)}")
    return frame.select(expected)


def _linestring_ewkt(geometry: dict[str, Any] | None) -> str | None:
    if geometry is None or geometry.get("type") != "LineString":
        return None
    coords = cast("list[list[float]]", geometry["coordinates"])
    points = ", ".join(f"{float(p[0])!r} {float(p[1])!r}" for p in coords)
    return f"SRID=4326;LINESTRING({points})"


def _read_geojson(source: Source, raw_dir: Path, report: FileReport) -> pl.DataFrame | None:
    text, report.encoding = decode((raw_dir / source.path).read_bytes())
    doc = cast("dict[str, Any]", json.loads(text))
    features = cast("list[dict[str, Any]]", doc.get("features") or [])
    names = [col.source for col in source.columns]
    if features:
        missing = [n for n in names if n not in features[0].get("properties", {})]
        if missing:
            report.error(f"missing properties: {', '.join(missing)}")
            return None
    data: dict[str, list[str | None]] = {n: [] for n in [*names, GEOM_COLUMN]}
    not_linestring = 0
    for feature in features:
        props = cast("dict[str, Any]", feature.get("properties") or {})
        for n in names:
            value = props.get(n)
            data[n].append(None if value is None else str(value))
        ewkt = _linestring_ewkt(feature.get("geometry"))
        not_linestring += ewkt is None
        data[GEOM_COLUMN].append(ewkt)
    if not_linestring:
        report.error(f"{not_linestring} features are not LineStrings")
    return pl.DataFrame(data, schema=dict.fromkeys(data, pl.String))


def _cast(series: pl.Series, type_: Col) -> pl.Series:
    s = series.str.strip_chars()
    match type_:
        case Col.TEXT:
            return series
        case Col.INT:
            return s.cast(pl.Float64, strict=False).cast(pl.Int64, strict=False)
        case Col.FLOAT:
            return s.cast(pl.Float64, strict=False)
        case Col.DATE:
            return s.str.strptime(pl.Date, "%Y-%m-%d", strict=False)
        case Col.TIME:
            ok = s.str.contains(TIME_PATTERN)
            return pl.select(pl.when(ok).then(s)).to_series().alias(series.name)
        case Col.FLAG:
            return s.replace_strict(FLAG_VALUES, default=None, return_dtype=pl.Boolean)


def _type_columns(frame: pl.DataFrame, source: Source, report: FileReport) -> pl.DataFrame:
    out: list[pl.Series] = []
    for col in source.columns:
        raw = frame[col.source]
        typed = _cast(raw, col.type).alias(col.target)
        present = raw.is_not_null() & (raw.str.strip_chars() != "")
        failed = present & typed.is_null()
        if failed.any():
            sample = raw.filter(failed).unique().head(3).to_list()
            report.error(f"{col.source}: {failed.sum()} values are not {col.type}: {sample}")
        if col.required and typed.is_null().any():
            report.error(f"{col.source}: {typed.is_null().sum()} empty values (required)")
        out.append(typed)
    if GEOM_COLUMN in frame.columns:
        out.append(frame[GEOM_COLUMN])
    return pl.DataFrame(out)


def _check_rows(frame: pl.DataFrame, source: Source, report: FileReport, *, min_rows: bool) -> None:
    report.rows = frame.height
    if min_rows and frame.height < source.min_rows:
        report.error(f"{frame.height} rows, expected at least {source.min_rows} (truncated?)")
    if source.unique:
        dupes = frame.select(source.unique).is_duplicated().sum()
        if dupes:
            report.error(f"{dupes} rows share a {'+'.join(source.unique)} value (must be unique)")
    if source.lon_lat:
        lon, lat = (frame[n] for n in source.lon_lat)
        min_lon, min_lat, max_lon, max_lat = MTL_BBOX
        zero = (lon == 0) & (lat == 0)
        if zero.any():
            report.warning(f"{zero.sum()} rows have 0,0 coordinates (no location)")
        inside = lon.is_between(min_lon, max_lon) & lat.is_between(min_lat, max_lat)
        outside = int((~inside & ~zero).sum())
        if outside:
            share = outside / max(frame.height, 1)
            message = f"{outside} rows have coordinates outside the Montréal bbox"
            if share > MAX_OUT_OF_BBOX_SHARE:
                report.error(message)
            else:
                report.warning(message)


def validate(source: Source, raw_dir: Path, *, check_min_rows: bool = True) -> Validated:
    report = FileReport(key=source.key, path=source.path)
    empty = pl.DataFrame()
    if not (raw_dir / source.path).exists():
        report.error("file not found (run the download step)")
        return Validated(source, empty, report)
    reader = _read_csv if source.kind is Kind.CSV else _read_geojson
    frame = reader(source, raw_dir, report)
    if frame is None:
        return Validated(source, empty, report)
    typed = _type_columns(frame, source, report)
    _check_rows(typed, source, report, min_rows=check_min_rows)
    return Validated(source, typed, report)
