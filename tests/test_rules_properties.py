"""Property tests on the time logic of the sign parser."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from mtl_parking.rules.model import MINUTES_PER_DAY, Day, Rule, Window
from mtl_parking.rules.parser import LAST_DAY, Unparsed, parse
from mtl_parking.rules.tokens import DAYS, MONTHS, normalize, tokenize

WEEK = 7 * MINUTES_PER_DAY
DAY_NAMES = {d: sorted(n for n, v in DAYS.items() if v == d) for d in Day}
MONTH_NAMES = {m: sorted(n for n, v in MONTHS.items() if v == m) for m in range(1, 13)}


def _quarter_hour(h: int, q: int) -> int:
    return h * 60 + q * 15


minutes: st.SearchStrategy[int] = st.builds(_quarter_hour, st.integers(0, 23), st.integers(0, 3))
separators = st.sampled_from(["-", " - ", " A ", " à ", " @ "])


@st.composite
def written_time(draw: st.DrawFn, m: int, *, bare_ok: bool = False) -> str:
    """One of the ways the city writes a time of day."""
    h, mm = divmod(m, 60)
    forms = [f"{h}h{mm:02d}", f"{h:02d}h{mm:02d}", f"{h}H{mm:02d}"]
    if mm == 0:
        forms += [f"{h}h", f"{h:02d}h"] + ([str(h)] if bare_ok else [])
    return draw(st.sampled_from(forms))


def day_name(d: Day) -> st.SearchStrategy[str]:
    return st.sampled_from(DAY_NAMES[d])


def week_minutes(r: Rule) -> set[int]:
    """Minutes of the week (Monday 00:00 = 0) the rule's schedules cover."""
    out: set[int] = set()
    for s in r.schedules:
        days = list(Day) if s.days is None else sorted(s.days)
        for d in days:
            for w in s.windows or (Window(0, MINUTES_PER_DAY),):
                base = d * MINUTES_PER_DAY
                end = w.end if w.end > w.start else w.end + MINUTES_PER_DAY
                out |= {(base + m) % WEEK for m in range(w.start, end)}
    return out


@given(st.text(alphabet="\\/PAEXCPTÉéàLUNDIMARSV 0123456789hH-.()'@,#ER", max_size=40))
def test_normalize_is_idempotent(text: str) -> None:
    once = normalize(text)
    assert normalize(once) == once


@given(st.text(max_size=60))
def test_parse_never_raises(text: str) -> None:
    tokenize(text)
    assert isinstance(parse(text), Rule | Unparsed)


@given(st.data(), minutes, minutes, separators)
def test_window_round_trip(data: st.DataObject, a: int, b: int, sep: str) -> None:
    text = f"\\P {data.draw(written_time(a, bare_ok=True))}{sep}{data.draw(written_time(b))}"
    r = parse(text)
    if a == b:
        assert isinstance(r, Unparsed)
        return
    assert isinstance(r, Rule), (text, r)
    (sched,) = r.schedules
    assert sched.days is None
    assert sched.windows == (Window(a, b or MINUTES_PER_DAY),)
    assert sched.windows[0].overnight == (b != 0 and b < a)


@given(st.data(), st.sampled_from(list(Day)), st.sampled_from(list(Day)), separators)
def test_day_range_wraps_the_week(data: st.DataObject, d1: Day, d2: Day, sep: str) -> None:
    if d1 == d2:
        return
    text = f"\\P 9h-17h {data.draw(day_name(d1))}{sep}{data.draw(day_name(d2))}"
    r = parse(text)
    assert isinstance(r, Rule), (text, r)
    (sched,) = r.schedules
    assert sched.days is not None
    assert len(sched.days) == (d2 - d1) % 7 + 1
    assert sched.days == {Day((d1 + i) % 7) for i in range((d2 - d1) % 7 + 1)}


@given(st.data(), st.sampled_from(list(Day)), minutes, st.sampled_from(list(Day)), minutes)
def test_span_covers_exactly_its_minutes(
    data: st.DataObject, d1: Day, t1: int, d2: Day, t2: int
) -> None:
    """``\\P 19H DIMANCHE A 7H LUNDI``: every minute from the first moment up to the second."""
    first = f"{data.draw(written_time(t1))} {data.draw(day_name(d1))}"
    second = f"{data.draw(written_time(t2))} {data.draw(day_name(d2))}"
    text = f"\\P {first} A {second}"
    r = parse(text)
    assert isinstance(r, Rule), (text, r)
    start, end = d1 * MINUTES_PER_DAY + t1, d2 * MINUTES_PER_DAY + t2
    length = (end - start) % WEEK or WEEK
    assert week_minutes(r) == {(start + i) % WEEK for i in range(length)}


@given(
    st.data(),
    st.integers(1, 12),
    st.integers(1, 31),
    st.integers(1, 12),
    st.integers(1, 31),
)
def test_season_dates(data: st.DataObject, m1: int, d1: int, m2: int, d2: int) -> None:
    n1, n2 = (
        data.draw(st.sampled_from(MONTH_NAMES[m1])),
        data.draw(st.sampled_from(MONTH_NAMES[m2])),
    )
    r = parse(f"\\P 9h-17h LUN {d1} {n1} AU {d2} {n2}")
    if d1 > LAST_DAY[m1] or d2 > LAST_DAY[m2]:
        assert isinstance(r, Unparsed)
        return
    assert isinstance(r, Rule)
    assert r.season is not None
    assert (r.season.start.month, r.season.start.day) == (m1, d1)
    assert (r.season.end.month, r.season.end.day) == (m2, d2)
