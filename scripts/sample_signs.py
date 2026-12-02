"""Draw the stratified sample of live signs that gets hand-labelled.

    uv run python scripts/sample_signs.py [data/raw] > tests/fixtures/labelled/sample.csv
    uv run python scripts/sample_signs.py --seed 18 --scale 0.5 \
        --exclude tests/fixtures/labelled/labels.json > tests/fixtures/labelled/holdout.csv

The second form drew the held-out sample (2026-12-02), after the parser was frozen: half the
quotas, and none of the texts already in the first sample, so the parser has never seen them.

Run once, before the parser existed (2026-12-02), and committed: re-running on a later download
gives a different sample. Strata come from simple patterns on the raw text, not from the parser,
so the sample does not depend on what the parser can read. Inside each stratum the draw goes
round-robin over boroughs, so sparse boroughs are represented, not just Ville-Marie and the
Plateau.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path

import polars as pl

from mtl_parking.loader.sources import SOURCES_BY_KEY
from mtl_parking.loader.validate import validate

SEED = 17
QUOTAS = {
    "no_stopping": 45,  # \A ...
    "street_cleaning": 45,  # \P with a season (1 AVRIL AU 1 DEC and friends)
    "no_parking_always": 45,  # \P with no time at all
    "no_parking_timed": 45,  # \P with hours, no exemption
    "no_parking_except": 45,  # \P with EXCEPTE / RESERVE
    "parking": 45,  # P (allowed, often time-limited)
    "other": 30,  # sub-plates, free text, anything else
}
MONTH = r"(JANV|FEV|MARS|AVR|MAI|JUIN|JUIL|AOU|SEPT|OCT|NOV|DEC|DÉC)"


def stratum(text: str | None) -> str:  # noqa: PLR0911 - one return per stratum
    t = (text or "").strip().upper()
    if re.match(r"^(\\+|/)A|^ARR[EÊ]T", t):
        return "no_stopping"
    if re.match(r"^(\\+|/)P", t):
        if re.search(MONTH, t):
            return "street_cleaning"
        if re.search(r"EXCEPT|R[EÉ]SERV", t):
            return "no_parking_except"
        if re.search(r"\d\s*H", t):
            return "no_parking_timed"
        return "no_parking_always"
    if re.match(r"^P\b|^P\d", t):
        return "parking"
    return "other"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("raw", nargs="?", default="data/raw", type=Path)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--scale", type=float, default=1.0, help="multiply every quota")
    ap.add_argument("--exclude", type=Path, help="labels.json whose texts are left out")
    args = ap.parse_args()
    signs = validate(SOURCES_BY_KEY["sign"], args.raw).frame.filter(
        pl.col("description_rep") == "Réel"
    )
    if args.exclude:
        seen = list(json.loads(args.exclude.read_text("utf-8")))
        signs = signs.filter(~pl.col("description_rpa").fill_null("").is_in(seen))
    signs = signs.with_columns(
        pl.col("description_rpa").map_elements(stratum, return_dtype=pl.String).alias("stratum"),
        pl.col("nom_arrond").fill_null("(none)"),
    ).sort("panneau_id_pan")
    rng = random.Random(args.seed)  # noqa: S311 - sampling, not security
    picked: list[dict[str, object]] = []
    for name, full in QUOTAS.items():
        quota = round(full * args.scale)
        pool = signs.filter(pl.col("stratum") == name)
        by_borough = {
            b: rows.to_dicts() for (b,), rows in pool.group_by("nom_arrond", maintain_order=True)
        }
        boroughs = sorted(by_borough)
        for rows in by_borough.values():
            rng.shuffle(rows)
        rng.shuffle(boroughs)
        taken = 0
        while taken < quota and any(by_borough.values()):
            for b in boroughs:
                if taken == quota:
                    break
                if by_borough[b]:
                    picked.append(by_borough[b].pop())
                    taken += 1
    out = pl.DataFrame(picked).select(
        "panneau_id_pan",
        "poteau_id_pot",
        "position_pop",
        "nom_arrond",
        "stratum",
        "code_rpa",
        "description_rpa",
    )
    sys.stdout.write(out.write_csv())


if __name__ == "__main__":
    main()
