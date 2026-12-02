"""Check the curb rules built from signs against the paid-parking regulations, space by space.

    uv run python scripts/crosscheck_paid.py > docs/paid-crosscheck.md

The Agence de mobilité durable ties each paid space to its regulations, and some of them are the
city's sign prohibitions: type ``I`` (no parking, mostly street cleaning) and ``R`` (towing
zones); types ``H`` and ``B`` reserve a space for disabled drivers or electric cars. That is an
independent record of when an ordinary car may not park at an exact spot. For every on-street
paid space this script finds the curb stretch built from the signs (``serving.curb_stretch``,
within 10 m of the space's centre) and compares, every 30 minutes over two weeks (one inside the
April-December cleaning season, one outside it), whether each side says parking is banned.

Our side: the stretch's verdict for an ordinary car is ``no_parking``, ``no_stopping`` or
``reserved``. Their side: an ``I`` or ``R`` regulation of the space is in force, or the space is
``H``/``B`` reserved. Regulations marked as tests (``test``, ``TESTGTR``) are left out.

Spaces are split in two halves by a hash of their number, so that a change to the curb rules tried
on one half can be checked on the other: ``--half tune`` or ``--half check`` (default: both).
"""

from __future__ import annotations

import hashlib
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from typing import Any

import psycopg

from mtl_parking.config import connect, load_settings
from mtl_parking.engine.evaluate import ANYONE, TZ, SignRule, Status, Stretch, snapshot
from mtl_parking.rules.model import (
    Action,
    Day,
    MonthDay,
    Rule,
    Schedule,
    Season,
    Window,
    rule_from_label,
)

MATCH_M = 10
WEEKS = (date(2026, 5, 11), date(2027, 1, 11))  # Mondays, no DST change in either week
STEP = timedelta(minutes=30)
OursT = tuple[tuple[bool | None, ...], tuple[str, ...]]  # per moment: banned?, by what
BAN = {Status.NO_PARKING, Status.NO_STOPPING, Status.RESERVED}
RESERVED_TYPES = ("H", "B")
# the 11 boroughs whose sign inventory is maintained (docs/data-notes.md, "Coverage per borough")
MAINTAINED = {
    "Le Plateau-Mont-Royal",
    "Outremont",
    "Ville-Marie",
    "Le Sud-Ouest",
    "Rosemont-La Petite-Patrie",
    "Ahuntsic-Cartierville",
    "Mercier-Hochelaga-Maisonneuve",
    "Côte-des-Neiges-Notre-Dame-de-Grâce",
    "Villeray-Saint-Michel-Parc-Extension",
    "Anjou",
    "Rivière-des-Prairies-Pointe-aux-Trembles",
}

PLACES = """
WITH p AS (
  SELECT no_place, ST_SetSRID(ST_MakePoint(centre_longitude, centre_latitude), 4326) AS pt
  FROM staging.paid_place
  WHERE localisation = 'S' AND centre_longitude <> 0 AND statut = '1'
)
SELECT p.no_place, c.stretch_id, c.borough, c.street,
       ST_Distance(c.geom::geography, p.pt::geography) AS d
FROM p
CROSS JOIN LATERAL (
  SELECT stretch_id, borough, street, geom FROM serving.curb_stretch
  ORDER BY geom <-> p.pt LIMIT 1
) c
"""


def moments() -> list[datetime]:
    out: list[datetime] = []
    for monday in WEEKS:
        t = datetime.combine(monday, time(0, 0), tzinfo=TZ)
        end = t + timedelta(days=7)
        while t < end:
            out.append(t)
            t += STEP
    return out


def _minutes(t: time, *, end: bool) -> int:
    m = t.hour * 60 + t.minute
    if end and (t.second == 59 or m == 0) and t.hour in (23, 0):
        return 1440 if t.hour == 23 and t.minute == 59 else m or 1440  # 23:59:59 / 24:00
    return m


