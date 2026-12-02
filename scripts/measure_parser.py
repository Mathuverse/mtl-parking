"""Measure the sign parser: coverage on every live sign, precision on the labelled sample.

    uv run python scripts/measure_parser.py [data/raw] [--mismatches]

Coverage: share of live signs (``description_rep = 'Réel'``) whose text parses to a rule.
Precision: share of the parsed sample signs whose rule equals the hand-written label, compared with
``model.canonical`` (schedules as sets of (day, start, end)). A sign labelled ``null`` (not
expressible) that parses anyway counts as a wrong parse. Prints Markdown.
"""

from __future__ import annotations

import json
import math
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
            .sort(["n", col], descending=[True, False])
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
    rows = [
        [f"`{t}`", f"{c:,}", _reason(result[t])]
        for t, c in sorted(by_text.items(), key=lambda kv: (-kv[1], kv[0]))[:25]
    ]
    out += [table(["Text", "Signs", "Reason"], rows), ""]
    return "\n".join(out)


def _reason(r: Rule | Unparsed) -> str:
    return (
        f"{r.reason}: {r.detail}"
        if isinstance(r, Unparsed) and r.detail
        else str(getattr(r, "reason", ""))
    )


def wilson_low(c: int, n: int, z: float = 1.96) -> float:
    phat = c / n
    den = 1 + z * z / n
    return (
        phat + z * z / (2 * n) - z * math.sqrt(phat * (1 - phat) / n + z * z / (4 * n * n))
    ) / den


def wilson(c: int, n: int, z: float = 1.96) -> str:
    """95% Wilson interval of a proportion, in percent."""
    if not n:
        return "n/a"
    phat = c / n
    den = 1 + z * z / n
    mid = (phat + z * z / (2 * n)) / den
    half = z * math.sqrt(phat * (1 - phat) / n + z * z / (4 * n * n)) / den
    return f"{100 * (mid - half):.1f}-{100 * (mid + half):.1f}%"


def judge(sample: pl.DataFrame, labels: dict[str, Any]) -> list[dict[str, Any]]:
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
    return rows


def by(df: pl.DataFrame, col: str) -> pl.DataFrame:
    return (
        df.group_by(col)
        .agg(
            pl.len().alias("n"),
            pl.col("parsed").sum().alias("p"),
            pl.col("correct").sum().alias("c"),
        )
        .sort(col)
    )


def precision(title: str, rows: list[dict[str, Any]]) -> str:
    df = pl.DataFrame(rows, infer_schema_length=None).drop("got", "want")
    n = df.height
    p = int(df["parsed"].sum())
    c = int(df["correct"].sum())
    refused = df.filter(pl.col("null_label") & ~pl.col("parsed")).height
    nulls = int(df["null_label"].sum())
    missed = df.filter(~pl.col("null_label") & ~pl.col("parsed")).height
    texts = {r["text"]: r for r in rows if r["parsed"]}
    tc = sum(r["correct"] for r in texts.values())
    out = [f"## Precision: {title}", ""]
    out.append(f"- Sample signs: {n}; parsed: {p} ({pct(p, n)} sample coverage)")
    out.append(
        f"- Parsed and equal to the label: {c} of {p} signs = **{pct(c, p)}**"
        f" (95% Wilson interval {wilson(c, p)}); by distinct text {tc} of {len(texts)}"
    )
    out.append(f"- Labelled not expressible: {nulls}; correctly left unparsed: {refused}")
    out.append(f"- Expressible but left unparsed: {missed}")
    out.append("")
    for col, head in (("stratum", "Stratum"), ("nom_arrond", "Borough")):
        trows = [
            [r[col], r["n"], r["p"], r["c"], pct(r["c"], r["p"])] for r in by(df, col).to_dicts()
        ]
        out += [table([head, "Sample", "Parsed", "Correct", "Precision"], trows), ""]
    return "\n".join(out)


