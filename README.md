# Can I Park Here? MTL

Tap a curb in Montréal, pick a time, and get a clear answer for each side of the street, with the
exact signs the answer came from. Built on the City of Montréal's open parking-sign data.

> **Status: Phase 3 of 6.** The loader stages the open datasets into PostGIS, parses 98.5% of
> live signs (no error found on 107 held-out signs, 95% interval 96.5–100%:
> [docs/parser-report.md](docs/parser-report.md)), merges 12,509 sub-plates (11,431 of them from
> the city's road-sign file), and builds curb stretches that the evaluate engine answers for any
> moment. Checked against the paid-parking agency's own per-space records, 58.8% of paid spaces
> get exactly the same schedule of bans over two sample weeks, and 92.4% of space-moments agree ([docs/phase3-report.md](docs/phase3-report.md) says where they differ).
> There is no map or API yet, so there is nothing to try live.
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

## Run locally

Needs Docker and [uv](https://docs.astral.sh/uv/).

```bash
make db      # Postgres 17 + PostGIS on 127.0.0.1:5434
make load    # download (~100 MB), validate, migrate, stage
make check   # ruff, pyright (strict), pytest (integration tests use Testcontainers)
```

## Stack

Python 3.14 (`>=3.13`) with uv · Polars · httpx · psycopg 3 · Lark · PostGIS 3 on Postgres 17 ·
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
