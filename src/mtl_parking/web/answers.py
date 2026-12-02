"""From the engine's verdicts to what the API returns. Pure: no I/O."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from mtl_parking.engine.evaluate import (
    TZ,
    Driver,
    SignRule,
    Status,
    Stretch,
    Verdict,
    allowed_for,
    evaluate,
    snapshot,
)
from mtl_parking.rules.model import UserClass
from mtl_parking.web.catalog import Catalog

COMPASS = ("n", "ne", "e", "se", "s", "sw", "w", "nw")
PARKABLE = frozenset({Status.ALLOWED, Status.LIMITED, Status.PAID})


def compass(azimuth_rad: float | None) -> str | None:
    """An azimuth (radians clockwise from north, as PostGIS gives it) as one of 8 points."""
    if azimuth_rad is None or math.isnan(azimuth_rad):
        return None
    deg = math.degrees(azimuth_rad) % 360
    return COMPASS[round(deg / 45) % 8]


def driver_from(users: Iterable[UserClass]) -> Driver:
    return Driver(classes=frozenset(users))


def rules_key(stretch: Stretch) -> frozenset[Any]:
    """Two stretches whose signs carry the same rules get the same status at every moment."""
    return frozenset(s.rule if s.rule is not None else ("unknown", s.text) for s in stretch.signs)


def status_of(stretch: Stretch, at: datetime, driver: Driver) -> Verdict:
    return snapshot(stretch, at.astimezone(TZ), driver)


def minutes(span: timedelta | None) -> int | None:
    """``None``: may not park; -1: no change within the engine's horizon."""
    if span is None:
        return None
    if span == timedelta.max:
        return -1
    return int(span.total_seconds() // 60)


@dataclass(frozen=True, slots=True)
class Row:
    """A curb stretch as read from PostGIS for an answer."""

    stretch_id: int
    segment_id: int
    side: str
    street: str | None
    borough: str | None
    sign_ids: list[int]
    length_m: float
    distance_m: float | None
    azimuth: float | None  # from the street's centre line to the stretch
    geometry: dict[str, Any] | None


def sign_detail(cat: Catalog, s: SignRule, verdict: Verdict) -> dict[str, Any]:
    info = cat.signs.get(s.sign_id)
    effect = next((e for e in verdict.effects if e.sign_id == s.sign_id), None)
    return {
        "sign_id": s.sign_id,
        "code": info.code if info else None,
        "text": s.text,
        "plates": list(info.plates) if info else [],
        "rule": info.label if info else None,
        "unparsed_reason": info.reason if info else None,
        "pole_id": info.pole_id if info else None,
        "arrow": info.arrow if info else None,
        "in_force": effect is not None,
        "effect": effect.status.value if effect else None,
    }


def answer(cat: Catalog, row: Row, at: datetime, driver: Driver) -> dict[str, Any]:
    """The full spot answer for one stretch: verdict, until when, next change, source signs."""
    stretch = cat.stretch(row.stretch_id, row.sign_ids)
    v = evaluate(stretch, at, driver)
    return {
        "stretch_id": row.stretch_id,
        "segment_id": row.segment_id,
        "street": row.street,
        "borough": row.borough,
        "side": compass(row.azimuth),
        "length_m": round(row.length_m, 1),
        "distance_m": None if row.distance_m is None else round(row.distance_m, 1),
        "status": v.status.value,
        "max_minutes": v.max_minutes,
        "until": v.until.isoformat() if v.until else None,
        "next_status": v.next_status.value if v.next_status else None,
        "next_max_minutes": v.next_max_minutes,
        "allowed_minutes": minutes(allowed_for(v, at)),
        "notes": list(v.notes),
        "signs": [sign_detail(cat, s, v) for s in stretch.signs],
        "geometry": row.geometry,
    }


def stays_allowed(stretch: Stretch, at: datetime, driver: Driver, need: timedelta) -> int | None:
    """Minutes a car may stay from ``at`` if that is at least ``need``, else ``None``. Looks
    ahead only as far as it has to."""
    if status_of(stretch, at, driver).status not in PARKABLE:
        return None
    days = max(1, math.ceil(need / timedelta(days=1)))
    span = allowed_for(evaluate(stretch, at, driver, horizon_days=days), at)
    if span is None or span < need:
        return None
    return minutes(span)
