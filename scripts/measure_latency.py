"""How fast a map click is answered: ``/api/spot`` timed against a running server.

    uv run python scripts/measure_latency.py [BASE_URL] [N]

HOST_HEADER=parking.localhost sends that Host header (to go through the homelab's Traefik on
127.0.0.1:8088). PACE=0.6 waits that many seconds between requests, to stay under the server's
rate limit (120 per minute by default). Only 200 responses are timed.

Picks N curb stretches at random (seed 17) from the database in DATABASE_URL, takes the middle of
each, and asks the server for the answer there at the current time, one request at a time after
five warm-up requests. Reports the wall time seen by this client (connection reused, as a
browser would) and the server's own time from its ``Server-Timing`` header, as percentiles.
"""

from __future__ import annotations

import os
import random
import statistics
import sys
import time

import httpx

from mtl_parking.config import connect, load_settings

POINTS_SQL = """
SELECT ST_X(p), ST_Y(p) FROM (
  SELECT ST_LineInterpolatePoint(geom, 0.5) AS p FROM serving.curb_stretch
  WHERE cardinality(sign_ids) > 0 AND geom IS NOT NULL
  ORDER BY stretch_id
) x
"""


def pct(xs: list[float], q: float) -> float:
    return statistics.quantiles(xs, n=100, method="inclusive")[int(q) - 1]


def main() -> None:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 500
    with connect(load_settings()) as conn:
        points = conn.execute(POINTS_SQL).fetchall()
    rng = random.Random(17)  # noqa: S311 - a reproducible sample, not a secret
    sample = rng.sample(points, n + 5)
    wall: list[float] = []
    server: list[float] = []
    statuses: dict[int, int] = {}
    pace = float(os.environ.get("PACE", "0"))
    headers = {"host": os.environ["HOST_HEADER"]} if os.environ.get("HOST_HEADER") else {}
    with httpx.Client(base_url=base, timeout=10, headers=headers) as http:
        for i, (lon, lat) in enumerate(sample):
            t = time.perf_counter()
            r = http.get("/api/spot", params={"lon": f"{lon:.6f}", "lat": f"{lat:.6f}"})
            ms = (time.perf_counter() - t) * 1000
            time.sleep(pace)
            if i < 5:
                continue
            statuses[r.status_code] = statuses.get(r.status_code, 0) + 1
            if r.status_code != 200:
                continue
            wall.append(ms)
            timing = r.headers.get("server-timing", "")
            if "dur=" in timing:
                server.append(float(timing.split("dur=")[1]))
    print(
        f"`/api/spot` against {base}, {n} random curb points, sequential, "
        f"after 5 warm-up calls, {pace}s apart"
    )
    print(f"statuses: {statuses}")
    print("| | p50 | p95 | p99 | max |")
    print("|---|---|---|---|---|")
    for name, xs in (("client wall time (ms)", wall), ("server time (ms)", server)):
        print(
            f"| {name} | {pct(xs, 50):.1f} | {pct(xs, 95):.1f} | {pct(xs, 99):.1f} "
            f"| {max(xs):.1f} |"
        )


if __name__ == "__main__":
    main()
