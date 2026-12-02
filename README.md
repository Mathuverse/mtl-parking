# Can I Park Here? MTL

Tap a curb in Montréal, pick a time, and get a clear answer for each side of the street, with the
exact signs the answer came from. Built on the City of Montréal's open parking-sign data.

> **Status: Phase 1 of 6.** The loader downloads, validates and stages the open datasets into
> PostGIS. There is no parser, map or API yet, so there is nothing to try live.
> See [docs/data-notes.md](docs/data-notes.md) for what the data contains.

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

## Run locally

Needs Docker and [uv](https://docs.astral.sh/uv/).

```bash
make db      # Postgres 17 + PostGIS on 127.0.0.1:5434
make load    # download (~100 MB), validate, migrate, stage
make check   # ruff, pyright (strict), pytest (integration tests use Testcontainers)
```

## Stack

Python 3.14 (`>=3.13`) with uv · Polars · httpx · psycopg 3 · PostGIS 3 on Postgres 17 ·
ruff · pyright strict · pytest + Testcontainers. Python on purpose: the rest of the portfolio is
.NET. Decisions so far: [docs/adr](docs/adr).

## Data and licence

Contains data from the **Ville de Montréal** (Signalisation (stationnement sur rue), Poteaux de
signalisation, Géobase) and the **Agence de mobilité durable** (Stationnements municipaux tarifés),
licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), via
[donnees.montreal.ca](https://donnees.montreal.ca). Some boroughs have little or no sign data;
the data notes measure how much. There is no public real-time availability feed: this project
never claims a space is free.

Code: [MIT](LICENSE).
