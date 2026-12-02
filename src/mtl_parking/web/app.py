"""The API and the static front end: ``uvicorn mtl_parking.web.app:app``.

Read-only. Every answer is computed from the latest build in PostGIS and the in-memory catalog of
sign rules; nothing about a visitor is stored, and the access log keeps neither IPs nor query
strings (the query is where the map point is).
"""

from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, LiteralString

import psycopg
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg_pool import ConnectionPool
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address

from mtl_parking.config import Settings, load_settings
from mtl_parking.engine.evaluate import TZ, Driver, allowed_for, evaluate
from mtl_parking.rules.model import UserClass
from mtl_parking.web.answers import (
    PARKABLE,
    Row,
    answer,
    driver_from,
    rules_key,
    status_of,
    stays_allowed,
)
from mtl_parking.web.catalog import Catalog, CatalogHolder
from mtl_parking.web.ics import move_by_event
from mtl_parking.web.paid import PLACES_SQL, Regulation, load_regulations, place_feature

log = logging.getLogger("mtl_parking.web")

# Greater Montréal, generously: requests outside it are refused before touching the database.
LON_MIN, LON_MAX, LAT_MIN, LAT_MAX = -74.1, -73.4, 45.35, 45.75
MAX_BBOX_LON, MAX_BBOX_LAT = 0.03, 0.02  # about 2.3 km x 2.2 km: zoom 15 on a laptop screen
MAX_FEATURES = 8000
MAX_PAID = 5000
SPOT_RADIUS_M = 40
NEARBY_LIMIT = 10
MAX_AHEAD = timedelta(days=366)
ATTRIBUTION = (
    "Données ouvertes de la Ville de Montréal et de l'Agence de mobilité durable (CC BY 4.0)"
)
DISCLAIMER = {
    "fr": "La signalisation sur place a toujours préséance. Démo, pas un avis juridique.",
    "en": "Posted signs on the street always take precedence. A demo, not legal advice.",
}


# --- settings -------------------------------------------------------------------------------------


def _env_list(name: str, default: str) -> list[str]:
    return [x.strip() for x in os.environ.get(name, default).split(",") if x.strip()]


def conninfo(settings: Settings) -> tuple[str, dict[str, Any]]:
    kwargs: dict[str, Any] = {"application_name": "mtl-parking-web"}
    if settings.database_password_file:
        kwargs["password"] = settings.database_password_file.read_text().strip()
    return settings.database_url, kwargs


# --- inputs ---------------------------------------------------------------------------------------

Lon = Annotated[float, Query(ge=LON_MIN, le=LON_MAX, description="longitude (WGS 84)")]
Lat = Annotated[float, Query(ge=LAT_MIN, le=LAT_MAX, description="latitude (WGS 84)")]
At = Annotated[
    str | None,
    Query(
        max_length=40,
        description="ISO 8601 time; without an offset it is read as Montréal time. Default: now",
    ),
]
Users = Annotated[
    list[UserClass] | None,
    Query(max_length=4, description="user classes the driver belongs to (permits)"),
]


def parse_at(at: str | None, now: datetime) -> datetime:
    if not at:
        return now
    try:
        t = datetime.fromisoformat(at)
    except ValueError as e:
        raise HTTPException(422, "at: expected an ISO 8601 date and time") from e
    if t.tzinfo is None:
        t = t.replace(tzinfo=TZ)
    if abs(t - now) > MAX_AHEAD:
        raise HTTPException(422, "at: must be within a year of today")
    return t.astimezone(TZ)


def parse_bbox(bbox: str) -> tuple[float, float, float, float]:
    try:
        w, s, e, n = (float(x) for x in bbox.split(","))
    except ValueError as err:
        raise HTTPException(422, "bbox: expected west,south,east,north") from err
    if not (LON_MIN <= w < e <= LON_MAX and LAT_MIN <= s < n <= LAT_MAX):
        raise HTTPException(422, "bbox: outside Montréal or empty")
    if e - w > MAX_BBOX_LON or n - s > MAX_BBOX_LAT:
        raise HTTPException(413, "bbox: too large, zoom in")
    return w, s, e, n


