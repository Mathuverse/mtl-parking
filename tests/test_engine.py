"""Evaluation engine: calendar, seasons, DST, look-ahead."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from mtl_parking.engine.calendar import easter, holidays, is_school_day
from mtl_parking.engine.evaluate import (
    TZ,
    Driver,
    SignRule,
    Status,
    Stretch,
    allowed_for,
    evaluate,
    in_season,
)
from mtl_parking.rules.model import MonthDay, Rule, Season, UserClass
from mtl_parking.rules.parser import parse


def stretch(*texts: str) -> Stretch:
    signs: list[SignRule] = []
    for i, t in enumerate(texts):
        r = parse(t)
        signs.append(SignRule(i, t, r if isinstance(r, Rule) else None))
    return Stretch(1, tuple(signs))


def at(y: int, mo: int, d: int, h: int = 0, mi: int = 0) -> datetime:
    return datetime(y, mo, d, h, mi, tzinfo=TZ)


def hours_between(a: datetime, b: datetime) -> float:
    """Real elapsed hours (same-tzinfo subtraction in Python is wall-clock)."""
    return (b.astimezone(UTC) - a.astimezone(UTC)).total_seconds() / 3600


# --- calendar ---


@pytest.mark.parametrize(
    ("year", "sunday"),
    [
        (2024, date(2024, 3, 31)),
        (2025, date(2025, 4, 20)),
        (2026, date(2026, 4, 5)),
        (2027, date(2027, 3, 28)),
    ],
)
def test_easter(year: int, sunday: date) -> None:
    assert easter(year) == sunday


def test_quebec_holidays_2026() -> None:
    h = holidays(2026)
    assert date(2026, 4, 3) in h  # Good Friday
    assert date(2026, 4, 6) in h  # Easter Monday
    assert h[date(2026, 5, 18)] == "Journée nationale des patriotes"
    assert date(2026, 9, 7) in h  # Labour Day
    assert date(2026, 10, 12) in h  # Thanksgiving
    assert len(h) == 9


def test_patriots_day_when_may_25_is_a_monday() -> None:
    assert date(2020, 5, 18) in holidays(2020)  # May 25, 2020 was a Monday


def test_school_days() -> None:
    assert is_school_day(date(2026, 10, 14))  # a Wednesday in October
    assert not is_school_day(date(2026, 10, 12))  # Thanksgiving
    assert not is_school_day(date(2026, 7, 15))  # summer
    assert not is_school_day(date(2026, 12, 28))  # winter break
    assert not is_school_day(date(2026, 3, 4))  # spring break (week of March 2)
    assert not is_school_day(date(2026, 10, 17))  # Saturday


# --- seasons ---


def test_season_inclusive_and_wrapping() -> None:
    cleaning = Season(MonthDay(4, 1), MonthDay(12, 1))
    assert in_season(cleaning, date(2026, 4, 1))
    assert in_season(cleaning, date(2026, 12, 1))
    assert not in_season(cleaning, date(2026, 12, 2))
    school = Season(MonthDay(9, 1), MonthDay(6, 30))
    assert in_season(school, date(2027, 1, 15))
    assert not in_season(school, date(2026, 7, 1))
    assert in_season(Season(MonthDay(2, 29), MonthDay(2, 29)), date(2028, 2, 29))


def test_street_cleaning_only_in_season() -> None:
    s = stretch("\\P 8h30-11h30 LUNDI 1 AVRIL AU 1 DEC")
    assert evaluate(s, at(2026, 11, 30, 9)).status is Status.NO_PARKING  # Monday in season
    assert evaluate(s, at(2026, 12, 7, 9)).status is Status.ALLOWED  # Monday after Dec 1
    v = evaluate(s, at(2026, 11, 30, 7))
    assert v.status is Status.ALLOWED
    assert v.until == at(2026, 11, 30, 8, 30)
    assert v.next_status is Status.NO_PARKING


# --- verdicts ---


def test_exemption_needs_the_right_driver() -> None:
    s = stretch("\\P 9h-23h EXCEPTE S3R")
    moment = at(2026, 10, 14, 12)
    assert evaluate(s, moment).status is Status.NO_PARKING
    resident = Driver(classes=frozenset({UserClass.RESIDENT_PERMIT}))
    assert evaluate(s, moment, resident).status is Status.ALLOWED


def test_most_restrictive_sign_wins_and_limits_combine() -> None:
    s = stretch("P 2h 8h - 22h", "\\A 15h-18h LUN A VEN")
    assert evaluate(s, at(2026, 10, 14, 16)).status is Status.NO_STOPPING
    v = evaluate(s, at(2026, 10, 14, 10))
    assert v.key == (Status.LIMITED, 120)
    assert v.until == at(2026, 10, 14, 15)
    assert allowed_for(v, at(2026, 10, 14, 10)) == timedelta(hours=2)


def test_unreadable_sign_makes_the_answer_unknown_unless_something_forbids() -> None:
    s = stretch("\\P ENTRETIEN (ORANGE) 07h-19h ou 19h-07h (flexible)")
    assert evaluate(s, at(2026, 10, 14, 12)).status is Status.UNKNOWN
    s2 = stretch("\\P ENTRETIEN (ORANGE) 07h-19h ou 19h-07h (flexible)", "\\A EN TOUT TEMPS")
    assert evaluate(s2, at(2026, 10, 14, 12)).status is Status.NO_STOPPING


def test_no_signs() -> None:
    v = evaluate(Stretch(1), at(2026, 10, 14, 12))
    assert (v.status, v.until) == (Status.NO_SIGNS, None)


def test_school_day_rule_off_on_holidays() -> None:
    s = stretch("\\P 8h-16h JOURS D'ECOLE")
    assert evaluate(s, at(2026, 10, 14, 9)).status is Status.NO_PARKING
    v = evaluate(s, at(2026, 10, 12, 9))  # Thanksgiving Monday
    assert v.status is Status.ALLOWED
    assert evaluate(s, at(2026, 10, 14, 9)).notes == ("school days are approximated",)


def test_requires_aware_moment() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        evaluate(Stretch(1), datetime(2026, 1, 1))  # noqa: DTZ001


# --- DST (America/Toronto: 2026-03-08 02:00 -> 03:00, 2026-11-01 02:00 -> 01:00) ---


def test_overnight_window_spring_forward_is_an_hour_shorter() -> None:
    s = stretch("\\P 22h-6h")
    start = at(2026, 3, 7, 22)
    v = evaluate(s, start)
    assert v.status is Status.NO_PARKING
    assert v.until == at(2026, 3, 8, 6)
    assert v.until is not None
    assert hours_between(start, v.until) == 7  # 8 wall-clock hours, 7 real ones


def test_overnight_window_fall_back_is_an_hour_longer() -> None:
    s = stretch("\\P 22h-6h")
    start = at(2026, 10, 31, 22)
    v = evaluate(s, start)
    assert v.until is not None
    assert hours_between(start, v.until) == 9


def test_allowed_for_across_spring_forward() -> None:
    s = stretch("\\P 8h-10h")
    start = at(2026, 3, 8, 0)  # midnight; 02:00 does not exist that night
    v = evaluate(s, start)
    assert v.status is Status.ALLOWED
    assert allowed_for(v, start) == timedelta(hours=7)


def test_window_edge_inside_the_skipped_hour() -> None:
    s = stretch("\\P 2h30-5h")
    start = at(2026, 3, 8, 1)
    v = evaluate(s, start)
    # 02:30 does not exist; the rule starts when the clock reads 03:00 (07:00 UTC)
    assert v.until is not None
    assert v.until.astimezone(TZ).hour == 3
    assert evaluate(s, at(2026, 3, 8, 4)).status is Status.NO_PARKING


def test_ambiguous_hour_on_fall_back() -> None:
    s = stretch("\\P 1h-2h")
    first = datetime(2026, 11, 1, 1, 30, tzinfo=TZ, fold=0)
    second = datetime(2026, 11, 1, 1, 30, tzinfo=TZ, fold=1)
    assert evaluate(s, first).status is Status.NO_PARKING
    assert evaluate(s, second).status is Status.NO_PARKING
    assert hours_between(first, second) == 1
