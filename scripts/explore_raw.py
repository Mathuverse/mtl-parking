"""Profile the raw downloads: the numbers behind docs/data-notes.md.

    uv run python scripts/explore_raw.py [data/raw]

Reads the files through the loader's own validation step, so the numbers describe exactly what
gets staged. Prints Markdown-friendly tables.
"""

from __future__ import annotations

import sys
from pathlib import Path

import polars as pl

from mtl_parking.loader.sources import SOURCES_BY_KEY
from mtl_parking.loader.validate import validate

LIVE = "Réel"


def frame(key: str, raw: Path) -> pl.DataFrame:
    v = validate(SOURCES_BY_KEY[key], raw, check_min_rows=False)
    if not v.report.ok:
        raise SystemExit(f"{key}: {v.report.issues}")
    return v.frame


def table(df: pl.DataFrame) -> None:
    cols = df.columns
    print("| " + " | ".join(cols) + " |")
    print("|" + "---|" * len(cols))
    for row in df.iter_rows():
        print("| " + " | ".join("" if x is None else str(x) for x in row) + " |")
    print()


def share(df: pl.DataFrame, total: int) -> pl.DataFrame:
    return df.with_columns((pl.col("count") / total * 100).round(1).alias("pct"))


def main() -> None:
    raw = Path(sys.argv[1] if len(sys.argv) > 1 else "data/raw")
    live = profile_signs(raw)
    profile_codes(live, raw)
    profile_others(raw)


def profile_signs(raw: Path) -> pl.DataFrame:
    sign = frame("sign", raw)
    live = sign.filter(pl.col("description_rep") == LIVE)
    n_live = live.height

    print(f"## Signs: {sign.height} rows, {n_live} live ({LIVE})\n")
    table(share(sign["description_rep"].value_counts(sort=True), sign.height))
    print(
        f"distinct panneau_id_pan: all {sign['panneau_id_pan'].n_unique()}, "
        f"live {live['panneau_id_pan'].n_unique()}; live rows sharing a panel id: "
        f"{live.filter(pl.col('panneau_id_pan').is_duplicated()).height}\n"
    )
    print(f"live distinct poles: {live['poteau_id_pot'].n_unique()}\n")
    print("### Live signs by category\n")
    table(share(live["description_cat"].value_counts(sort=True), n_live))
    print("### Live signs by last action\n")
    table(share(live["description_rac"].value_counts(sort=True), n_live))
    print("### Dates (live)\n")
    table(
        live.select(
            pl.col("date_conception_pot").min().alias("pole_designed_min"),
            pl.col("date_conception_pot").max().alias("pole_designed_max"),
            pl.col("date_execution_act").min().alias("action_min"),
            pl.col("date_execution_act").max().alias("action_max"),
        )
    )
    print(f"pas_sur_rue set on {live['pas_sur_rue'].sum()} live signs\n")
    print(f"toponyme_pan set on {live['toponyme_pan'].is_not_null().sum()} live signs\n")

    return live


