# Phases 4 and 5 report: API, map, paid layer, data-quality page

Measured on 2026-12-02 on build 8 (`docs/phase3-report.md`), on an Apple M4 laptop with
Postgres + PostGIS in Docker on the same machine. **These are local numbers.** The goal (a map
click answered in under 300 ms) is about the homelab; that measurement is in [phase6-report.md](phase6-report.md).

## What was built

- **API** (`src/mtl_parking/web/app.py`, ADR 7): `/api/stretches` (map layer, GeoJSON),
  `/api/spot` (both sides of the street at a point), `/api/stretch/{id}`, `/api/nearby` ("where
  can I park for at least N hours"), `/api/reminder.ics` (a calendar event 30 minutes before the
  car must move), `/api/paid` (agency paid spaces, `docs/paid-layer.md`), `/api/quality`,
  `/api/meta`, `/health`. Every answer takes a moment (`at`) and the driver's permits (`user`).
- **Map** (`web/`, React + MapLibre, ADR 6): curbs coloured by status at the chosen time, a
  panel per click with the verdict, how long the car may stay, the next change and the exact
  signs (text, parse, code, in force or not); presets now / +1 h / tonight 20 h / tomorrow 8 h
  / any time; resident and disabled permits; "where can I park"; geolocation; paid layer.
- **Data-quality page** (`#/quality`): parse coverage by borough, curb length with signs by
  borough, the sign texts the parser refuses with the reason, pole snapping, the measured parser
  precision and paid-agency agreement, and the date of each dataset.
- **French first, English toggle**, the choice kept in `localStorage`; `?lang=en` works too.
- **PWA**: manifest and icons, a service worker that caches the app shell only. The API is never
  cached: a stale answer about parking is worse than none.
- **Security headers**: CSP (tiles from OpenFreeMap only, `frame-ancestors` self and
  mathuverse.dev for the portfolio embed), `nosniff`, `Referrer-Policy`, a `Permissions-Policy`
  that allows geolocation on our own origin only. The access log has no IP and no query string.

## Latency (local)

`/api/spot`, `scripts/measure_latency.py http://localhost:8000 500`: 500 curb points drawn at
random (seed 17) from the stretches that have signs, one request at a time over a reused
connection after 5 warm-up calls, at the current time.

| | p50 | p95 | p99 | max |
|---|---|---|---|---|
| client wall time (ms) | 3.8 | 4.7 | 5.5 | 10.1 |
| server time, `Server-Timing` (ms) | 3.1 | 3.9 | 4.6 | 9.3 |

Map layer and paid layer, 100 boxes of 0.012° × 0.006° (a laptop screen at zoom 16) at random
around five dense neighbourhoods, gzip on (`scripts/measure_layers.py`):

| | p50 | p95 | max | features (median / max) |
|---|---|---|---|---|
| `/api/stretches` (ms) | 16.9 | 28.3 | 39.1 | 619 / 1,191 |
| `/api/paid` (ms) | 13.0 | 43.7 | 144.1 | 222 / 1,063 |

In the browser, `web/e2e/map.spec.ts` clicks five curbs in headless Chrome and times click →
answer panel visible: 32–45 ms locally (two runs). Most of that is React rendering and the browser, not the
server.

## Ten street corners

`docs/street-corners.md`: ten poles drawn at random in ten boroughs, compared with Google Street
View, then the app's answer at five moments. **9 of 10 corners give the expected answer.** The
miss (corner 2, Anjou, rue Goncourt) is a sign the parser refuses, `STATIONNEMENT RÉSERVÉ
VÉHICULE DE PROMENADE 24H-8H`, so the stretch shows "unknown" from 11:00 when the expected
answer is "allowed". The expected answers were written after seeing the app's output, which the
doc says; Street View confirmed the sign types on 6 poles, some text on 3 and arrows on 1.

`web/e2e/corners.spec.ts` replays the ten corners against a running server with the full data.

## Tests

`make check`: ruff, pyright strict, 400 pytest tests (unit, Hypothesis, and integration on the
fixture data in PostGIS via Testcontainers, including every endpoint). The 13 Playwright tests
need the full city data and a running server, so CI does not run them; CI builds and
type-checks the front end.

## Known gaps

- Signs the parser refuses show "unknown" (1.5% of live signs; the quality page lists them).
- Curbs with no sign in the city inventory show "no signs", never "allowed"; in several
  boroughs the inventory is nearly empty.
- The paid layer evaluates paid hours and bans, not the pilot time limits or daily maximum
  prices (`docs/paid-layer.md`).
- Snow removal (Planif-Neige) is not included: it needs a token that was not requested.
