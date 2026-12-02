"""``evaluate(stretch, moment) -> Verdict``: can a car park on this stretch now, and until when.

Pure: no I/O, no clock. Times on signs are Montréal wall-clock times, so a moment is converted to
``America/Toronto`` before it is compared with a rule; durations ("until when", "for N hours")
are measured in real elapsed time, so a DST night is one hour shorter or longer.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from mtl_parking.engine.calendar import is_school_day
from mtl_parking.rules.model import (
    MINUTES_PER_DAY,
    Action,
    Day,
    Rule,
    Schedule,
    Season,
    UserClass,
    Window,
)

TZ = ZoneInfo("America/Toronto")
HORIZON_DAYS = 14


class Status(StrEnum):
    """What a stretch means for the driver, most restrictive first."""

    NO_STOPPING = "no_stopping"
    NO_PARKING = "no_parking"
    RESERVED = "reserved"  # parking only for some users, not this driver
    UNKNOWN = "unknown"  # a sign covers the stretch but could not be read
    PAID = "paid"
    LIMITED = "limited"  # allowed for at most ``max_minutes``
    ALLOWED = "allowed"
    NO_SIGNS = "no_signs"  # no sign recorded for this stretch


SEVERITY = {s: i for i, s in enumerate(Status)}


@dataclass(frozen=True, slots=True)
class SignRule:
    """One sign covering a stretch: its id and text, and its rule (``None``: not parsed)."""

    sign_id: int
    text: str
    rule: Rule | None


@dataclass(frozen=True, slots=True)
class Stretch:
    id: int
    signs: tuple[SignRule, ...] = ()


@dataclass(frozen=True, slots=True)
class Driver:
    """Who is parking. The default is an ordinary car with no permit."""

    classes: frozenset[UserClass] = field(default_factory=frozenset[UserClass])
    permit_zone: str | None = None
    truck: bool = False


ANYONE = Driver()


@dataclass(frozen=True, slots=True)
class Effect:
    sign_id: int
    text: str
    status: Status
    max_minutes: int | None = None


@dataclass(frozen=True, slots=True)
class Verdict:
    status: Status
    max_minutes: int | None
    effects: tuple[Effect, ...]  # the signs in force at that moment, and what each one says
    until: datetime | None = None  # when the answer changes (None: not within the horizon)
    next_status: Status | None = None
    next_max_minutes: int | None = None
    notes: tuple[str, ...] = ()

    @property
    def key(self) -> tuple[Status, int | None]:
        return (self.status, self.max_minutes)


# --- when is a rule in force --------------------------------------------------------------------


def in_season(season: Season | None, d: date) -> bool:
    if season is None:
        return True
    md = (d.month, d.day)
    a, b = (season.start.month, season.start.day), (season.end.month, season.end.day)
    return a <= md <= b if a <= b else md >= a or md <= b


def _day_ok(rule: Rule, sched: Schedule, d: date) -> bool:
    if sched.days is not None and Day(d.weekday()) not in sched.days:
        return False
    if not in_season(rule.season, d):
        return False
    return not (rule.school_days and not is_school_day(d))


def in_force(rule: Rule, local: datetime) -> bool:
    """Whether the rule applies at this Montréal wall-clock time.

    A window that runs past midnight (``22h-6h LUN``) belongs to the day it starts on: its
    season, weekday and school-day checks use that day.
    """
    d, m = local.date(), local.hour * 60 + local.minute
    if not rule.schedules:
        sched = Schedule(None, ())
        return _day_ok(rule, sched, d)
    yesterday = d - timedelta(days=1)
    for s in rule.schedules:
        for w in s.windows or (Window(0, MINUTES_PER_DAY),):
            if w.overnight:
                if m >= w.start and _day_ok(rule, s, d):
                    return True
                if m < w.end and _day_ok(rule, s, yesterday):
                    return True
            elif w.start <= m < w.end and _day_ok(rule, s, d):
                return True
    return False


# --- what a rule in force means for this driver ---------------------------------------------------


def _exempt(rule: Rule, driver: Driver, classes: frozenset[UserClass]) -> bool:
    mine = classes & driver.classes
    if not mine:
        return False
    if rule.permit_zone and mine <= {UserClass.PERMIT_HOLDER, UserClass.RESIDENT_PERMIT}:
        return driver.permit_zone == rule.permit_zone
    return True


def effect(rule: Rule, driver: Driver) -> tuple[Status, int | None] | None:  # noqa: PLR0911
    """The effect of a rule in force, or ``None`` when it does not concern this driver."""
    if rule.vehicle is not None and not driver.truck:
        return None
    match rule.action:
        case Action.NO_STOPPING | Action.NO_PARKING:
            if _exempt(rule, driver, rule.exempt):
                return None
            status = Status.NO_STOPPING if rule.action is Action.NO_STOPPING else Status.NO_PARKING
            return (status, None)
        case Action.PARKING:
            if rule.reserved_for and not _exempt(rule, driver, rule.reserved_for):
                return (Status.RESERVED, None)
            limit = None if _exempt(rule, driver, rule.exempt) else rule.max_minutes
            if rule.paid:
                return (Status.PAID, limit)
            return (Status.LIMITED, limit) if limit else (Status.ALLOWED, None)
        case Action.MODIFIER:
            return None  # a sub-plate the builder could not attach to a sign


def _combine(effects: Iterable[Effect], any_signs: bool) -> tuple[Status, int | None]:
    status, limit = (Status.ALLOWED if any_signs else Status.NO_SIGNS), None
    for e in effects:
        if SEVERITY[e.status] < SEVERITY[status]:
            status, limit = e.status, e.max_minutes
        elif e.status == status and e.max_minutes is not None:
            limit = e.max_minutes if limit is None else min(limit, e.max_minutes)
    return status, limit


def snapshot(stretch: Stretch, local: datetime, driver: Driver) -> Verdict:
    """The verdict at one moment, without looking ahead."""
    effects: list[Effect] = []
    notes: list[str] = []
    for s in stretch.signs:
        if s.rule is None:
            effects.append(Effect(s.sign_id, s.text, Status.UNKNOWN))
            continue
        if not in_force(s.rule, local):
            continue
        if s.rule.school_days:
            notes.append("school days are approximated")
        eff = effect(s.rule, driver)
        if eff is not None:
            effects.append(Effect(s.sign_id, s.text, eff[0], eff[1]))
    status, limit = _combine(effects, bool(stretch.signs))
    return Verdict(status, limit, tuple(effects), notes=tuple(dict.fromkeys(notes)))


# --- looking ahead -------------------------------------------------------------------------------


def _wall(d: date, minute: int) -> datetime:
    extra, m = divmod(minute, MINUTES_PER_DAY)
    return datetime.combine(d + timedelta(days=extra), time(m // 60, m % 60), tzinfo=TZ)


def _dst_jumps(d: date) -> Iterator[datetime]:
    """The instants on day ``d`` when the wall clock jumps (always on a whole UTC hour here)."""
    a, b = _wall(d, 0).astimezone(UTC), _wall(d + timedelta(days=1), 0).astimezone(UTC)
    if a.astimezone(TZ).utcoffset() == b.astimezone(TZ).utcoffset():
        return
    t = a
    while t < b:
        nxt = t + timedelta(hours=1)
        if t.astimezone(TZ).utcoffset() != nxt.astimezone(TZ).utcoffset():
            yield nxt
        t = nxt


def change_points(stretch: Stretch, start: date, days: int) -> Iterator[datetime]:
    """Every moment at which some rule could switch on or off: window edges, midnights and DST
    jumps. A wall time that happens twice (the night clocks go back) gives both instants."""
    for i in range(days + 1):
        d = start + timedelta(days=i)
        yield from _dst_jumps(d)
        edges = [0]
        for s in stretch.signs:
            if s.rule is None:
                continue
            for sched in s.rule.schedules:
                for w in sched.windows:
                    edges += [w.start, w.end if not w.overnight else w.end + MINUTES_PER_DAY]
        for m in edges:
            p = _wall(d, m)
            yield p
            yield p.replace(fold=1)


def evaluate(
    stretch: Stretch,
    moment: datetime,
    driver: Driver = ANYONE,
    horizon_days: int = HORIZON_DAYS,
) -> Verdict:
    """The verdict at ``moment`` (timezone-aware), when it next changes, and to what."""
    if moment.tzinfo is None:
        raise ValueError("moment must be timezone-aware")
    # Aware datetimes that share a tzinfo compare and subtract by wall clock in Python, so all
    # ordering and arithmetic happens in UTC; wall-clock times are only for reading rules.
    utc = moment.astimezone(UTC)
    local = utc.astimezone(TZ)
    now = snapshot(stretch, local, driver)
    first_day = local.date() - timedelta(days=1)  # yesterday's overnight windows end today
    horizon = _wall(local.date() + timedelta(days=horizon_days), 0).astimezone(UTC)
    points = {p.astimezone(UTC) for p in change_points(stretch, first_day, horizon_days + 1)}
    for p in sorted(x for x in points if utc < x <= horizon):
        v = snapshot(stretch, p.astimezone(TZ), driver)
        if v.key != now.key:
            return Verdict(
                now.status,
                now.max_minutes,
                now.effects,
                until=p.astimezone(TZ),
                next_status=v.status,
                next_max_minutes=v.max_minutes,
                notes=now.notes,
            )
    return now


def allowed_for(verdict: Verdict, moment: datetime) -> timedelta | None:
    """How long a car may stay from ``moment``: ``None`` if it may not park now, ``timedelta.max``
    when nothing changes within the horizon. A time limit caps it."""
    if verdict.status not in (Status.ALLOWED, Status.LIMITED, Status.PAID, Status.NO_SIGNS):
        return None
    if verdict.until is None:
        span = timedelta.max
    else:
        span = verdict.until.astimezone(UTC) - moment.astimezone(UTC)
    if verdict.max_minutes is not None:
        span = min(span, timedelta(minutes=verdict.max_minutes))
    return span
