"""Sign text -> :class:`Rule`, or the reason it could not be read.

Three stages, each small enough to test on its own:

1. ``tokens.tokenize``: vocabulary (hand-written tokenizer);
2. ``sign.lark``: structure (Lark, Earley parser over those tokens);
3. ``_assemble``: meaning (group windows with their days, attach exemptions, check conflicts).

Parsing is pure and cached: the 118,971 live signs use about 1,400 distinct texts.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import cache
from importlib.resources import files
from typing import Any, cast

from lark import Lark, Token, Tree
from lark.exceptions import LarkError
from lark.lexer import Lexer

from mtl_parking.rules.model import (
    ALL_DAY,
    MINUTES_PER_DAY,
    Action,
    Day,
    MonthDay,
    Rule,
    Schedule,
    Season,
    Side,
    UserClass,
    Vehicle,
    Window,
)
from mtl_parking.rules.tokens import Tok, tokenize

LAST_DAY = {1: 31, 2: 29, 3: 31, 4: 30, 5: 31, 6: 30, 7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31}
HEADS = {
    "no_parking": Action.NO_PARKING,
    "no_stopping": Action.NO_STOPPING,
    "permission": Action.PARKING,
    "paid": Action.PARKING,
    "modifier": Action.MODIFIER,
}


@dataclass(frozen=True, slots=True)
class Unparsed:
    reason: str  # short and groupable: "unknown words", "grammar", "conflict: ..."
    detail: str = ""


class SignError(Exception):
    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


class _TokLexer(Lexer):
    """Feeds pre-made tokens to Lark. The token text is the index into the token list."""

    def __init__(self, lexer_conf: Any) -> None:
        pass

    def lex(self, data: list[Tok]) -> Iterator[Token]:  # type: ignore[override]  # interface 0
        for i, t in enumerate(data):
            yield Token(t.type, str(i))


@cache
def _lark() -> Lark:
    grammar = (files("mtl_parking.rules") / "sign.lark").read_text("utf-8")
    return Lark(grammar, parser="earley", lexer=_TokLexer, ambiguity="resolve")


def parse(text: str) -> Rule | Unparsed:
    return _parse_cached(text)


@cache
def _parse_cached(text: str) -> Rule | Unparsed:
    toks = tokenize(text)
    unknown = [t.text for t in toks if t.type == "UNKNOWN"]
    if unknown:
        return Unparsed("unknown words", " ".join(unknown))
    if not toks:
        return Unparsed("empty")
    try:
        tree = _lark().parse(toks)  # type: ignore[arg-type]  # the custom lexer takes a list
    except LarkError as exc:
        return Unparsed("grammar", type(exc).__name__)
    try:
        return _assemble(tree, toks)
    except SignError as exc:
        return Unparsed(exc.reason, exc.detail)


# --- assembly ---------------------------------------------------------------------------------


def _tok(node: Token, toks: list[Tok]) -> Tok:
    return toks[int(node)]


def _window(start: int, end: int) -> Window:
    if start == end:  # 9H-9H, and 0H-0H too: a window of nothing or of everything, unclear
        raise SignError("conflict: empty window", f"{start}-{end}")
    start = 0 if start == MINUTES_PER_DAY else start
    end = MINUTES_PER_DAY if end == 0 else end
    if start == end:
        raise SignError("conflict: empty window", f"{start}-{end}")
    return Window(start, end)


def _day_range(a: Day, b: Day) -> list[Day]:
    days = [a]
    while days[-1] != b:
        days.append(Day((days[-1] + 1) % 7))
    return days


def _span(d1: Day, t1: int, d2: Day, t2: int) -> list[tuple[Day, Window]]:
    """``19H DIMANCHE A 19H MERCREDI`` as per-day windows."""
    if d1 == d2 and t1 < t2:
        return [(d1, _window(t1, t2))]
    out: list[tuple[Day, Window]] = []
    if t1 < MINUTES_PER_DAY:
        out.append((d1, Window(t1, MINUTES_PER_DAY)))
    d = Day((d1 + 1) % 7)
    while d != d2:  # the days strictly between; all six others when d1 == d2
        out.append((d, ALL_DAY))
        d = Day((d + 1) % 7)
    if t2 > 0:
        out.append((d2, Window(0, t2)))
    return out


@dataclass(slots=True)
class _Group:
    windows: list[Window] = field(default_factory=list[Window])
    days: list[Day] = field(default_factory=list[Day])


@dataclass(slots=True)
class _Acc:
    action: Action
    groups: list[_Group] = field(default_factory=list[_Group])
    explicit: list[tuple[Day, Window]] = field(default_factory=list[tuple[Day, Window]])
    last: str = ""  # "W" or "D": the kind of the previous schedule item
    season: Season | None = None
    always: bool = False
    school: bool = False
    paid: bool = False
    max_minutes: int | None = None
    mode: str | None = None  # "exempt" / "reserved" after EXCEPTE / RESERVE
    exempt: set[UserClass] = field(default_factory=set[UserClass])
    reserved: set[UserClass] = field(default_factory=set[UserClass])
    pending: list[UserClass] = field(default_factory=list[UserClass])  # classes since the marker
    zone: str | None = None
    side: Side | None = None
    vehicle: Vehicle | None = None

    def no_scoped_exemption(self) -> None:
        """On a plate, hours after ``EXCEPTE <class>`` would scope the exemption (``EXCEPTE
        LIVRAISON 7h-11h``), which the model cannot express: refuse rather than widen it."""
        if self.action is Action.MODIFIER and self.mode == "exempt":
            raise SignError("conflict: hours after EXCEPTE on a sub-plate")

    def add_window(self, w: Window) -> None:
        self.no_scoped_exemption()
        g = self.groups[-1] if self.groups else None
        if g is None or (g.windows and g.days):
            self.groups.append(_Group(windows=[w]))
        else:
            g.windows.append(w)  # same run of windows, or days written before the hours
        self.last = "W"

    def add_days(self, days: list[Day]) -> None:
        self.no_scoped_exemption()
        g = self.groups[-1] if self.groups else None
        if g is None or (g.days and self.last != "D"):
            self.groups.append(_Group(days=list(days)))
        else:
            g.days.extend(days)
        self.last = "D"

    def add_class(self, c: UserClass) -> None:
        if self.mode is None:
            if self.action in (Action.NO_PARKING, Action.NO_STOPPING):
                raise SignError("conflict: user class without EXCEPTE/RESERVE", c.value)
            self.mode = "reserved"
        (self.exempt if self.mode == "exempt" else self.reserved).add(c)
        self.pending.append(c)

    def open_marker(self) -> None:
        """Before a new EXCEPTE / RESERVE, and at the end: the previous one must name someone."""
        if self.mode is not None and not self.pending:
            raise SignError("conflict: EXCEPTE/RESERVE without a user class")

    def only(self) -> None:
        """``... SEULEMENT``: the classes just named are the only ones allowed."""
        if not self.pending:
            raise SignError("conflict: SEULEMENT without a user class")
        for c in self.pending:
            self.exempt.discard(c)
            self.reserved.add(c)


def _assemble(tree: Tree[Token], toks: list[Tok]) -> Rule:
    head = cast("Tree[Token]", tree.children[0])
    acc = _Acc(action=HEADS[str(head.data)])
    for node in head.children:
        if isinstance(node, Token):
            _token(acc, _tok(node, toks))
        else:
            _subtree(acc, node, toks)
    return _rule(acc)


def _token(acc: _Acc, t: Tok) -> None:  # noqa: PLR0912 - one branch per token type
    match t.type:
        case "HEAD_P" | "HEAD_A" | "P" | "PANONCEAU" | "AND" | "DASH" | "INFO":
            pass
        case "PAID":
            acc.paid = True
        case "DURATION":
            if acc.max_minutes is not None:
                raise SignError("conflict: two durations")
            acc.max_minutes = int(t.value)
        case "DAY":
            acc.add_days([cast("Day", t.value)])
        case "ALWAYS":
            acc.always = True
        case "EXCEPT":
            acc.open_marker()
            acc.mode, acc.pending = "exempt", []
        case "RESERVE":
            acc.open_marker()
            acc.mode, acc.pending = "reserved", []
        case "SEULEMENT":
            acc.only()
        case "CLASS":
            acc.add_class(cast("UserClass", t.value))
        case "ZONE":
            acc.zone = str(t.value)
        case "SIDE":
            acc.side = cast("Side", t.value)
        case "VEHICLE":
            acc.vehicle = cast("Vehicle", t.value)
        case "SCHOOL":
            acc.school = True
        case _:
            raise SignError("grammar", f"unexpected {t.type}")


def _subtree(acc: _Acc, node: Tree[Token], toks: list[Tok]) -> None:
    parts = [_tok(c, toks) for c in node.children if isinstance(c, Token)]
    kind = str(node.data)
    if kind == "window":
        times = [p.value for p in parts if p.type == "TIME"]
        acc.add_window(_window(times[0], times[1]))
    elif kind == "day_range":
        days = [cast("Day", p.value) for p in parts if p.type == "DAY"]
        acc.add_days(_day_range(days[0], days[1]))
    elif kind == "span":
        days = [cast("Day", p.value) for p in parts if p.type == "DAY"]
        times = [int(p.value) for p in parts if p.type == "TIME"]
        acc.explicit.extend(_span(days[0], times[0], days[1], times[1]))
    elif kind in ("date_season", "month_season"):
        if acc.season is not None:
            raise SignError("conflict: two seasons")
        acc.season = _season(kind, parts)
    else:
        raise SignError("grammar", f"unexpected {kind}")


def _season(kind: str, parts: list[Tok]) -> Season:
    if kind == "month_season":
        m1, m2 = (int(p.value) for p in parts if p.type == "MONTH")
        return Season(MonthDay(m1, 1), MonthDay(m2, LAST_DAY[m2]))
    nums = [int(p.value) for p in parts if p.type == "NUMBER"]
    months = [int(p.value) for p in parts if p.type == "MONTH"]
    for d, m in zip(nums, months, strict=True):
        if not 1 <= d <= LAST_DAY[m]:
            raise SignError("conflict: impossible date", f"{d}/{m}")
    return Season(MonthDay(months[0], nums[0]), MonthDay(months[1], nums[1]))


def _rule(acc: _Acc) -> Rule:
    acc.open_marker()
    schedules: list[Schedule] = []
    for g in acc.groups:
        days = frozenset(g.days) if g.days else None
        schedules.append(Schedule(days, tuple(g.windows)))
    by_window: dict[Window, set[Day]] = {}
    for d, w in acc.explicit:
        by_window.setdefault(w, set()).add(d)
    for w, ds in by_window.items():
        schedules.append(Schedule(frozenset(ds), () if w == ALL_DAY else (w,)))
    if acc.always and schedules:
        raise SignError("conflict: EN TOUT TEMPS with hours")
    exempt, reserved = set(acc.exempt), set(acc.reserved)
    if acc.action in (Action.NO_PARKING, Action.NO_STOPPING):
        exempt |= reserved  # "\P RESERVE X": nobody but X may park = X is exempt
        reserved = set[UserClass]()
    if acc.zone and UserClass.PERMIT_HOLDER not in exempt | reserved:
        raise SignError("conflict: permit zone without a permit")
    return Rule(
        action=acc.action,
        schedules=tuple(schedules),
        season=acc.season,
        school_days=acc.school,
        max_minutes=acc.max_minutes,
        exempt=frozenset(exempt),
        reserved_for=frozenset(reserved),
        permit_zone=acc.zone,
        paid=acc.paid,
        vehicle=acc.vehicle,
        side=acc.side,
    )
