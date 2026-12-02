"""Measure the sign parser: coverage on every live sign, precision on the labelled sample.

    uv run python scripts/measure_parser.py [data/raw] [--mismatches]

Coverage: share of live signs (``description_rep = 'Réel'``) whose text parses to a rule.
Precision: share of the parsed sample signs whose rule equals the hand-written label, compared with
``model.canonical`` (schedules as sets of (day, start, end)). A sign labelled ``null`` (not
expressible) that parses anyway counts as a wrong parse. Prints Markdown.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import polars as pl

from mtl_parking.loader.sources import SOURCES_BY_KEY
from mtl_parking.loader.validate import validate
from mtl_parking.rules.model import Rule, canonical
from mtl_parking.rules.parser import Unparsed, parse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sample_signs import stratum

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "labelled"


def pct(num: int, den: int) -> str:
    return f"{100 * num / den:.1f}%" if den else "n/a"


def table(header: list[str], rows: list[list[Any]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def label_of(text: str) -> tuple[bool, dict[str, Any] | None]:
    r = parse(text)
    return (True, r.to_label()) if isinstance(r, Rule) else (False, None)


def coverage(signs: pl.DataFrame) -> str:
    texts = signs["description_rpa"].fill_null("").unique().to_list()
    result = {t: parse(t) for t in texts}
    ok = {t: isinstance(r, Rule) for t, r in result.items()}
    signs = signs.with_columns(
        pl.col("description_rpa")
        .fill_null("")
        .replace_strict(ok, return_dtype=pl.Boolean)
        .alias("parsed"),
    )
    out = ["## Coverage (all live signs)", ""]
    n, parsed = signs.height, int(signs["parsed"].sum())
    n_texts, ok_texts = len(texts), sum(ok.values())
    out.append(f"- Live signs: {n:,}; parsed: {parsed:,} = **{pct(parsed, n)}**")
    out.append(f"- Distinct texts: {n_texts:,}; parsed: {ok_texts:,} = {pct(ok_texts, n_texts)}")
    out.append("")
    for col, title in (("nom_arrond", "Borough"), ("stratum", "Stratum")):
        g = (
            signs.group_by(col)
            .agg(pl.len().alias("n"), pl.col("parsed").sum().alias("ok"))
            .sort("n", descending=True)
        )
        rows = [[r[col], f"{r['n']:,}", f"{r['ok']:,}", pct(r["ok"], r["n"])] for r in g.to_dicts()]
        out += [table([title, "Signs", "Parsed", "Coverage"], rows), ""]
    reasons: Counter[str] = Counter()
    by_text: Counter[str] = Counter()
    counts = dict(signs.group_by("description_rpa").len().iter_rows())
    for t, r in result.items():
        if isinstance(r, Unparsed):
            c = counts.get(t, 0) or counts.get(None, 0)
            reasons[r.reason] += c
            by_text[t] += c
    out += ["### Why signs do not parse", ""]
    out += [table(["Reason", "Signs"], [[k, f"{v:,}"] for k, v in reasons.most_common()]), ""]
    out += ["### Most common unparsed texts", ""]
    rows = [[f"`{t}`", f"{c:,}", _reason(result[t])] for t, c in by_text.most_common(25)]
    out += [table(["Text", "Signs", "Reason"], rows), ""]
    return "\n".join(out)


def _reason(r: Rule | Unparsed) -> str:
    return (
        f"{r.reason}: {r.detail}"
        if isinstance(r, Unparsed) and r.detail
        else str(getattr(r, "reason", ""))
    )


def precision(
    sample: pl.DataFrame, labels: dict[str, Any], strata_share: dict[str, float]
) -> tuple[str, list[str]]:
    rows: list[dict[str, Any]] = []
    for s in sample.to_dicts():
        text = s["description_rpa"] or ""
        parsed, got = label_of(text)
        want = labels[text]
        rows.append(
            {
                "nom_arrond": s["nom_arrond"],
                "stratum": s["stratum"],
                "text": text,
                "parsed": parsed,
                "correct": parsed and canonical(got) == canonical(want),
                "null_label": want is None,
                "got": got,
                "want": want,
            }
        )
    df = pl.DataFrame(rows, infer_schema_length=None).drop("got", "want")
    n = df.height
    p = int(df["parsed"].sum())
    c = int(df["correct"].sum())
    refused = df.filter(pl.col("null_label") & ~pl.col("parsed")).height
    nulls = int(df["null_label"].sum())
    missed = df.filter(~pl.col("null_label") & ~pl.col("parsed")).height
    out = ["## Precision (labelled sample)", ""]
    out.append(f"- Sample signs: {n}; parsed: {p} ({pct(p, n)} sample coverage)")
    out.append(f"- Parsed and equal to the label: {c} of {p} = **{pct(c, p)}**")
    out.append(f"- Labelled not expressible: {nulls}; correctly left unparsed: {refused}")
    out.append(f"- Expressible but left unparsed: {missed}")
    weighted = 0.0
    g = (
        df.group_by("stratum")
        .agg(
            pl.len().alias("n"),
            pl.col("parsed").sum().alias("p"),
            pl.col("correct").sum().alias("c"),
        )
        .sort("stratum")
    )
    for r in g.to_dicts():
        if r["p"]:
            weighted += strata_share.get(r["stratum"], 0.0) * r["c"] / r["p"]
    out.append(
        f"- Weighted by each stratum's share of live signs: **{100 * weighted:.1f}%**"
        " (the sample over-represents rare kinds of sign)"
    )
    out.append("")
    for col, title in (("stratum", "Stratum"), ("nom_arrond", "Borough")):
        g = (
            df.group_by(col)
            .agg(
                pl.len().alias("n"),
                pl.col("parsed").sum().alias("p"),
                pl.col("correct").sum().alias("c"),
            )
            .sort(col)
        )
        trows = [[r[col], r["n"], r["p"], r["c"], pct(r["c"], r["p"])] for r in g.to_dicts()]
        out += [table([title, "Sample", "Parsed", "Correct", "Precision"], trows), ""]
    wrong = [
        f"- `{r['text']}`\n  - got:  {json.dumps(r['got'], ensure_ascii=False)}\n"
        f"  - want: {json.dumps(r['want'], ensure_ascii=False)}"
        for r in {r["text"]: r for r in rows if r["parsed"] and not r["correct"]}.values()
    ]
    return "\n".join(out), wrong


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    raw = Path(args[0] if args else "data/raw")
    signs = validate(SOURCES_BY_KEY["sign"], raw).frame.filter(pl.col("description_rep") == "Réel")
    signs = signs.with_columns(
        pl.col("description_rpa").map_elements(stratum, return_dtype=pl.String).alias("stratum"),
        pl.col("nom_arrond").fill_null("(none)"),
    )
    share = {k: v / signs.height for k, v in signs.group_by("stratum").len().iter_rows()}
    sample = pl.read_csv(FIXTURES / "sample.csv", infer_schema=False)
    labels: dict[str, Any] = json.loads((FIXTURES / "labels.json").read_text("utf-8"))
    print(coverage(signs))
    text, wrong = precision(sample, labels, share)
    print(text)
    if "--mismatches" in sys.argv:
        print(f"## Parsed but wrong ({len(wrong)} distinct texts)\n")
        print("\n".join(wrong))


if __name__ == "__main__":
    main()
