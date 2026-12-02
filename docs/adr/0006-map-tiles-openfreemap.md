# 6. Base map: OpenFreeMap's positron style

Date: 2026-12-02 · Status: accepted

## Context

The map needs a light, quiet base map so the coloured curbs carry the meaning. A public demo
should not pull tiles from the volunteer-run OpenStreetMap servers. The options were a keyed
free tier (MapTiler, Stadia), a self-hosted PMTiles extract of Montréal, or OpenFreeMap (free,
no key, meant for public use). The sibling project stm-live already uses OpenFreeMap.

## Decision

MapLibre GL with `https://tiles.openfreemap.org/styles/positron`, the same style as stm-live, so
the portfolio looks consistent. The MapLibre worker is copied into `web/public/maplibre/` at
build time and loaded from our own origin (`setWorkerUrl`), so the CSP needs no `blob:` worker.
The map is clamped to Greater Montréal and curbs are drawn from zoom 15 (paid spaces from 16).

## Consequences

- No account, no key, nothing to rotate. Tiles load in the visitor's browser, so the server
  container needs no outbound internet.
- The CSP allows `tiles.openfreemap.org` for styles, tiles, fonts and sprites; nothing else
  external.
- If OpenFreeMap is down the curbs still draw on a blank background, and answers still work.
- A self-hosted PMTiles extract (as stm-live can use) remains a file swap if it is ever needed.
