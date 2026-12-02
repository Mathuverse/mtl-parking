# 2. Stage files as published, replace them in one transaction

Date: 2026-12-02 · Status: accepted

## Context

The city republishes the sign and pole files daily and the street network weekly. The files
mix current and removed signs, carry undocumented codes and test entries, and use two text
encodings. A bad download (truncated, renamed column) must never replace a good dataset that the
demo is serving.

## Decision

- Each file is **validated before anything touches the database**: exact headers, typed columns
  with failure counts, required values, unique keys, a Montréal bounding box, and a minimum row
  count per file. Errors stop the load; quirks that are part of the published data (0,0 test
  meters) are recorded as warnings.
- Staging tables hold the rows **as published** (typed, plus derived geometry), including removed
  and planned signs. Filtering (live signs only), parsing and snapping are separate, later steps
  that read staging, so they can be re-run without downloading again.
- All staging tables are **truncated and reloaded in a single transaction**. The run and each
  file's URL, portal timestamp, SHA-256, encoding, row count and warnings are recorded in
  `meta.load_run` / `meta.load_file`; a failed run is recorded too, outside the transaction.

## Consequences

- Reloading takes an exclusive lock on the staging tables for the few seconds of the load
  (about 8 s measured); readers of the future serving tables are not affected.
- Raw files are kept on disk (`data/raw/`, git-ignored, ~100 MB), not in the database, so
  re-staging needs no network.
- The homelab Postgres has no internet route, so there the download runs on the host and only
  validation and staging run in the container (`make homelab-load`). Phase 6 decides how the
  weekly scheduled run gets its files.
