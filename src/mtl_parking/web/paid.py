"""Paid spaces of the Agence de mobilité durable: when each one is paid, what it costs, its bans.

Every paid space has exactly one regulation of type ``U`` (its paid hours and maximum stay, in
hours). Types ``I`` (no parking during a period, e.g. street cleaning) and ``R`` (towing zone at
rush hour) say when the space may not be used at all. The other types (``Q`` time limits on test
streets, ``M``/``D`` daily maximum prices, ``G`` free periods, …) are listed but not evaluated:
see docs/paid-layer.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import TYPE_CHECKING, Any, LiteralString

if TYPE_CHECKING:
    import psycopg

PAID_HOURS = "U"
BANS = frozenset({"I", "R"})
NOT_LISTED = BANS | {PAID_HOURS, "Z"}  # Z only says "except banned periods"
END_OF_DAY = time(23, 59)  # the agency writes midnight as 23:59:59 (and 24:00:00 for meters)
DAYS = ("lun", "mar", "mer", "jeu", "ven", "sam", "dim")  # Monday = 0, as datetime.weekday()


@dataclass(frozen=True, slots=True)
class Period:
    days: frozenset[int]
    start: time
    end: time

    def covers(self, at: datetime) -> bool:
        t = at.time()
        end_all_day = self.end >= END_OF_DAY
        if self.start <= self.end:
            return at.weekday() in self.days and self.start <= t and (end_all_day or t < self.end)
        # Overnight, e.g. 17 h - 6 h: starts on a listed day and runs into the next morning.
        yesterday = (at - timedelta(days=1)).weekday()
        return (at.weekday() in self.days and t >= self.start) or (
            yesterday in self.days and t < self.end
        )

    def as_json(self) -> dict[str, Any]:
        end = "24:00" if self.end >= END_OF_DAY else self.end.strftime("%H:%M")
        return {"days": sorted(self.days), "start": self.start.strftime("%H:%M"), "end": end}


@dataclass(frozen=True, slots=True)
class Regulation:
    code: str
    type: str
    description: str
    season: tuple[str, str]  # (DDMM, DDMM), inclusive
    max_hours: int | None
    periods: tuple[Period, ...]

    def in_season(self, at: datetime) -> bool:
        start, end = (f"{d[2:]}{d[:2]}" for d in self.season)  # DDMM -> MMDD to compare
        today = at.strftime("%m%d")
        return start <= today <= end if start <= end else today >= start or today <= end

    def in_force(self, at: datetime) -> bool:
        return self.in_season(at) and any(p.covers(at) for p in self.periods)

    def as_json(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "type": self.type,
            "text": self.description,
            "season": list(self.season),
            "periods": [p.as_json() for p in self.periods],
        }


REGULATIONS_SQL: LiteralString = """
SELECT r.code, r.type, min(rp.description), r.date_debut_ddmm, r.date_fin_ddmm, r.max_heures,
       coalesce(array_agg(ARRAY[p.heure_debut::text, p.heure_fin::text,
         concat_ws(',', CASE WHEN p.lun THEN '0' END, CASE WHEN p.mar THEN '1' END,
           CASE WHEN p.mer THEN '2' END, CASE WHEN p.jeu THEN '3' END, CASE WHEN p.ven THEN '4' END,
           CASE WHEN p.sam THEN '5' END, CASE WHEN p.dim THEN '6' END)]
         ORDER BY p.period_id) FILTER (WHERE p.period_id IS NOT NULL), '{}')
FROM staging.paid_regulation r
LEFT JOIN staging.paid_regulation_period rp USING (code)
LEFT JOIN staging.paid_period p USING (period_id)
GROUP BY r.code, r.type, r.date_debut_ddmm, r.date_fin_ddmm, r.max_heures
"""

# Spaces in a box with the codes of their regulations. Off-street lots included (``kind`` H).
PLACES_SQL: LiteralString = """
SELECT p.no_place, p.longitude, p.latitude, nullif(trim(p.nom_rue), ''), p.localisation,
       p.genre = 'HANDICAPÉ', p.tarif_horaire_cents, p.tarif_max_cents,
       ARRAY(SELECT pr.code FROM staging.paid_place_regulation pr
             WHERE pr.no_place = p.no_place ORDER BY pr.code)
FROM staging.paid_place p
WHERE p.geom && ST_MakeEnvelope(%s, %s, %s, %s, 4326) AND p.statut = '1'
ORDER BY p.no_place
LIMIT %s
"""


def _time(s: str) -> time:
    return END_OF_DAY if s.startswith("24") else time.fromisoformat(s)


def load_regulations(conn: psycopg.Connection) -> dict[str, Regulation]:
    regs: dict[str, Regulation] = {}
    for code, typ, desc, start, end, max_h, periods in conn.execute(REGULATIONS_SQL).fetchall():
        ps = tuple(
            sorted(
                (
                    Period(frozenset(int(d) for d in days.split(",") if d), _time(a), _time(b))
                    for a, b, days in periods
                    if a and b
                ),
                key=lambda p: (min(p.days, default=7), p.start),
            )
        )
        clean = " ".join((desc or "").split())
        regs[code] = Regulation(code, typ, clean, (start, end), max_h, ps)
    return regs


def place_feature(
    row: tuple[Any, ...], regs: dict[str, Regulation], at: datetime
) -> dict[str, Any]:
    no, lon, lat, street, kind, disabled, rate, max_price, codes = row
    mine = [regs[c] for c in codes if c in regs]
    hours = next((r for r in mine if r.type == PAID_HOURS), None)
    bans = [r for r in mine if r.type in BANS and r.in_season(at)]
    banned = next((r for r in bans if r.in_force(at)), None)
    return {
        "type": "Feature",
        "id": no,
        "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
        "properties": {
            "id": no,
            "street": street,
            "lot": kind == "H",
            "disabled": bool(disabled),
            "rate_cents": rate,
            "max_cents": max_price,
            "max_hours": hours.max_hours if hours else None,
            "paid_now": bool(hours and hours.in_force(at)),
            "banned_now": banned.code if banned else None,
            "paid_hours": [p.as_json() for p in hours.periods] if hours else [],
            "bans": [r.as_json() for r in bans],
            "other": sorted({r.description for r in mine if r.type not in NOT_LISTED}),
        },
    }