def agence_rules(cur: psycopg.Cursor[Any]) -> tuple[dict[str, list[Rule]], dict[str, str]]:
    """Each I/R/H/B regulation code as engine rules (one per period), and its description."""
    periods: dict[str, list[tuple[frozenset[Day], int, int]]] = defaultdict(list)
    descriptions: dict[str, str] = {}
    rows = cur.execute(
        """
        SELECT r.code, r.type, r.date_debut_ddmm, r.date_fin_ddmm, rp.description,
               p.heure_debut, p.heure_fin, p.lun, p.mar, p.mer, p.jeu, p.ven, p.sam, p.dim
        FROM staging.paid_regulation r
        JOIN staging.paid_regulation_period rp USING (code)
        JOIN staging.paid_period p USING (period_id)
        WHERE r.type IN ('I', 'R', 'H', 'B')
        """
    ).fetchall()
    seasons: dict[str, Season | None] = {}
    out: dict[str, list[Rule]] = {}
    for code, typ, start, end, desc, h1, h2, *flags in rows:
        if "test" in f"{code} {desc}".lower():
            continue
        descriptions[code] = desc
        if typ in RESERVED_TYPES:  # their periods are placeholders: reserved at all times
            out[code] = [Rule(action=Action.NO_PARKING)]
            continue
        days = frozenset(Day(i) for i, f in enumerate(flags) if f)
        a, b = _minutes(h1, end=False), _minutes(h2, end=True)
        if not days or (b - a) % 1440 < 5:  # empty or test periods (00:00:01-00:00:59)
            continue
        periods[code].append((days, a, b))
        s = Season(MonthDay(int(start[2:]), int(start[:2])), MonthDay(int(end[2:]), int(end[:2])))
        seasons[code] = None if (start, end) == ("0101", "3112") else s
    for code, ps in periods.items():
        out[code] = [
            Rule(
                action=Action.NO_PARKING,
                schedules=(Schedule(days, (Window(a % 1440, b),)),),
                season=seasons[code],
            )
            for days, a, b in ps
        ]
    return out, descriptions


