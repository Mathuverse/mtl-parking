# Can I Park Here? MTL

Tap a curb in Montréal, pick a time, and get a clear answer for each side of the street, with the
exact signs the answer came from. Built on the City of Montréal's open parking-sign data.

![Tapping a curb on rue Berri: "No", no stopping at all times, with the three signs behind the answer; then tomorrow 8 am, the paid-space layer and the English toggle](docs/img/demo.gif)

## Try it live

**[parking.mathuverse.dev](https://parking.mathuverse.dev)**: it sleeps when nobody uses it and
wakes in about 3 seconds.

> **Status: all six phases done.** 98.5% of live signs are parsed (no error found on 107
> held-out signs, 95% interval 96.5–100%: [docs/parser-report.md](docs/parser-report.md)); 9 of
> 10 randomly drawn street corners give the expected answer
> ([docs/street-corners.md](docs/street-corners.md)); on the homelab a click is answered in
> p99 22 ms through its reverse proxy and p99 240 ms over the internet
> ([docs/phase6-report.md](docs/phase6-report.md) says how it was measured).
> See [docs/data-notes.md](docs/data-notes.md) for what the data contains and
> [docs/data-gaps.md](docs/data-gaps.md) for what it is missing.

**Posted signs on the street always take precedence. This is a demo, not legal advice.**

## What works today

- `make load`: one command that downloads every dataset from donnees.montreal.ca, validates
  each file (headers, types, keys, coordinates, minimum row counts), applies the database
  migrations and replaces all staging tables in one transaction. A failed load never replaces a
  good one.
- `make homelab-load`: the same into the homelab's shared Postgres, from a container on its
  internal network.
- [docs/data-notes.md](docs/data-notes.md): row counts, coverage per borough, the most common
  sign codes and texts, field quirks, coordinate systems and the linking plan, all measured with
  [scripts/explore_raw.py](scripts/explore_raw.py) and
  [scripts/measure_staging.sql](scripts/measure_staging.sql).

- `mtl_parking.rules.parse(text)`: a sign's text as a structured rule (action, days and hours,
  season, time limit, exemptions, permit zone), or the reason it was refused. A hand-written
  tokenizer plus a Lark grammar ([ADR 3](docs/adr/0003-sign-parser-tokenizer-plus-lark.md)),
  tested on hand-labelled signs and with Hypothesis properties on the time logic.
  `make measure-parser` regenerates the numbers.
- `mtl-parking-loader build`: snaps each sign pole to its street side, decodes the arrows and
  cuts every curb into stretches with the signs that govern them
  ([ADR 4](docs/adr/0004-from-poles-to-curb-stretches.md)); about 18 s for the whole city.
- `mtl_parking.engine.evaluate(stretch, moment, driver)`: a pure function giving the verdict, how
  long it holds and the next change, tested across DST changes, holidays and seasons
  ([ADR 5](docs/adr/0005-evaluate-semantics.md)).
- `make crosscheck`: compares the curb rules with the paid-parking agency's records
  ([docs/paid-crosscheck.md](docs/paid-crosscheck.md)).

- **The app** (`make web serve`, ADR 6 and 7): a map of Montréal's curbs coloured by what you
  may do there at a chosen time; tap a curb for both sides of the street with the verdict, how
  long you may stay, the next change and the signs it came from; "where can I park for at least
  N hours"; a calendar reminder (`.ics`) before you must move; resident and disabled permits;
  the paid-parking agency's spaces with rate, paid hours and bans
  ([docs/paid-layer.md](docs/paid-layer.md)); a data-quality page; French with an English
  toggle; installable (PWA, shell only: answers are always live).

## Known limitations

- **Unknown signs.** 1.5% of live signs are not parsed; a stretch they cover shows "unknown"
  rather than a guess. One of the ten street corners is a miss for this reason.
- **No signs ≠ allowed.** Several boroughs have few or no signs in the city's inventory; those
  curbs show "no signs on record".
- **Resident permit sectors.** Most signs do not record the permit sector number; a resident
  permit is treated as valid and the answer says to check the plate.
- **No snow removal** (Planif-Neige needs a token, not requested) and **no real-time
  availability** (none is published).
- School days are approximated; the paid layer evaluates paid hours and bans only.

## How it works