def live_estimate(signs: pl.DataFrame, dev: dict[str, Any], held: list[dict[str, Any]]) -> str:
    """Precision over all parsed live signs: exact for texts in the dev labels, estimated per
    stratum from the held-out sample for the rest."""
    texts = signs["description_rpa"].fill_null("").unique().to_list()
    status = {t: label_of(t) for t in texts}
    signs = signs.with_columns(pl.col("description_rpa").fill_null("").alias("t")).with_columns(
        pl.col("t").replace_strict({t: s[0] for t, s in status.items()}).alias("parsed"),
        pl.col("t").is_in(list(dev)).alias("dev"),
    )
    parsed = signs.filter(pl.col("parsed"))
    dev_ok = {
        t: canonical(status[t][1]) == canonical(dev[t]) for t in dev if t in status and status[t][0]
    }
    known = parsed.filter(pl.col("dev"))
    known_ok = known.filter(pl.col("t").replace_strict(dev_ok, default=False)).height
    hdf = by(pl.DataFrame(held, infer_schema_length=None).drop("got", "want"), "stratum")
    h_all = sum(r["correct"] for r in held) / max(1, sum(r["parsed"] for r in held))
    h_prec = {r["stratum"]: r["c"] / r["p"] for r in hdf.to_dicts() if r["p"]}
    rest = parsed.filter(~pl.col("dev")).group_by("stratum").len()
    est = sum(n * h_prec.get(s, h_all) for s, n in rest.iter_rows())
    n_rest = int(rest["len"].sum())
    total = parsed.height
    out = ["## Precision over all parsed live signs (estimate)", ""]
    out.append(
        f"- Parsed live signs whose text is in the dev labels: {known.height:,}"
        f" ({pct(known.height, total)}); right: {known_ok:,} (exact, every one checked)"
    )
    out.append(
        f"- The other {n_rest:,} parsed live signs: held-out precision of their stratum applied"
    )
    hc = sum(r["correct"] for r in held)
    hp = sum(r["parsed"] for r in held)
    floor = known_ok + n_rest * wilson_low(hc, hp)
    out.append(f"- Estimate: **{100 * (known_ok + est) / total:.1f}%** of parsed live signs right")
    out.append(
        f"- Floor, with the held-out part at its 95% Wilson lower bound"
        f" ({100 * wilson_low(hc, hp):.1f}%): {100 * floor / total:.1f}%"
    )
    out.append("")
    return "\n".join(out)


def mismatches(rows: list[dict[str, Any]]) -> list[str]:
    return [
        f"- `{r['text']}`\n  - got:  {json.dumps(r['got'], ensure_ascii=False)}\n"
        f"  - want: {json.dumps(r['want'], ensure_ascii=False)}"
        for r in {r["text"]: r for r in rows if r["parsed"] and not r["correct"]}.values()
    ]


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    raw = Path(args[0] if args else "data/raw")
    signs = validate(SOURCES_BY_KEY["sign"], raw).frame.filter(pl.col("description_rep") == "Réel")
    signs = signs.with_columns(
        pl.col("description_rpa").map_elements(stratum, return_dtype=pl.String).alias("stratum"),
        pl.col("nom_arrond").fill_null("(none)"),
    )
    dev: dict[str, Any] = json.loads((FIXTURES / "labels.json").read_text("utf-8"))
    held: dict[str, Any] = json.loads((FIXTURES / "holdout_labels.json").read_text("utf-8"))
    dev_rows = judge(pl.read_csv(FIXTURES / "sample.csv", infer_schema=False), dev)
    held_rows = judge(pl.read_csv(FIXTURES / "holdout.csv", infer_schema=False), held)
    print(coverage(signs))
    print(precision("held-out sample (never seen while writing the parser)", held_rows))
    print(live_estimate(signs, dev, held_rows))
    print(precision("dev sample (the parser was written against it)", dev_rows))
    if "--mismatches" in sys.argv:
        for name, rows in (("held-out", held_rows), ("dev", dev_rows)):
            wrong = mismatches(rows)
            print(f"## Parsed but wrong, {name} ({len(wrong)} distinct texts)\n")
            print("\n".join(wrong) + "\n")


if __name__ == "__main__":
    main()
