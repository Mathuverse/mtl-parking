"""Sign parser: worked examples and the labelled sample as a regression test."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from mtl_parking.rules.model import Action, Day, Rule, Schedule, UserClass, Window, canonical
from mtl_parking.rules.parser import Unparsed, parse
from mtl_parking.rules.tokens import normalize, tokenize

LABELS: dict[str, Any] = json.loads(
    (Path(__file__).parent / "fixtures" / "labelled" / "labels.json").read_text("utf-8")
)


def rule(text: str) -> Rule:
    r = parse(text)
    assert isinstance(r, Rule), r
    return r


@pytest.mark.parametrize(
    ("raw", "normal"),
    [
        ("\\\\P 9h-17h", "\\P 9H-17H"),
        ("/P 1er avril", "\\P 1 AVRIL"),
        ("\\P9h30", "\\P 9H30"),
        ("P15MIN", "P 15 MIN"),
        ("excepté (S3R)", "EXCEPTE S3R"),
    ],
)
def test_normalize(raw: str, normal: str) -> None:
    assert normalize(raw) == normal


def test_tokens() -> None:
    assert [t.type for t in tokenize("\\P 9h-23h EXCEPTE S3R")] == [
        "HEAD_P",
        "TIME",
        "DASH",
        "TIME",
        "EXCEPT",
        "CLASS",
    ]


def test_lone_hour_after_p_is_a_duration() -> None:
    r = rule("P 2h 8h - 22h")
    assert r.max_minutes == 120
    assert r.schedules == (Schedule(None, (Window(480, 1320),)),)


def test_overnight_window() -> None:
    w = rule("\\P 22h-6h").schedules[0].windows[0]
    assert (w.start, w.end, w.overnight) == (1320, 360, True)


def test_span_across_days() -> None:
    r = rule("\\P 19h DIMANCHE A 19h MERCREDI")
    pairs = {p for s in r.schedules for p in s.pairs()}
    assert pairs == {("sun", 1140, 1440), ("mon", 0, 1440), ("tue", 0, 1440), ("wed", 0, 1140)}


def test_exemption_and_reservation() -> None:
    assert rule("\\P 9h-23h EXCEPTE S3R").exempt == {UserClass.RESIDENT_PERMIT}
    r = rule("\\A EN TOUT TEMPS")
    assert (r.action, r.schedules) == (Action.NO_STOPPING, ())


def test_two_schedules_keep_their_days() -> None:
    r = rule("P 60 min 09h-18h LUN. MAR. MER. SAM. 09h-21h JEU. VEN.")
    assert r.schedules == (
        Schedule(frozenset({Day.MON, Day.TUE, Day.WED, Day.SAT}), (Window(540, 1080),)),
        Schedule(frozenset({Day.THU, Day.FRI}), (Window(540, 1260),)),
    )


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("\\P ENTRETIEN 07h-19h", "unknown words"),
        ("\\P EXCEPTE 09h-12h MERCREDI", "conflict: EXCEPTE/RESERVE without a user class"),
        ("\\P EN TOUT TEMPS 9h-17h", "conflict: EN TOUT TEMPS with hours"),
        ("\\P 9h-9h", "conflict: empty window"),
        ("\\P 9h-17h LUN 31 AVRIL AU 1 DEC", "conflict: impossible date"),
        ("", "empty"),
    ],
)
def test_refusals(text: str, reason: str) -> None:
    r = parse(text)
    assert isinstance(r, Unparsed)
    assert r.reason == reason


@pytest.mark.parametrize("text", sorted(LABELS))
def test_dev_labels(text: str) -> None:
    """The 152 texts of the dev sample. The parser was written against them: a regression test,
    not a measure of precision (see docs/parser-report.md for the held-out numbers)."""
    r = parse(text)
    want = LABELS[text]
    if want is None:
        assert isinstance(r, Unparsed)
    else:
        assert isinstance(r, Rule), r
        assert canonical(r.to_label()) == canonical(want)