# --- SQL ------------------------------------------------------------------------------------------

BBOX_SQL = """
SELECT stretch_id, sign_ids, ST_AsGeoJSON(geom, 5)
FROM serving.curb_stretch
WHERE geom && ST_MakeEnvelope(%s, %s, %s, %s, 4326)
LIMIT %s
"""

# The answer for one stretch: its geometry, length, distance from the point and which side of the
# street it is on (azimuth from the closest point of the centre line to the stretch's middle).
ROW_COLUMNS = """
c.stretch_id, c.segment_id, c.side, c.street, c.borough, c.sign_ids, c.end_m - c.start_m,
{distance},
ST_Azimuth(ST_ClosestPoint(g.geom_mtm8, ST_LineInterpolatePoint(ST_Transform(c.geom, 32188), 0.5)),
           ST_LineInterpolatePoint(ST_Transform(c.geom, 32188), 0.5)),
ST_AsGeoJSON(c.geom, 6)
"""

POINT = "ST_Transform(ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326), 32188)"

SPOT_SQL = f"""
WITH p AS (SELECT {POINT} AS pt),
nearest AS (
  SELECT c.segment_id FROM serving.curb_stretch c, p
  WHERE c.geom && ST_Transform(ST_Expand(p.pt, %(r)s), 4326)
    AND ST_DWithin(ST_Transform(c.geom, 32188), p.pt, %(r)s)
  ORDER BY ST_Transform(c.geom, 32188) <-> p.pt LIMIT 1
)
SELECT DISTINCT ON (c.side)
  {ROW_COLUMNS.format(distance="ST_Distance(ST_Transform(c.geom, 32188), p.pt)")}
FROM serving.curb_stretch c
JOIN nearest n ON n.segment_id = c.segment_id
JOIN staging.street_segment g ON g.id_trc = c.segment_id
CROSS JOIN p
ORDER BY c.side, ST_Transform(c.geom, 32188) <-> p.pt
"""  # noqa: S608 - built from constants only

ONE_SQL = f"""
SELECT {ROW_COLUMNS.format(distance="NULL::float8")}
FROM serving.curb_stretch c
JOIN staging.street_segment g ON g.id_trc = c.segment_id
WHERE c.stretch_id = %(id)s
"""  # noqa: S608 - built from constants only

# Candidates for "where can I park": stretches with signs within the radius, closest first. The
# envelope uses the GiST index on geom; the distance is then measured in metres (MTM zone 8).
NEARBY_SQL = f"""
WITH p AS (SELECT {POINT} AS pt)
SELECT c.stretch_id, c.sign_ids, ST_Distance(ST_Transform(c.geom, 32188), p.pt) AS d,
       c.segment_id, c.side
FROM serving.curb_stretch c, p
WHERE c.geom && ST_Transform(ST_Expand(p.pt, %(r)s), 4326)
  AND cardinality(c.sign_ids) > 0
  AND ST_DWithin(ST_Transform(c.geom, 32188), p.pt, %(r)s)
ORDER BY d
LIMIT 2000
"""  # noqa: S608 - built from constants only

QUALITY_SQL: dict[str, LiteralString] = {
    "by_borough": """
        SELECT coalesce(borough, '?'), count(*), count(rule)
        FROM serving.sign WHERE attached_to IS NULL GROUP BY 1 ORDER BY 2 DESC
    """,
    "unparsed": """
        SELECT text, unparsed_reason, count(*) FROM serving.sign
        WHERE rule IS NULL AND attached_to IS NULL GROUP BY 1, 2 ORDER BY 3 DESC LIMIT 40
    """,
    "reasons": """
        SELECT split_part(unparsed_reason, ':', 1), count(*) FROM serving.sign
        WHERE rule IS NULL AND attached_to IS NULL GROUP BY 1 ORDER BY 2 DESC
    """,
    "poles": """
        SELECT count(*), count(segment_id), count(*) FILTER (WHERE candidates > 1) FROM serving.pole
    """,
    "curb": """
        SELECT coalesce(borough, '?'),
               round((sum(end_m - start_m) FILTER (WHERE cardinality(sign_ids) > 0)
                      / 1000)::numeric, 1),
               round((sum(end_m - start_m) / 1000)::numeric, 1)
        FROM serving.curb_stretch GROUP BY 1 ORDER BY 3 DESC
    """,
}