def profile_codes(live: pl.DataFrame, raw: Path) -> None:
    n_live = live.height
    print("## Sign codes and texts (live)\n")
    codes = live["code_rpa"].value_counts(sort=True)
    texts = live["description_rpa"].value_counts(sort=True)
    print(f"distinct CODE_RPA: {codes.height}, distinct DESCRIPTION_RPA: {texts.height}\n")
    cum = codes.with_columns((pl.col("count").cum_sum() / n_live).alias("cum"))
    for target in (0.5, 0.8, 0.9, 0.95, 0.99):
        k = cum.filter(pl.col("cum") < target).height + 1
        print(f"- {k} codes cover {int(target * 100)}% of live signs")
    print()
    top = (
        live.group_by("code_rpa", "description_rpa")
        .len("count")
        .sort("count", descending=True)
        .head(30)
    )
    table(share(top, n_live))
    print("### First token of the text\n")
    first = live["description_rpa"].str.extract(r"^(\S+)", 1).value_counts(sort=True).head(15)
    table(share(first, n_live))
    print("### Code prefix (before the first '-')\n")
    prefix = live["code_rpa"].str.extract(r"^([A-Z]+)", 1).value_counts(sort=True).head(20)
    table(share(prefix, n_live))
    feats = {
        "seasonal '1 AVRIL AU 1 DEC' (any spacing)": r"1\s*AVRIL\s*AU\s*1\s*DEC",
        "other month names": r"(?i)\b(JANV|FEV|MARS|MAI|JUIN|JUIL|AOUT|SEPT|OCT|NOV)",
        "S3R (resident permit)": r"S3R",
        "'EXCEPTE' / 'EXCEPTÉ'": r"(?i)EXCEPT",
        "max duration ('P 2h', 'P 60 min')": r"^P\s+\d+\s*(h|min)",
        "handicapped": r"(?i)HANDICAP",
        "time range like 9h-17h": r"\d{1,2}h\d{0,2}\s*-\s*\d{1,2}h",
        "'EN TOUT TEMPS'": r"EN TOUT TEMPS",
        "lowercase or doubled backslash prefix": r"^(\\\\|\\p)",
        "PANONCEAU (sub-plate)": r"PANONCEAU",
    }
    print("### Text features (live signs matching)\n")
    rows = [
        (name, int(live["description_rpa"].str.contains(pattern).sum()))
        for name, pattern in feats.items()
    ]
    table(share(pl.DataFrame(rows, schema=["feature", "count"], orient="row"), n_live))

    rpa = frame("rpa_code", raw)
    j = live.join(rpa, on="panneau_id_rpa", how="left", suffix="_table")
    missing = j.filter(pl.col("code_rpa_table").is_null())
    both = j.filter(pl.col("code_rpa_table").is_not_null())
    reworded = both.filter(pl.col("description_rpa") != pl.col("description_rpa_table"))
    print("## RPA code table\n")
    print(
        f"{rpa.height} rows. Live signs whose PANNEAU_ID_RPA is not in it: {missing.height} "
        f"({missing['panneau_id_rpa'].n_unique()} ids). Live signs whose text differs from the "
        f"table: {reworded.height} ({reworded['panneau_id_rpa'].n_unique()} ids); code differs: "
        f"{both.filter(pl.col('code_rpa') != pl.col('code_rpa_table')).height}\n"
    )


def profile_others(raw: Path) -> None:
    pole = frame("pole", raw)
    print(f"## Poles: {pole.height} rows, pas_sur_rue set on {pole['pas_sur_rue'].sum()}\n")
    table(
        pole.select(
            pl.col("date_conception_pot").min().alias("designed_min"),
            pl.col("date_conception_pot").max().alias("designed_max"),
        )
    )

    seg = frame("street_segment", raw)
    print(f"## Géobase: {seg.height} segments\n")
    table(share(seg["classe"].value_counts(sort=True), seg.height))
    table(share(seg["sens_cir"].value_counts(sort=True), seg.height))
    table(share(seg["position"].value_counts(sort=True), seg.height))

    print("## Paid parking (Agence de mobilité durable)\n")
    place = frame("paid_place", raw)
    print(
        f"places {place.height}, export date {frame('paid_export_date', raw)['export_date'][0]}\n"
    )
    for col in ("genre", "type", "type_exploitation", "localisation"):
        table(share(place[col].value_counts(sort=True), place.height))
    table(share(place["tarif_horaire_cents"].value_counts(sort=True).head(8), place.height))
    reg = frame("paid_regulation", raw)
    link = frame("paid_place_regulation", raw)
    print(
        f"regulations {reg.height}; place-regulation links {link.height}; links to a place not in "
        f"Places: {link.join(place, on='no_place', how='anti').height}\n"
    )
    table(share(reg["type"].value_counts(sort=True), reg.height))
    table(
        reg.group_by("date_debut_ddmm", "date_fin_ddmm")
        .len("count")
        .sort("count", descending=True)
        .head(6)
    )


if __name__ == "__main__":
    main()
