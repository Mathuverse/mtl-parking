# Can I Park Here? MTL

Tap a curb in Montréal, pick a time, and get a clear answer for each side of the street, with the
exact signs the answer came from. Built on the City of Montréal's open parking-sign data.

> **Status: Phase 5 of 6.** A map and API answer for any curb, any moment and your permits,
> with the exact signs behind each answer. 98.5% of live signs are parsed (no error found on 107
> held-out signs, 95% interval 96.5–100%: [docs/parser-report.md](docs/parser-report.md)); 9 of
> 10 randomly drawn street corners give the expected answer
> ([docs/street-corners.md](docs/street-corners.md)); a click is answered by the API in 3.8 ms
> (p50) / 5.5 ms (p99) on a laptop ([docs/phase4-report.md](docs/phase4-report.md)). Not
> deployed yet, so there is nothing to try live.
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