# Measured offline and published in docs/ (how: docs/parser-report.md, docs/phase3-report.md).
MEASURED = {
    "parser_precision": {
        "right": 107,
        "parsed": 107,
        "sample": 147,
        "wilson_low": 96.5,
        "wilson_high": 100.0,
        "parser": "f94a6f7",
        "doc": "docs/parser-report.md",
    },
    "paid_crosscheck": {
        "compared": 18152,
        "same_schedule_pct": 58.8,
        "space_moments_pct": 92.4,
        "doc": "docs/paid-crosscheck.md",
    },
}

META_SQL = """
SELECT b.id, b.finished_at, b.stats, f.source_key, f.portal_last_modified, f.downloaded_at
FROM meta.build_run b
JOIN meta.load_file f ON f.run_id = b.load_run_id
WHERE b.id = %s
"""


def _row(r: tuple[Any, ...]) -> Row:
    return Row(
        stretch_id=r[0], segment_id=r[1], side=r[2], street=(r[3] or "").strip() or None,
        borough=r[4], sign_ids=r[5],
        length_m=r[6], distance_m=r[7], azimuth=r[8], geometry=json.loads(r[9]) if r[9] else None,
    )  # fmt: skip


# --- app ------------------------------------------------------------------------------------------


def client_key(request: Request) -> str:
    """Rate-limit key. Behind the homelab's Cloudflare tunnel every request reaches the app from
    Traefik, so the visitor's address is Cloudflare's ``CF-Connecting-IP`` (trusted only when
    ``TRUST_CF_HEADER=1``: the app is then reachable through the tunnel alone). Never logged."""
    if os.environ.get("TRUST_CF_HEADER") == "1":
        cf = request.headers.get("cf-connecting-ip")
        if cf:
            return cf
    return get_remote_address(request)


def _log_to_stderr() -> None:
    # uvicorn configures only its own loggers; without this the request log goes nowhere.
    if not log.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(handler)
        log.setLevel(logging.INFO)


