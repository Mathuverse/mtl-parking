# Phase 6 report: container, homelab, latency on the homelab

Measured on 2026-12-02. The homelab is a MacBook Pro (14", M4, 16 GB) running OrbStack (VM
capped at 6 GB / 4 CPUs), Traefik + Sablier, the shared Postgres 17 + PostGIS, and a Cloudflare
tunnel (`~/homelab`, private repo). The parking data was reloaded there the same day with
`make homelab-load` (build run 1, same counts as the local build 8).

## The "done when" list

| Goal | Result |
|---|---|
| Loader rebuilds the city in one command | `make homelab-load` (or `scripts/homelab-load.sh`): download, validate, stage and rebuild in 36.6 s after the download; weekly via launchd |
| Parser coverage and precision published | 98.5% of live signs; 107/107 on a held-out sample, 95% interval 96.5–100% (`docs/parser-report.md`), also on the data-quality page |
| 10 corners give expected answers or the misses are documented | 9 of 10; the miss is documented (`docs/street-corners.md`) |
| A map click answered in under 300 ms on the homelab, measured | yes: p99 22 ms through Traefik on the host, p99 240 ms over the internet; 90–210 ms click to answer in a browser (below) |

## Latency on the homelab

`scripts/measure_latency.py`, 300 curb points drawn at random (seed 17) from the stretches with
signs, `/api/spot` at the current time, one request at a time 0.6 s apart (to stay under the
120-per-minute rate limit), over a reused connection, after 5 warm-up calls, with the container
already awake. Every response was 200.

**Through Traefik on the homelab host** (`PACE=0.6 HOST_HEADER=parking.localhost …
http://127.0.0.1:8088 300`): Traefik, Sablier middleware, the container, Postgres.

| | p50 | p95 | p99 | max |
|---|---|---|---|---|
| client wall time (ms) | 14.6 | 18.7 | 22.2 | 26.1 |
| server time, `Server-Timing` (ms) | 7.5 | 10.0 | 10.7 | 12.4 |

**Over the internet** (`PACE=0.6 … https://parking.mathuverse.dev 300`), from the same Mac on a
home connection in Montréal: out to Cloudflare, back through the tunnel, then as above. TLS and
the connection are reused, as in a browser that has already loaded the page.

| | p50 | p95 | p99 | max |
|---|---|---|---|---|
| client wall time (ms) | 91.6 | 116.3 | 239.6 | 950.9 |
| server time, `Server-Timing` (ms) | 6.3 | 8.9 | 10.8 | 13.4 |

The server's share stays under 14 ms; the rest is the network path. The slowest request
(951 ms) had a normal server time, so it was the network.

**In a browser**: `BASE_URL=https://parking.mathuverse.dev npx playwright test e2e/map.spec.ts`
clicks five curbs in headless Chrome on the same Mac and times click → answer panel visible:
210, 195, 90, 191, 193 ms.

## Cold start

The web container sleeps behind Sablier. From stopped to `/health` 200 through Traefik:
**3.25 s** (`time curl … -H 'Host: parking.localhost' http://127.0.0.1:8088/health`), one
measurement. `/health` only answers 200 once the sign rules are in memory and the database
answers, so the first click after the wake-up does not pay for loading them.

## Container

- `docker/web.Dockerfile`: the front end is built once (on the build machine's architecture),
  then the API and the static files run as uid 10001 on a read-only root filesystem, no
  capabilities, `no-new-privileges`, 384 MB / 1 CPU limit. Memory right after start: 188 MiB
  (local test of the same image); image size 524 MB.
- CI builds both images for linux/amd64 and linux/arm64 and pushes them to GHCR from `main`.
- Rate limit: 120 requests per minute per visitor, keyed on Cloudflare's `CF-Connecting-IP`
  behind the tunnel; Traefik adds its own per-visitor limit in front.

## Weekly reload

A launchd agent on the host (`deploy/launchd/`) runs `scripts/homelab-load.sh` on Sundays at
04:30, logging to `~/homelab/logs/mtl-parking-load.log`. Not a container schedule: the demos
network has no internet, so the host downloads and a container on that network stages. A
failed run leaves the previous data in place (ADR 2); the web app picks up a new build within
60 s without a restart.

## Not done here

- An Uptime Kuma monitor for `https://parking.mathuverse.dev/health` (added in its web UI).
- Cloudflare's Web Analytics beacon is injected into the page and blocked by our CSP; it is
  harmless and nothing is collected.
