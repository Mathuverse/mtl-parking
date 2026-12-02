"""The look-ahead agrees with a brute-force scan, minute by minute."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from hypothesis import given, settings
from hypothesis import strategies as st

from mtl_parking.engine.evaluate import ANYONE, TZ, SignRule, Stretch, evaluate, snapshot
from mtl_parking.rules.model import Action, Day, Rule, Schedule, Window


def _window(a: int, b: int) -> Window:
    return Window(a * 30, b * 30 or 1440)


def _schedule(days: set[Day], ws: list[Window]) -> Schedule:
    return Schedule(frozenset(days) if days else None, tuple(ws))


def _rule(action: Action, sch: list[Schedule], limit: int | None) -> Rule:
    return Rule(
        action=action,
        schedules=tuple(sch),
        max_minutes=limit if action is Action.PARKING else None,
    )


def _moment(base: datetime, minutes: int) -> datetime:
    return base + timedelta(minutes=minutes)


windows = st.builds(_window, st.integers(0, 47), st.integers(0, 47)).filter(
    lambda w: w.start != w.end % 1440
)
schedules = st.builds(
    _schedule,
    st.sets(st.sampled_from(list(Day)), max_size=3),
    st.lists(windows, min_size=1, max_size=2),
)
rules = st.builds(
    _rule,
    st.sampled_from([Action.NO_PARKING, Action.NO_STOPPING, Action.PARKING]),
    st.lists(schedules, min_size=1, max_size=2),
    st.sampled_from([None, 60, 120]),
)
# moments around both 2026 DST changes and an ordinary week
moments = st.builds(
    _moment,
    st.sampled_from(
        [
            datetime(2026, 3, 7, 5, tzinfo=UTC),
            datetime(2026, 10, 31, 4, tzinfo=UTC),
            datetime(2026, 6, 10, 4, tzinfo=UTC),
        ]
    ),
    st.integers(0, 2 * 24 * 60),
)


@settings(max_examples=150, deadline=None)
@given(st.lists(rules, min_size=1, max_size=3), moments)
def test_until_is_the_first_change(rs: list[Rule], moment: datetime) -> None:
    s = Stretch(1, tuple(SignRule(i, "", r) for i, r in enumerate(rs)))
    v = evaluate(s, moment, horizon_days=3)
    t = moment
    end = v.until if v.until is not None else moment + timedelta(days=2)
    while t + timedelta(minutes=1) < end:
        t += timedelta(minutes=1)
        assert snapshot(s, t.astimezone(TZ), ANYONE).key == v.key, t
    if v.until is not None:
        assert snapshot(s, v.until, ANYONE).key != v.key
