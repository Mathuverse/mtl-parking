"""The API's pure parts: time and box parsing, answers, the .ics reminder."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException
from hypothesis import given
from hypothesis import strategies as st

from mtl_parking.engine.evaluate import ANYONE, TZ, SignRule, Stretch
from mtl_parking.rules.model import Rule
from mtl_parking.rules.parser import parse
from mtl_parking.web.answers import compass, minutes, rules_key, stays_allowed
from mtl_parking.web.app import parse_at, parse_bbox
from mtl_parking.web.ics import move_by_event

NOW = datetime(2026, 12, 2, 10, 0, tzinfo=TZ)


def _stretch(*texts: str) -> Stretch:
    rules: list[SignRule] = []
    for i, t in enumerate(texts):
        r = parse(t)
        assert isinstance(r, Rule), t
        rules.append(SignRule(i, t, r))
    return Stretch(1, tuple(rules))


def test_naive_time_is_read_as_montreal_time() -> None:
    t = parse_at("2026-07-01T08:30", NOW)
    assert t.utcoffset() == timedelta(hours=-4)
    assert (t.hour, t.minute) == (8, 30)


def test_time_with_offset_is_converted() -> None:
    t = parse_at("2026-12-02T15:00:00Z", NOW)
    assert (t.hour, t.tzinfo) == (10, TZ)


@pytest.mark.parametrize("bad", ["tomorrow", "2026-13-01T00:00", "2030-01-01T00:00"])
def test_bad_times_are_refused(bad: str) -> None:
    with pytest.raises(HTTPException) as e:
        parse_at(bad, NOW)
    assert e.value.status_code == 422


def test_no_time_means_now() -> None:
    assert parse_at(None, NOW) == NOW


@pytest.mark.parametrize(
    ("bbox", "code"),
    [
        ("a,b,c,d", 422),
        ("-73.58,45.52,-73.59,45.53", 422),  # west > east
        ("-70,45.52,-69.99,45.53", 422),  # not Montréal
        ("-73.7,45.4,-73.5,45.6", 413),  # too large
    ],
)
def test_bad_boxes_are_refused(bbox: str, code: int) -> None:
    with pytest.raises(HTTPException) as e:
        parse_bbox(bbox)
    assert e.value.status_code == code


def test_compass_points() -> None:
    assert compass(0.0) == "n"
    assert compass(math.pi / 2) == "e"
    assert compass(math.pi * 1.25) == "sw"
    assert compass(2 * math.pi - 0.1) == "n"
    assert compass(None) is None


def test_minutes() -> None:
    assert minutes(None) is None
    assert minutes(timedelta.max) == -1
    assert minutes(timedelta(hours=2, seconds=59)) == 120


def test_same_rules_share_a_key_whatever_the_sign_ids() -> None:
    a = _stretch("\\P 8h-9h MAR", "P 2h 9h-17h")
    b = Stretch(2, tuple(SignRule(s.sign_id + 100, s.text, s.rule) for s in reversed(a.signs)))
    assert rules_key(a) == rules_key(b)
    assert rules_key(a) != rules_key(_stretch("\\P 8h-9h MAR"))


def test_stays_allowed_needs_the_whole_span() -> None:
    s = _stretch("\\P 13h-14h MERCREDI")  # Wed 2026-12-02, 10:00: allowed for 3 h
    assert stays_allowed(s, NOW, ANYONE, timedelta(hours=2)) == 180
    assert stays_allowed(s, NOW, ANYONE, timedelta(hours=4)) is None
    assert stays_allowed(_stretch("\\P EN TOUT TEMPS"), NOW, ANYONE, timedelta(hours=1)) is None
    assert stays_allowed(Stretch(3), NOW, ANYONE, timedelta(hours=1)) is None  # no signs


def test_time_limit_caps_the_stay() -> None:
    s = _stretch("P 1h 9h-17h")
    assert stays_allowed(s, NOW, ANYONE, timedelta(minutes=30)) == 60
    assert stays_allowed(s, NOW, ANYONE, timedelta(hours=2)) is None


def test_ics_event() -> None:
    move_by = datetime(2026, 12, 8, 8, 0, tzinfo=TZ)  # 13:00 UTC
    body = move_by_event(
        move_by, "Déplacer la voiture", "Rue Saint-Denis, côté est; avant 8h", "Rue Saint-Denis",
        now=datetime(2026, 12, 2, 15, 0, tzinfo=UTC), uid="x",
    )  # fmt: skip
    lines = body.split("\r\n")
    assert lines[0] == "BEGIN:VCALENDAR" and lines[-2] == "END:VCALENDAR" and lines[-1] == ""
    assert "DTSTART:20261208T130000Z" in lines
    assert "DTEND:20261208T131500Z" in lines
    assert "TRIGGER:-PT30M" in lines
    assert "DESCRIPTION:Rue Saint-Denis\\, côté est\\; avant 8h" in lines
    assert "UID:x@mtl-parking" in lines


@given(st.text(min_size=0, max_size=400))
def test_ics_lines_stay_within_75_octets(text: str) -> None:
    body = move_by_event(
        NOW + timedelta(hours=1), text, text, text, now=NOW, uid="u"
    )  # any text, any length
    for line in body.split("\r\n"):
        assert len(line.encode()) <= 75
    unfolded = body.replace("\r\n ", "")
    assert "\r" not in unfolded.replace("\r\n", "")


def test_ics_needs_aware_times() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        move_by_event(datetime(2026, 1, 1), "a", "b", "c", now=NOW)  # noqa: DTZ001
