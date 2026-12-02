"""The API end to end on the fixture data, against a real PostGIS (Testcontainers)."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

from mtl_parking.config import Settings
from mtl_parking.db.migrate import migrate
from mtl_parking.engine.evaluate import TZ, allowed_for, evaluate
from mtl_parking.loader.build import build
from mtl_parking.loader.sources import SOURCES
from mtl_parking.loader.stage import stage
from mtl_parking.loader.validate import validate
from mtl_parking.web.app import create_app
from mtl_parking.web.catalog import load

pytestmark = pytest.mark.integration

AT = "2026-12-08T10:00"  # a Tuesday


@pytest.fixture
def built(db: psycopg.Connection, raw_dir: Path) -> psycopg.Connection:
    migrate(db)
    build(db, stage(db, [validate(s, raw_dir, check_min_rows=False) for s in SOURCES]))
    return db


@pytest.fixture
def client(built: psycopg.Connection, postgis_url: str) -> Iterator[TestClient]:
    url = make_conninfo(postgis_url.replace("+psycopg2", ""), dbname="t")
    app = create_app(Settings(url, None, Path("data/raw")), static_dir=Path("/nonexistent"))
    with TestClient(app) as c:
        yield c


def _point(db: psycopg.Connection, stretch_id: int) -> tuple[float, float]:
    row = db.execute(
        "SELECT ST_X(p), ST_Y(p) FROM (SELECT ST_LineInterpolatePoint(geom, 0.5) p "
        "FROM serving.curb_stretch WHERE stretch_id = %s) x",
        (stretch_id,),
    ).fetchone()
    assert row is not None
    return float(row[0]), float(row[1])


def _signed_stretch(db: psycopg.Connection) -> int:
    row = db.execute(
        "SELECT stretch_id FROM serving.curb_stretch WHERE cardinality(sign_ids) > 0 "
        "ORDER BY stretch_id LIMIT 1"
    ).fetchone()
    assert row is not None
    return int(row[0])


def test_health_and_meta(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    m = client.get("/api/meta").json()
    assert m["realtime_availability"] is False
    assert "CC BY 4.0" in m["attribution"]
    assert m["signs_dated"] is not None or "sign" in m["files"]


def test_health_is_503_before_any_build(db: psycopg.Connection, postgis_url: str) -> None:
    migrate(db)
    url = make_conninfo(postgis_url.replace("+psycopg2", ""), dbname="t")
    app = create_app(Settings(url, None, Path("data/raw")), static_dir=Path("/nonexistent"))
    with TestClient(app) as c:
        assert c.get("/health").status_code == 503
        assert c.get("/api/meta").status_code == 503


def test_spot_answers_both_sides_with_their_signs(
    client: TestClient, built: psycopg.Connection
) -> None:
    sid = _signed_stretch(built)
    lon, lat = _point(built, sid)
    r = client.get("/api/spot", params={"lon": lon, "lat": lat, "at": AT})
    assert r.status_code == 200
    body = r.json()
    ids = [s["stretch_id"] for s in body["sides"]]
    assert ids[0] == sid  # the stretch under the point comes first
    assert 1 <= len(ids) <= 2
    first = body["sides"][0]
    assert first["signs"] and all(s["text"] for s in first["signs"])
    assert first["side"] in {"n", "ne", "e", "se", "s", "sw", "w", "nw"}
    assert first["geometry"]["type"] == "LineString"

    # same verdict as the engine on the catalog
    cat = load(built)
    row = built.execute(
        "SELECT sign_ids FROM serving.curb_stretch WHERE stretch_id = %s", (sid,)
    ).fetchone()
    assert row is not None
    at = datetime.fromisoformat(AT).replace(tzinfo=TZ)
    v = evaluate(cat.stretch(sid, row[0]), at)
    assert first["status"] == v.status.value
    assert first["until"] == (v.until.isoformat() if v.until else None)


def test_spot_far_from_any_curb_is_empty(client: TestClient) -> None:
    r = client.get("/api/spot", params={"lon": -73.95, "lat": 45.70})
    assert r.status_code == 200 and r.json()["sides"] == []


def test_map_layer_is_geojson_with_a_status_per_stretch(
    client: TestClient, built: psycopg.Connection
) -> None:
    lon, lat = _point(built, _signed_stretch(built))
    bbox = f"{lon - 0.005},{lat - 0.004},{lon + 0.005},{lat + 0.004}"
    r = client.get("/api/stretches", params={"bbox": bbox, "at": AT})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/geo+json")
    fc = r.json()
    assert fc["type"] == "FeatureCollection" and fc["features"]
    statuses = {f["properties"]["s"] for f in fc["features"]}
    assert statuses <= {
        "no_stopping", "no_parking", "reserved", "unknown", "paid", "limited", "allowed",
        "no_signs",
    }  # fmt: skip


def test_nearby_only_lists_stretches_open_long_enough(
    client: TestClient, built: psycopg.Connection
) -> None:
    lon, lat = _point(built, _signed_stretch(built))
    body = client.get(
        "/api/nearby", params={"lon": lon, "lat": lat, "at": AT, "hours": 1, "radius": 1000}
    ).json()
    for res in body["results"]:
        assert res["status"] in {"allowed", "limited", "paid"}
        assert res["allowed_minutes"] == -1 or res["allowed_minutes"] >= 60
    dists = [res["distance_m"] for res in body["results"]]
    assert dists == sorted(dists)


def test_reminder_matches_the_engine(client: TestClient, built: psycopg.Connection) -> None:
    cat = load(built)
    at = datetime.fromisoformat(AT).replace(tzinfo=TZ)
    seen: set[int] = set()
    for sid, sign_ids in built.execute(
        "SELECT stretch_id, sign_ids FROM serving.curb_stretch WHERE cardinality(sign_ids) > 0"
    ).fetchall():
        v = evaluate(cat.stretch(sid, sign_ids), at)
        span = allowed_for(v, at)
        r = client.get("/api/reminder.ics", params={"stretch": sid, "at": AT, "lang": "en"})
        if span is None or v.status.value == "no_signs":
            assert r.status_code == 409
        elif span.days > 100:
            assert r.status_code == 422
        else:
            assert r.status_code == 200, r.text
            assert r.headers["content-type"].startswith("text/calendar")
            assert "SUMMARY:Move the car" in r.text
            seen.add(sid)
    assert client.get("/api/reminder.ics", params={"stretch": 10**9}).status_code == 404


def test_bad_input_is_refused(client: TestClient) -> None:
    assert client.get("/api/spot", params={"lon": 0, "lat": 0}).status_code == 422
    assert client.get("/api/spot", params={"lon": -73.6, "lat": 45.5, "at": "x"}).status_code == 422
    assert client.get("/api/stretches", params={"bbox": "-73.9,45.4,-73.5,45.6"}).status_code == 413
    assert (
        client.get("/api/nearby", params={"lon": -73.6, "lat": 45.5, "hours": 500}).status_code
        == 422
    )
    assert (
        client.get("/api/spot", params={"lon": -73.6, "lat": 45.5, "user": "astronaut"}).status_code
        == 422
    )


def test_security_headers_and_no_point_in_the_log(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="mtl_parking.web"):
        r = client.get("/api/spot", params={"lon": -73.581234, "lat": 45.521234})
    csp = r.headers["content-security-policy"]
    assert "frame-ancestors 'self' https://mathuverse.dev" in csp
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "geolocation=(self)" in r.headers["permissions-policy"]
    logged = " ".join(m.getMessage() for m in caplog.records)
    assert "/api/spot" in logged
    assert "73.58" not in logged and "45.52" not in logged and "testclient" not in logged


def test_paid_layer_agrees_with_the_regulations(
    client: TestClient, built: psycopg.Connection
) -> None:
    from mtl_parking.web.paid import load_regulations  # noqa: PLC0415

    row = built.execute(
        "SELECT p.longitude, p.latitude, p.no_place, r.code FROM staging.paid_place p "
        "JOIN staging.paid_place_regulation pr USING (no_place) "
        "JOIN staging.paid_regulation r USING (code) WHERE r.type = 'U' ORDER BY 3 LIMIT 1"
    ).fetchone()
    assert row is not None
    lon, lat, no, code = row
    bbox = f"{lon - 0.002},{lat - 0.002},{lon + 0.002},{lat + 0.002}"
    regs = load_regulations(built)
    for when in (AT, "2026-12-08T23:30", "2026-12-13T08:00"):
        r = client.get("/api/paid", params={"bbox": bbox, "at": when})
        assert r.status_code == 200
        fc = r.json()
        place = next(f for f in fc["features"] if f["id"] == no)
        expected = regs[code].in_force(datetime.fromisoformat(when).replace(tzinfo=TZ))
        assert place["properties"]["paid_now"] is expected
        assert place["properties"]["paid_hours"] == [p.as_json() for p in regs[code].periods]