def main() -> None:  # noqa: PLR0912, PLR0915 - one report, top to bottom
    half = sys.argv[sys.argv.index("--half") + 1] if "--half" in sys.argv else "both"
    settings = load_settings()
    times = moments()
    with connect(settings) as conn, conn.cursor() as cur:
        rules, descriptions = agence_rules(cur)
        place_codes: dict[str, list[str]] = defaultdict(list)
        for place, code in cur.execute("SELECT no_place, code FROM staging.paid_place_regulation"):
            place_codes[place].append(code)
        matches = cur.execute(PLACES).fetchall()
        stretch_ids = {sid for _p, sid, _b, _s, d in matches if d <= MATCH_M}
        signs: dict[int, list[SignRule]] = defaultdict(list)
        for sid, sign_id, text, rule in cur.execute(
            """
            SELECT c.stretch_id, s.sign_id, s.text, s.rule
            FROM serving.curb_stretch c
            CROSS JOIN LATERAL unnest(c.sign_ids) AS u(sign_id)
            JOIN serving.sign s ON s.sign_id = u.sign_id
            WHERE c.stretch_id = ANY(%s)
            """,
            (list(stretch_ids),),
        ):
            signs[sid].append(SignRule(sign_id, text, rule_from_label(rule) if rule else None))

    # one vector per distinct stretch and per distinct set of agency codes
    def ours(sid: int) -> OursT:
        s = Stretch(sid, tuple(signs.get(sid, [])))
        flags: list[bool | None] = []
        why: list[str] = []
        for t in times:
            v = snapshot(s, t, ANYONE)
            flags.append(None if v.status is Status.UNKNOWN else v.status in BAN)
            why.append(" + ".join(sorted({e.text for e in v.effects if e.status in BAN})))
        return tuple(flags), tuple(why)

    def theirs(codes: tuple[str, ...]) -> tuple[bool, ...]:
        rs = [r for c in codes for r in rules.get(c, [])]
        s = Stretch(0, tuple(SignRule(0, "", r) for r in rs))
        return tuple(snapshot(s, t, ANYONE).status in BAN for t in times)

    our_cache: dict[int, OursT] = {}
    their_cache: dict[tuple[str, ...], tuple[bool, ...]] = {}
    conf: Counter[tuple[str, str]] = Counter()
    matched = [m for m in matches if m[4] <= MATCH_M and in_half(m[0], half)]
    places_total = sum(in_half(m[0], half) for m in matches)
    exact = with_ban = exact_with_ban = unknown_places = no_sign = 0
    by_borough: dict[str, Counter[str]] = defaultdict(Counter)
    we_only: Counter[str] = Counter()  # space-moments by the sign text that bans
    they_only: Counter[tuple[str, str]] = Counter()  # by agency text, and whether we have signs
    for place, sid, borough, _street, _d in matched:
        codes = tuple(sorted(c for c in place_codes.get(place, []) if c in rules))
        if sid not in our_cache:
            our_cache[sid] = ours(sid)
        if codes not in their_cache:
            their_cache[codes] = theirs(codes)
        (o, why), th = our_cache[sid], their_cache[codes]
        if any(x is None for x in o):
            unknown_places += 1
            by_borough[borough or "?"]["unknown"] += 1
            continue
        no_sign += not signs.get(sid)
        their_text = " + ".join(descriptions[c] for c in codes)
        has_signs = "signs" if signs.get(sid) else "no sign"
        for a, b, reason in zip(o, th, why, strict=True):
            conf[("ban" if b else "ok", "ban" if a else "ok")] += 1
            if a and not b:
                we_only[reason] += 1
            elif b and not a:
                they_only[(their_text, has_signs)] += 1
        same = o == th
        exact += same
        if any(th):
            with_ban += 1
            exact_with_ban += same
        by_borough[borough or "?"]["same" if same else "differs"] += 1

    n = sum(conf.values())

    def pct(a: int, b: int) -> str:
        return f"{100 * a / b:.1f}%" if b else "n/a"

    w = sys.stdout.write
    w("# Curb rules vs paid-space regulations\n\n")
    w(
        "Generated by `scripts/crosscheck_paid.py` (method in its docstring). Moments: every 30 min"
        f" over the weeks of {WEEKS[0]} and {WEEKS[1]}, {len(times)} moments per space."
        f" Spaces: {half}.\n\n"
    )
    w(f"- On-street paid spaces: {places_total:,}; within {MATCH_M} m of a curb stretch:")
    w(f" {len(matched):,} ({pct(len(matched), places_total)})\n")
    w(f"- Left out because a sign on the stretch could not be read: {unknown_places:,}\n")
    compared = len(matched) - unknown_places
    w(f"- Compared: {compared:,} spaces, {no_sign:,} of them on a stretch with no sign\n")
    w(f"- **Same schedule at every moment: {exact:,} ({pct(exact, compared)})**\n")
    w(
        f"- Spaces the agency closes to ordinary cars at some moment: {with_ban:,}; same schedule:"
        f" {exact_with_ban:,} ({pct(exact_with_ban, with_ban)})\n"
    )
    m_same = sum(c["same"] for b, c in by_borough.items() if b in MAINTAINED)
    m_tot = m_same + sum(c["differs"] for b, c in by_borough.items() if b in MAINTAINED)
    w(
        f"- In the 11 boroughs whose sign inventory is maintained: {m_same:,} of {m_tot:,}"
        f" ({pct(m_same, m_tot)})\n\n"
    )
    w("Space-moments (rows: agency; columns: signs; *ban* = an ordinary car may not park):\n\n")
    w("| agency \\ signs | ok | ban |\n|---|---|---|\n")
    for a in ("ok", "ban"):
        w(f"| {a} | {conf[(a, 'ok')]:,} | {conf[(a, 'ban')]:,} |\n")
    agree = conf[("ok", "ok")] + conf[("ban", "ban")]
    they = conf[("ban", "ok")] + conf[("ban", "ban")]
    we = conf[("ok", "ban")] + conf[("ban", "ban")]
    w(f"\nAgreement: {pct(agree, n)} of {n:,} space-moments. When the agency says banned, the")
    w(f" signs agree {pct(conf[('ban', 'ban')], they)}; when the signs say banned, the agency")
    w(f" agrees {pct(conf[('ban', 'ban')], we)}.\n\n")
    w("## By borough (of the stretch)\n\n| Borough | Same | Differs | Unreadable sign |\n")
    w("|---|---|---|---|\n")
    for b, c in sorted(by_borough.items(), key=lambda kv: -sum(kv[1].values())):
        tot = c["same"] + c["differs"]
        w(
            f"| {b} | {c['same']:,} ({pct(c['same'], tot)}) | {c['differs']:,}"
            f" | {c['unknown']:,} |\n"
        )
    w("\n## Signs ban, agency allows: by the sign that bans\n\n| Space-moments | Sign |\n")
    w("|---|---|\n")
    for text, k in we_only.most_common(15):
        w(f"| {k:,} | `{text[:110]}` |\n")
    w("\n## Agency bans, signs allow: by the agency regulation\n\n")
    w("| Space-moments | Agency regulation | Stretch |\n|---|---|---|\n")
    for (text, has), k in they_only.most_common(15):
        w(f"| {k:,} | {text[:110]} | {has} |\n")


def in_half(place: str, half: str) -> bool:
    if half == "both":
        return True
    odd = hashlib.sha256(place.encode()).digest()[0] % 2 == 1
    return odd == (half == "check")


if __name__ == "__main__":
    main()