```mermaid
flowchart LR
  subgraph sources[donnees.montreal.ca, CC BY 4.0]
    signs[Parking signs<br/>+ road signs]
    poles[Sign poles]
    geo[Géobase<br/>street centre lines]
    amd[Paid spaces<br/>Agence de mobilité durable]
  end
  subgraph loader[Loader, weekly]
    v[download + validate] --> st[stage<br/>one transaction] --> p[parse signs<br/>tokenizer + Lark] --> b[snap poles to curbs<br/>cut stretches]
  end
  sources --> v
  b --> db[(PostGIS<br/>staging + serving)]
  subgraph web[Web container, asleep until visited]
    api[FastAPI<br/>rules in memory] --> eng[evaluate<br/>pure engine]
    ui[React + MapLibre]
  end
  db --> api
  ui -- "click: /api/spot" --> api
  tiles[OpenFreeMap tiles] --> ui
```

Signs are parsed once per load; answers are computed per request for the moment and permits
asked, by a pure engine that the tests check against the API's answers.

## Decisions

| ADR | Decision |
|---|---|
| [1](docs/adr/0001-psycopg-and-plain-sql-migrations.md) | psycopg 3 and plain SQL migrations, no ORM |
| [2](docs/adr/0002-stage-as-published-in-one-transaction.md) | Stage the files as published, all in one transaction |
| [3](docs/adr/0003-sign-parser-tokenizer-plus-lark.md) | Sign parser: hand-written tokenizer + Lark grammar |
| [4](docs/adr/0004-from-poles-to-curb-stretches.md) | From poles to curb stretches: snapping, arrows, extents |
| [5](docs/adr/0005-evaluate-semantics.md) | What "can I park here?" means: statuses, exemptions, time |
| [6](docs/adr/0006-map-tiles-openfreemap.md) | Base map: OpenFreeMap's positron style |
| [7](docs/adr/0007-api-in-memory-catalog.md) | API: rules in memory, geometry in PostGIS, evaluate per request |

## Tests

- `make check`: ruff, pyright strict, 400 pytest tests: hand-labelled sign fixtures, Hypothesis
  properties on the time logic and `.ics` output, the engine across DST, holidays and seasons,
  and every API endpoint on fixture data in a real PostGIS (Testcontainers). Run in CI.
- `make e2e`: 13 Playwright tests in Chrome against the full city (map click, the ten street
  corners, French/English). Local only: they need the whole dataset loaded.
- Measured, not asserted: parser precision ([docs/parser-report.md](docs/parser-report.md)),
  agreement with the paid-parking agency ([docs/paid-crosscheck.md](docs/paid-crosscheck.md)),
  ten street corners ([docs/street-corners.md](docs/street-corners.md)), latency
  ([docs/phase4-report.md](docs/phase4-report.md)).

## Deploy (homelab)

- Images: `ghcr.io/mathuverse/mtl-parking-web` and `-loader`, linux/amd64 + arm64, built by CI
  from `main`. Both run as a non-root user on a read-only root filesystem.
- The web container sleeps behind Sablier and wakes on the first visit
  ([deploy/homelab](deploy/homelab)); `/health` is 200 only once the rules are loaded and the
  database answers.
- The loader is a weekly launchd job on the host (`scripts/homelab-load.sh`,
  [deploy/launchd](deploy/launchd)), not a container schedule: the download needs the internet
  and the homelab's demo network has none, so the host downloads and a container on that
  network validates, stages and rebuilds. The running web app picks up the new build within
  a minute, without a restart.

## Next

- Read the sign texts the parser still refuses (the data-quality page lists them by count).
- SRRR permit zone outlines, to name the sector on each stretch.
- Snow removal from Planif-Neige (needs an API token).
- A fresh blind sample to re-measure parser precision after the Phase 3 changes.

## Run locally

Needs Docker and [uv](https://docs.astral.sh/uv/).

```bash
make db      # Postgres 17 + PostGIS on 127.0.0.1:5434
make load    # download (~100 MB), validate, migrate, stage
make check   # ruff, pyright (strict), pytest (integration tests use Testcontainers)
make web     # front end (Node 22+) into web/dist
make serve   # http://localhost:8000
make e2e     # Playwright, against the running server and the full data
```

## Stack

Python 3.14 (`>=3.13`) with uv · Polars · httpx · psycopg 3 · Lark · PostGIS 3 on Postgres 17 ·
FastAPI · React 19 + MapLibre GL + Vite · Playwright ·
ruff · pyright strict · pytest + Hypothesis + Testcontainers. Python on purpose: the rest of the portfolio is
.NET. Decisions so far: [docs/adr](docs/adr).

## Data and licence

Contains data from the **Ville de Montréal** (Signalisation (stationnement sur rue), Poteaux de
signalisation, Géobase) and the **Agence de mobilité durable** (Stationnements municipaux tarifés),
licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), via
[donnees.montreal.ca](https://donnees.montreal.ca). Some boroughs have little or no sign data;
the data notes measure how much. There is no public real-time availability feed: this project
never claims a space is free.

Code: [MIT](LICENSE).
