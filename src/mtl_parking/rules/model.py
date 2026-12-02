"""What a parking sign means, as data.

A :class:`Rule` is the structured reading of one sign's text. It says nothing about where the sign
is or which way its arrow points: that is the curb stretch's job (Phase 3). Times are minutes
since midnight; an end of 1440 is "24:00", and an end at or before the start runs past midnight.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum, StrEnum
from typing import Any

MINUTES_PER_DAY = 24 * 60


class Action(StrEnum):
    NO_STOPPING = "no_stopping"  # \A: no stopping at all
    NO_PARKING = "no_parking"  # \P: stopping briefly is allowed, parking is not
    PARKING = "parking"  # P: parking allowed, possibly limited or reserved
    MODIFIER = "modifier"  # a sub-plate or text that changes the sign above it


class Day(IntEnum):
    MON = 0
    TUE = 1
    WED = 2
    THU = 3
    FRI = 4
    SAT = 5
    SUN = 6

    @property
    def code(self) -> str:
        return ("mon", "tue", "wed", "thu", "fri", "sat", "sun")[self]


class UserClass(StrEnum):
    RESIDENT_PERMIT = "resident_permit"  # S3R: on-street resident permit
    PERMIT_HOLDER = "permit_holder"  # other permits and vignettes
    DISABLED = "disabled"
    DISABLED_DROP_OFF = "disabled_drop_off"
    DELIVERY = "delivery"
    TAXI = "taxi"
    EV_CHARGING = "ev_charging"
    SCHOOL_BUS = "school_bus"
    BUS = "bus"
    TOUR_BUS = "tour_bus"
    DAYCARE = "daycare"
    DROP_OFF = "drop_off"
    CAR_SHARING = "car_sharing"
    AUTHORIZED_VEHICLES = "authorized_vehicles"
    CITY_VEHICLES = "city_vehicles"
    POLICE = "police"
    MOTORCYCLE = "motorcycle"
    DIPLOMATIC = "diplomatic"
    HOTEL = "hotel"


class Side(StrEnum):
    BOTH = "both"
    LEFT = "left"
    RIGHT = "right"


class Vehicle(StrEnum):
    TRUCK = "truck"


def fmt_minutes(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


def parse_hhmm(s: str) -> int:
    hours, minutes = s.split(":")
    return int(hours) * 60 + int(minutes)


@dataclass(frozen=True, slots=True)
class Window:
    start: int  # 0..1439
    end: int  # 1..1440; end <= start means the window runs past midnight

    def __post_init__(self) -> None:
        if not (0 <= self.start < MINUTES_PER_DAY and 0 < self.end <= MINUTES_PER_DAY):
            raise ValueError(f"window out of range: {self.start}-{self.end}")

    @property
    def overnight(self) -> bool:
        return self.end <= self.start


ALL_DAY = Window(0, MINUTES_PER_DAY)


@dataclass(frozen=True, slots=True)
class Schedule:
    """Windows on some days. ``days=None`` means every day; no windows means all day."""

    days: frozenset[Day] | None
    windows: tuple[Window, ...]

    def pairs(self) -> set[tuple[str, int, int]]:
        days = ["*"] if self.days is None else [d.code for d in sorted(self.days)]
        windows = self.windows or (ALL_DAY,)
        return {(d, w.start, w.end) for d in days for w in windows}


@dataclass(frozen=True, slots=True)
class MonthDay:
    month: int
    day: int

    def __str__(self) -> str:
        return f"{self.month:02d}-{self.day:02d}"


@dataclass(frozen=True, slots=True)
class Season:
    """Both ends inclusive, as written on the sign; may wrap the new year."""

    start: MonthDay
    end: MonthDay


@dataclass(frozen=True, slots=True)
class Rule:
    action: Action
    schedules: tuple[Schedule, ...] = ()  # empty: at all times
    season: Season | None = None
    school_days: bool = False
    max_minutes: int | None = None
    exempt: frozenset[UserClass] = field(default_factory=frozenset[UserClass])
    reserved_for: frozenset[UserClass] = field(default_factory=frozenset[UserClass])
    permit_zone: str | None = None
    paid: bool = False
    vehicle: Vehicle | None = None
    side: Side | None = None

    @property
    def always(self) -> bool:
        return not self.schedules

    def to_label(self) -> dict[str, Any]:
        """The fixture's label format (defaults omitted)."""
        out: dict[str, Any] = {"action": self.action.value}
        if self.schedules:
            out["schedules"] = [_schedule_label(s) for s in self.schedules]
        if self.season:
            out["season"] = [str(self.season.start), str(self.season.end)]
        if self.school_days:
            out["school_days"] = True
        if self.max_minutes is not None:
            out["max_minutes"] = self.max_minutes
        if self.exempt:
            out["exempt"] = sorted(c.value for c in self.exempt)
        if self.reserved_for:
            out["reserved_for"] = sorted(c.value for c in self.reserved_for)
        if self.permit_zone:
            out["permit_zone"] = self.permit_zone
        if self.paid:
            out["paid"] = True
        if self.vehicle:
            out["vehicle"] = self.vehicle.value
        if self.side:
            out["side"] = self.side.value
        return out


def _schedule_label(s: Schedule) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if s.days is not None:
        out["days"] = [d.code for d in sorted(s.days)]
    if s.windows:
        out["windows"] = [[fmt_minutes(w.start), fmt_minutes(w.end)] for w in s.windows]
    return out


def canonical(label: dict[str, Any] | None) -> Any:
    """A label reduced to a comparable value: schedules become a set of (day, start, end)."""
    if label is None:
        return None
    pairs: set[tuple[str, int, int]] = set()
    for s in label.get("schedules", []):
        days = s.get("days") or ["*"]
        windows = s.get("windows") or [["00:00", "24:00"]]
        pairs |= {(d, parse_hhmm(a), parse_hhmm(b)) for d in days for a, b in windows}
    return (
        label["action"],
        frozenset(pairs),
        tuple(label.get("season") or ()),
        bool(label.get("school_days", False)),
        label.get("max_minutes"),
        frozenset(label.get("exempt", [])),
        frozenset(label.get("reserved_for", [])),
        label.get("permit_zone"),
        bool(label.get("paid", False)),
        label.get("vehicle"),
        label.get("side"),
    )


def rule_from_label(label: dict[str, Any]) -> Rule:
    """The inverse of :meth:`Rule.to_label`, for rules stored as JSON."""
    schedules: list[Schedule] = []
    for s in label.get("schedules", []):
        days = frozenset(Day[d.upper()] for d in s["days"]) if "days" in s else None
        windows = tuple(
            Window(parse_hhmm(a) % MINUTES_PER_DAY, parse_hhmm(b)) for a, b in s.get("windows", [])
        )
        schedules.append(Schedule(days, windows))
    season = None
    if label.get("season"):
        (m1, d1), (m2, d2) = (map(int, x.split("-")) for x in label["season"])
        season = Season(MonthDay(m1, d1), MonthDay(m2, d2))
    return Rule(
        action=Action(label["action"]),
        schedules=tuple(schedules),
        season=season,
        school_days=bool(label.get("school_days", False)),
        max_minutes=label.get("max_minutes"),
        exempt=frozenset(UserClass(c) for c in label.get("exempt", [])),
        reserved_for=frozenset(UserClass(c) for c in label.get("reserved_for", [])),
        permit_zone=label.get("permit_zone"),
        paid=bool(label.get("paid", False)),
        vehicle=Vehicle(label["vehicle"]) if label.get("vehicle") else None,
        side=Side(label["side"]) if label.get("side") else None,
    )
