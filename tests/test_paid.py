"""When a paid space is paid or banned: the pure part of the paid layer."""

from __future__ import annotations

from datetime import datetime, time

import pytest

from mtl_parking.engine.evaluate import TZ
from mtl_parking.web.paid import END_OF_DAY, Period, Regulation, place_feature

WEEKDAYS = frozenset(range(5))


def at(s: str) -> datetime:
    return datetime.fromisoformat(s).replace(tzinfo=TZ)


def reg(typ: str, *periods: Period, season: tuple[str, str] = ("0101", "3112")) -> Regulation:
    return Regulation(f"X-{typ}", typ, f"text {typ}", season, 2, periods)


@pytest.mark.parametrize(
    ("when", "expected"),
    [
        ("2026-12-08T08:59", False),  # Tuesday, before
        ("2026-12-08T09:00", True),
        ("2026-12-08T20:59", True),
        ("2026-12-08T21:00", False),  # end is exclusive
        ("2026-12-12T10:00", False),  # Saturday
    ],
)
def test_day_period(when: str, expected: bool) -> None:
    assert Period(WEEKDAYS, time(9), time(21)).covers(at(when)) is expected


def test_overnight_period_runs_into_the_next_morning() -> None:
    p = Period(WEEKDAYS, time(17), time(6))  # "17 h - 6 h LUN - VEN"
    assert p.covers(at("2026-12-11T23:00"))  # Friday night
    assert p.covers(at("2026-12-12T05:59"))  # Saturday morning, after Friday
    assert not p.covers(at("2026-12-12T06:00"))
    assert not p.covers(at("2026-12-13T05:00"))  # Sunday morning: Saturday is not listed
    assert not p.covers(at("2026-12-08T12:00"))


def test_midnight_written_as_23_59_59_covers_the_last_minute() -> None:
    p = Period(frozenset(range(7)), time(0), END_OF_DAY)
    assert p.covers(at("2026-12-08T23:59:30"))
    assert p.as_json() == {"days": [0, 1, 2, 3, 4, 5, 6], "start": "00:00", "end": "24:00"}


@pytest.mark.parametrize(
    ("season", "when", "expected"),
    [
        (("0104", "0112"), "2026-12-01T10:00", True),  # last day, inclusive
        (("0104", "0112"), "2026-12-02T10:00", False),
        (("0104", "0112"), "2026-04-01T10:00", True),
        (("0104", "0112"), "2026-03-31T10:00", False),
        (("1511", "3103"), "2026-01-10T10:00", True),  # winter season across New Year
        (("1511", "3103"), "2026-07-10T10:00", False),
    ],
)
def test_season(season: tuple[str, str], when: str, expected: bool) -> None:
    assert reg("I", season=season).in_season(at(when)) is expected


def test_feature_paid_and_banned() -> None:
    hours = reg("U", Period(WEEKDAYS, time(9), time(21)))
    ban = Regulation("SI-1", "I", "7 h - 8 h MAR", ("0104", "0112"), None,
                     (Period(frozenset({1}), time(7), time(8)),))  # fmt: skip
    other = reg("Q", Period(WEEKDAYS, time(9), time(18)))
    z = reg("Z")
    regs = {r.code: r for r in (hours, ban, other, z)}
    row = ("P1", -73.5, 45.5, "Rue X", "S", False, 425, None, ["SI-1", "X-Q", "X-U", "X-Z", "gone"])

    june_tue_730 = place_feature(row, regs, at("2026-06-02T07:30"))["properties"]
    assert june_tue_730["paid_now"] is False and june_tue_730["banned_now"] == "SI-1"
    assert [b["code"] for b in june_tue_730["bans"]] == ["SI-1"]
    assert june_tue_730["other"] == ["text Q"]  # Z is not listed, unknown codes are skipped

    june_tue_10 = place_feature(row, regs, at("2026-06-02T10:00"))["properties"]
    assert june_tue_10["paid_now"] is True and june_tue_10["banned_now"] is None
    assert june_tue_10["max_hours"] == 2 and june_tue_10["rate_cents"] == 425

    december = place_feature(row, regs, at("2026-12-08T07:30"))["properties"]
    assert december["bans"] == [] and december["banned_now"] is None  # out of season