def create_app(settings: Settings | None = None, static_dir: Path | None = None) -> FastAPI:  # noqa: PLR0915
    settings = settings or load_settings()
    _log_to_stderr()
    url, kwargs = conninfo(settings)
    pool = ConnectionPool(url, kwargs=kwargs, min_size=1, max_size=8, open=False)
    catalog = CatalogHolder()
    limiter = Limiter(
        key_func=client_key,
        default_limits=[os.environ.get("RATE_LIMIT", "120/minute")],
        headers_enabled=True,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        pool.open()
        try:
            with pool.connection() as conn:
                catalog.get(conn)  # warm: the first click should not pay for loading the rules
        except (psycopg.Error, LookupError) as e:
            log.warning("catalog not loaded at startup: %s", e)
        yield
        pool.close()

    app = FastAPI(
        title="Can I Park Here? MTL",
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )
    app.state.limiter = limiter

    def too_many(_request: Request, exc: Exception) -> Response:
        detail = str(exc.detail) if isinstance(exc, RateLimitExceeded) else "rate limited"
        return JSONResponse({"detail": f"too many requests: {detail}"}, status_code=429)

    app.add_exception_handler(RateLimitExceeded, too_many)
    app.add_middleware(SlowAPIMiddleware)
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_env_list("CORS_ORIGINS", "https://mathuverse.dev"),
        allow_methods=["GET"],
        allow_headers=[],
    )
    frame = " ".join(_env_list("FRAME_ANCESTORS", "https://mathuverse.dev"))
    csp = "; ".join(
        [
            "default-src 'self'",
            "script-src 'self'",
            "worker-src 'self' blob:",
            "style-src 'self' 'unsafe-inline'",
            "img-src 'self' data: blob: https://tiles.openfreemap.org",
            "font-src 'self'",
            "connect-src 'self' https://tiles.openfreemap.org",
            "object-src 'none'",
            "base-uri 'none'",
            f"frame-ancestors 'self' {frame}",
        ]
    )

    @app.middleware("http")
    async def headers_and_log(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        started = time.perf_counter()
        response = await call_next(request)
        ms = (time.perf_counter() - started) * 1000
        h = response.headers
        h["Content-Security-Policy"] = csp
        h["X-Content-Type-Options"] = "nosniff"
        h["Referrer-Policy"] = "no-referrer"
        h["Permissions-Policy"] = "geolocation=(self), camera=(), microphone=()"
        h["Cross-Origin-Opener-Policy"] = "same-origin"
        h["Server-Timing"] = f"app;dur={ms:.1f}"
        # No IP, no query string: the query holds the map point.
        log.info("%s %s %d %.1fms", request.method, request.url.path, response.status_code, ms)
        return response

    def cat(conn: psycopg.Connection) -> Catalog:
        try:
            return catalog.get(conn)
        except LookupError as e:
            raise HTTPException(503, "no data loaded yet") from e

    def now() -> datetime:
        return datetime.now(TZ)

    @app.get("/health", include_in_schema=False)
    @limiter.exempt  # pyright: ignore[reportUnknownMemberType] - untyped in slowapi
    def health() -> Response:
        try:
            with pool.connection(timeout=2) as conn:
                c = catalog.get(conn)
                conn.execute("SELECT 1 FROM serving.curb_stretch LIMIT 1")
        except (psycopg.Error, LookupError, TimeoutError) as e:
            return JSONResponse({"status": "unavailable", "detail": type(e).__name__}, 503)
        return JSONResponse({"status": "ok", "build": c.build_id})

    @app.get("/api/meta")
    def meta() -> dict[str, Any]:
        with pool.connection() as conn:
            c = cat(conn)
            rows = conn.execute(META_SQL, (c.build_id,)).fetchall()
        files = {
            r[3]: {
                "portal_last_modified": r[4],
                "downloaded_at": r[5].isoformat() if r[5] else None,
            }
            for r in rows
        }
        return {
            "build": c.build_id,
            "built_at": c.built_at.isoformat() if c.built_at else None,
            "signs_dated": (files.get("sign") or {}).get("portal_last_modified"),
            "files": files,
            "stats": rows[0][2] if rows else {},
            "attribution": ATTRIBUTION,
            "disclaimer": DISCLAIMER,
            "source": "https://github.com/Mathuverse/mtl-parking",
            "realtime_availability": False,
        }

    quality_cache: dict[int, dict[str, Any]] = {}

    @app.get("/api/quality")
    def quality() -> dict[str, Any]:
        """Parse coverage per borough, what the parser could not read, snapping and curb
        coverage, for the data-quality page. Computed once per build."""
        with pool.connection() as conn:
            c = cat(conn)
            if c.build_id not in quality_cache:
                q = {k: conn.execute(v).fetchall() for k, v in QUALITY_SQL.items()}
                poles = q["poles"][0]
                quality_cache.clear()
                quality_cache[c.build_id] = {
                    "by_borough": [
                        {"borough": b, "signs": n, "parsed": p} for b, n, p in q["by_borough"]
                    ],
                    "unparsed": [{"text": t, "reason": r, "signs": n} for t, r, n in q["unparsed"]],
                    "reasons": [{"reason": r, "signs": n} for r, n in q["reasons"]],
                    "poles": {"total": poles[0], "snapped": poles[1], "near_corner": poles[2]},
                    "curb": [
                        {"borough": b, "km_with_signs": float(w or 0), "km": float(k or 0)}
                        for b, w, k in q["curb"]
                    ],
                    "measured": MEASURED,
                }
            return {"build": c.build_id, **quality_cache[c.build_id]}

    paid_cache: dict[int, dict[str, Regulation]] = {}

    @app.get("/api/paid")
    def paid(
        bbox: Annotated[str, Query(max_length=100, description="west,south,east,north")],
        at: At = None,
    ) -> dict[str, Any]:
        """Paid spaces in the box: rate, maximum stay, paid hours, and whether each one is paid or
        banned at ``at`` (GeoJSON). Never whether a space is free: no such data is published."""
        w, s, e, n = parse_bbox(bbox)
        t = parse_at(at, now())
        with pool.connection() as conn:
            c = cat(conn)
            if c.build_id not in paid_cache:
                paid_cache.clear()
                paid_cache[c.build_id] = load_regulations(conn)
            rows = conn.execute(PLACES_SQL, (w, s, e, n, MAX_PAID)).fetchall()
        regs = paid_cache[c.build_id]
        return {
            "type": "FeatureCollection",
            "at": t.isoformat(),
            "truncated": len(rows) >= MAX_PAID,
            "features": [place_feature(r, regs, t) for r in rows],
        }

    @app.get("/api/stretches")
    def stretches(
        bbox: Annotated[str, Query(max_length=100, description="west,south,east,north")],
        at: At = None,
        user: Users = None,
    ) -> Response:
        """Curb stretches in the box, coloured by their status at ``at`` (GeoJSON)."""
        w, s, e, n = parse_bbox(bbox)
        t = parse_at(at, now())
        driver = driver_from(user or [])
        with pool.connection() as conn:
            c = cat(conn)
            rows = conn.execute(BBOX_SQL, (w, s, e, n, MAX_FEATURES)).fetchall()
        memo: dict[Any, tuple[str, int | None]] = {}
        parts: list[str] = []
        for sid, sign_ids, geom in rows:
            st = c.stretch(sid, sign_ids)
            key = rules_key(st)
            if key not in memo:
                v = status_of(st, t, driver)
                memo[key] = (v.status.value, v.max_minutes)
            status, limit = memo[key]
            props = json.dumps({"id": sid, "s": status, "m": limit})
            parts.append(f'{{"type":"Feature","id":{sid},"geometry":{geom},"properties":{props}}}')
        body = (
            f'{{"type":"FeatureCollection","at":"{t.isoformat()}",'
            f'"truncated":{json.dumps(len(rows) >= MAX_FEATURES)},'
            f'"features":[{",".join(parts)}]}}'
        )
        return Response(body, media_type="application/geo+json")

    @app.get("/api/spot")
    def spot(lon: Lon, lat: Lat, at: At = None, user: Users = None) -> dict[str, Any]:
        """Both sides of the street nearest the point (within 40 m), each with its full answer."""
        t = parse_at(at, now())
        driver = driver_from(user or [])
        with pool.connection() as conn:
            c = cat(conn)
            rows = conn.execute(SPOT_SQL, {"lon": lon, "lat": lat, "r": SPOT_RADIUS_M}).fetchall()
        sides = [answer(c, _row(r), t, driver) for r in rows]
        sides.sort(key=lambda a: a["distance_m"] if a["distance_m"] is not None else 1e9)
        return {"at": t.isoformat(), "sides": sides}

    def one(stretch_id: int, conn: psycopg.Connection) -> Row:
        r = conn.execute(ONE_SQL, {"id": stretch_id}).fetchone()
        if r is None:
            raise HTTPException(404, "no such stretch")
        return _row(r)

    @app.get("/api/stretch/{stretch_id}")
    def stretch(stretch_id: int, at: At = None, user: Users = None) -> dict[str, Any]:
        t = parse_at(at, now())
        with pool.connection() as conn:
            c = cat(conn)
            row = one(stretch_id, conn)
        return {"at": t.isoformat(), "stretch": answer(c, row, t, driver_from(user or []))}

    @app.get("/api/nearby")
    def nearby(  # noqa: PLR0913, PLR0917 - query parameters
        lon: Lon,
        lat: Lat,
        at: At = None,
        hours: Annotated[float, Query(ge=0.25, le=72)] = 2,
        radius: Annotated[int, Query(ge=50, le=1000)] = 500,
        user: Users = None,
    ) -> dict[str, Any]:
        """The closest stretches where an ordinary car (or this driver) may stay ``hours``."""
        t = parse_at(at, now())
        driver = driver_from(user or [])
        need = timedelta(hours=hours)
        with pool.connection() as conn:
            c = cat(conn)
            cands = conn.execute(NEARBY_SQL, {"lon": lon, "lat": lat, "r": radius}).fetchall()
            memo: dict[Any, int | None] = {}
            found: list[tuple[int, float, int]] = []
            seen: set[tuple[int, str]] = set()
            for sid, sign_ids, d, segment_id, side in cands:
                st = c.stretch(sid, sign_ids)
                key = rules_key(st)
                if key not in memo:
                    memo[key] = stays_allowed(st, t, driver, need)
                mins = memo[key]
                if mins is None or (segment_id, side) in seen:
                    continue
                seen.add((segment_id, side))  # one answer per side of a block
                found.append((sid, d, mins))
                if len(found) >= NEARBY_LIMIT:
                    break
            rows = [one(sid, conn) for sid, _d, _m in found]
        results: list[dict[str, Any]] = []
        for (_sid, d, _mins), row in zip(found, rows, strict=True):
            a = answer(c, row, t, driver)
            a["distance_m"] = round(d, 1)
            results.append(a)
        return {
            "at": t.isoformat(),
            "hours": hours,
            "radius_m": radius,
            "candidates": len(cands),
            "results": results,
        }

    @app.get("/api/reminder.ics")
    def reminder(
        stretch_id: Annotated[int, Query(alias="stretch")],
        at: At = None,
        lang: Annotated[str, Query(pattern="^(fr|en)$")] = "fr",
        user: Users = None,
    ) -> Response:
        """A calendar event for when the car has to move. Built on the fly, stored nowhere."""
        t = parse_at(at, now())
        driver: Driver = driver_from(user or [])
        with pool.connection() as conn:
            c = cat(conn)
            row = one(stretch_id, conn)
        v = evaluate(c.stretch(row.stretch_id, row.sign_ids), t, driver)
        span = allowed_for(v, t)
        if span is None or v.status not in PARKABLE:  # "no signs found" is not a yes either
            raise HTTPException(409, "parking is not known to be allowed here at that time")
        if span == timedelta.max:
            raise HTTPException(422, "nothing changes here within 14 days")
        move_by = (t + span).astimezone(TZ)
        street = row.street or ("rue inconnue" if lang == "fr" else "unknown street")
        if lang == "fr":
            summary = "Déplacer la voiture"
            desc = (
                f"Stationnée {street} depuis {t:%Y-%m-%d %H:%M}. "
                f"À déplacer avant {move_by:%H:%M}. {DISCLAIMER['fr']}"
            )
        else:
            summary = "Move the car"
            desc = (
                f"Parked on {street} since {t:%Y-%m-%d %H:%M}. "
                f"Move it by {move_by:%H:%M}. {DISCLAIMER['en']}"
            )
        body = move_by_event(move_by, summary, desc, street, now=now())
        return Response(
            body,
            media_type="text/calendar; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="deplacer-voiture.ics"'},
        )

    static = static_dir or Path(os.environ.get("STATIC_DIR", "web/dist"))
    if static.is_dir():
        app.mount("/", StaticFiles(directory=static, html=True), name="static")
    return app


app = create_app()
