"""Dates the rules depend on: Québec statutory holidays and an approximate school calendar.

Parking signs in Montréal apply on holidays too unless they say otherwise, so holidays only
matter here through school days (``JOURS D'ECOLE``). No school calendar is published as open data,
so school days are approximated; every verdict that leans on them says so.
"""

from __future__ import annotations

from datetime import date, timedelta
from functools import cache


def easter(year: int) -> date:
    """Gregorian Easter Sunday (anonymous Gregorian algorithm)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    el = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * el) // 451
    month, day = divmod(h + el - 7 * m + 114, 31)
    return date(year, month, day + 1)


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


@cache
def holidays(year: int) -> dict[date, str]:
    """Québec statutory holidays (Loi sur les normes du travail), both Easter days included."""
    e = easter(year)
    may25 = date(year, 5, 25)
    patriots = may25 - timedelta(days=(may25.weekday() - 0) % 7 or 7)  # Monday before May 25
    return {
        date(year, 1, 1): "Jour de l'An",
        e - timedelta(days=2): "Vendredi saint",
        e + timedelta(days=1): "Lundi de Pâques",
        patriots: "Journée nationale des patriotes",
        date(year, 6, 24): "Fête nationale",
        date(year, 7, 1): "Fête du Canada",
        _nth_weekday(year, 9, 0, 1): "Fête du Travail",
        _nth_weekday(year, 10, 0, 2): "Action de grâce",
        date(year, 12, 25): "Noël",
    }


def is_holiday(d: date) -> bool:
    return d in holidays(d.year)


def is_school_day(d: date) -> bool:
    """Approximation of a Montréal school day.

    Monday to Friday from the last week of August to June 23, except statutory holidays, the
    winter break (December 22 to January 5) and the spring break (the week starting on the first
    Monday of March). Real calendars differ by a few days between school service centres.
    """
    if d.weekday() >= 5 or is_holiday(d):
        return False
    md = (d.month, d.day)
    if (6, 23) < md < (8, 27):
        return False
    if md >= (12, 22) or md <= (1, 5):
        return False
    spring = _nth_weekday(d.year, 3, 0, 1)
    return not spring <= d < spring + timedelta(days=5)
