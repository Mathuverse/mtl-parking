# 7. API: rules in memory, geometry in PostGIS, evaluation per request

Date: 2026-12-02 · Status: accepted

## Context

A map click must be answered in under 300 ms on the homelab (a Mac mini shared with other
projects). A click needs the curb stretches near a point, their signs' parsed rules, and the
engine's verdict at a chosen moment for a chosen driver. The verdict depends on the moment and
the driver, so it cannot be precomputed for every combination.

## Decision

- **Catalog in memory.** At start-up the server reads `serving.sign` (130,377 signs, 1,846
  distinct parsed rules on build 8) into a `Catalog` keyed by sign id, with each distinct rule
  stored once. It checks `meta.build_run` at most every 60 s and reloads after a new build, so
  a weekly reload needs no restart.
- **Geometry in PostGIS.** Nearest stretches (`/api/spot`, 40 m) and the map layer
  (`/api/stretches`, a bounding box) are one indexed query each, distances in MTM zone 8 metres
  (EPSG:32188) with a GiST prefilter on the WGS84 envelope.
- **Evaluate per request.** The pure engine (ADR 5) runs on the stretches returned. The map
  layer memoises the verdict per distinct rule set within a request: thousands of stretches
  share a few hundred rule sets.
- FastAPI, synchronous handlers on a psycopg connection pool; GeoJSON for the layer is built as
  a string to skip a parse-and-serialise round trip.
- Guard rails: the box is capped at about 2.3 × 2.2 km and 8,000 features, requests outside
  Greater Montréal are refused, a per-IP rate limit (slowapi), and an access log with no IP
  address and no query string (a query carries the visitor's position).

## Consequences

- Locally (Apple M4, Postgres in Docker on the same machine), `/api/spot` takes p50 3.8 ms,
  p99 5.5 ms over 500 random curb points (docs/phase4-report.md says how it was measured).
- Memory: one copy of the catalog per worker process, so the container runs one worker
  (188 MiB right after start). On the homelab, `/api/spot` is p99 22 ms through Traefik
  (docs/phase6-report.md).
- The server holds no per-user state, so it can scale to zero behind Sablier.
- Re-evaluating on every request keeps the answers exactly the engine's, which the tests check
  (`/api/reminder.ics` against `allowed_for`, `/api/spot` against `evaluate`).
