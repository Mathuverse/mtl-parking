"""How fast the map layers load: ``/api/stretches`` and ``/api/paid`` timed against a server.

    uv run python scripts/measure_layers.py [BASE_URL] [N]

N boxes of 0.012 x 0.006 degrees (a laptop screen at zoom 16), placed at random (seed 17) around
five dense neighbourhoods, one request at a time with gzip, after five warm-up boxes.
"""

from __future__ import annotations

import random
import statistics
import sys
import time

import httpx

CENTRES = [(-73.58, 45.52), (-73.57, 45.50), (-73.60, 45.535), (-73.62, 45.47), (-73.56, 45.55)]
WARM_UP = 5


def main() -> None:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 100
    rng = random.Random(17)  # noqa: S311 - a reproducible sample, not a secret
    wall: dict[str, list[float]] = {"stretches": [], "paid": []}
    size: dict[str, list[int]] = {"stretches": [], "paid": []}
    with httpx.Client(base_url=base, timeout=10, headers={"accept-encoding": "gzip"}) as http:
        for i in range(n + WARM_UP):
            cx, cy = rng.choice(CENTRES)
            x, y = cx + rng.uniform(-0.01, 0.01), cy + rng.uniform(-0.006, 0.006)
            bbox = f"{x - 0.006:.5f},{y - 0.003:.5f},{x + 0.006:.5f},{y + 0.003:.5f}"
            for ep, times in wall.items():
                t = time.perf_counter()
                r = http.get(f"/api/{ep}", params={"bbox": bbox})
                ms = (time.perf_counter() - t) * 1000
                r.raise_for_status()
                if i >= WARM_UP:
                    times.append(ms)
                    size[ep].append(len(r.json()["features"]))
    print(f"{n} boxes against {base}, sequential, gzip, after {WARM_UP} warm-up boxes")
    print("| | p50 | p95 | max | features (median / max) |")
    print("|---|---|---|---|---|")
    for ep, xs in wall.items():
        q = statistics.quantiles(xs, n=100, method="inclusive")
        print(
            f"| `/api/{ep}` (ms) | {q[49]:.1f} | {q[94]:.1f} | {max(xs):.1f} "
            f"| {statistics.median(size[ep]):.0f} / {max(size[ep])} |"
        )


if __name__ == "__main__":
    main()
