"""From signs on poles to curb stretches: which signs apply to which metres of which curb.

Pure functions over plain records; the builder (``loader/build.py``) feeds them from PostGIS.
Positions are metres along a Géobase segment in its digitising direction; ``side`` is ``L`` or
``R`` of that direction.
"""

from __future__ import annotations

import dataclasses
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Literal

from mtl_parking.rules.model import Action, Rule, Side, UserClass

# FLECHE_PAN, as seen by someone facing the sign from the street (see ADR 4 for how this was
# established from the data): 2 = left arrow, 3 = right arrow, 8 = both ways, 0 = no arrow.
LEFT_ARROW, RIGHT_ARROW, BOTH_ARROWS, NO_ARROW = 2, 3, 8, 0
MIN_STRETCH_M = 0.5


@dataclass(frozen=True, slots=True)
class PoleSign:
    sign_id: int
    pole_id: int
    position: int  # order on the pole, 1 = top
    text: str
    arrow: int
    rule: Rule | None  # None: not parsed
    attached_to: int | None = None  # for a sub-plate: the sign it modifies


@dataclass(frozen=True, slots=True)
class PolePlace:
    pole_id: int
    segment_id: int
    side: str  # "L" or "R"
    pos_m: float


@dataclass(frozen=True, slots=True)
class Coverage:
    segment_id: int
    side: str
    start_m: float
    end_m: float
    sign_id: int


@dataclass(frozen=True, slots=True)
class CurbStretch:
    segment_id: int
    side: str
    start_m: float
    end_m: float
    sign_ids: tuple[int, ...]


# --- sub-plates ----------------------------------------------------------------------------------


def merge_modifier(parent: Rule, mod: Rule) -> Rule:
    """A sub-plate (``PANONCEAU``) adds its hours, season, limit, side or exemptions to the sign
    above it.

    What the parent already says wins: a plate cannot widen a schedule the sign states. On a ban,
    a plate's ``LIVRAISON SEULEMENT`` (reserved for deliveries) means deliveries may stop there,
    so it becomes an exemption, as the parser does for ``\\P RESERVE ...``.
    """
    reserved = mod.reserved_for
    exempt = parent.exempt | mod.exempt
    if parent.action in (Action.NO_PARKING, Action.NO_STOPPING):
        exempt |= reserved
        reserved = frozenset[UserClass]()
    return dataclasses.replace(
        parent,
        schedules=parent.schedules or mod.schedules,
        season=parent.season or mod.season,
        school_days=parent.school_days or mod.school_days,
        max_minutes=parent.max_minutes if parent.max_minutes is not None else mod.max_minutes,
        exempt=exempt,
        reserved_for=parent.reserved_for | reserved,
        permit_zone=parent.permit_zone or mod.permit_zone,
        paid=parent.paid or mod.paid,
        side=parent.side or mod.side,
    )


def is_plate(s: PoleSign) -> bool:
    """A sub-plate: parsed as a modifier, or a ``PANONCEAU`` text the parser refused."""
    if s.rule is not None:
        return s.rule.action is Action.MODIFIER
    return s.text.lstrip("\\/ ").upper().startswith("PANONCEAU")


def attach_modifiers(signs: Sequence[PoleSign]) -> list[PoleSign]:
    """Merge each sub-plate of one pole into the main sign it belongs to.

    ``POSITION_POP`` orders the signs on a pole, but which end is the top is not consistent in
    the data (ADR 4), so a plate goes to the nearest main sign by position; on a tie, to the one
    with the higher position, as on the common ``plate / P 2h / street cleaning`` stacks. Plates
    are kept with ``attached_to`` set; a plate with no main sign stays unattached. A plate the
    parser could not read makes its main sign unreadable too (``rule=None``): we cannot say what
    the sign means without it.
    """
    ordered = sorted(signs, key=lambda s: (s.position, s.sign_id))
    mains = [s for s in ordered if not is_plate(s)]
    merged: dict[int, PoleSign] = {s.sign_id: s for s in mains}
    plates: list[PoleSign] = []
    for s in ordered:
        if not is_plate(s):
            continue
        if not mains:
            plates.append(s)
            continue
        target = min(mains, key=lambda m: (abs(m.position - s.position), -m.position))
        parent = merged[target.sign_id]
        if parent.rule is not None:
            rule = merge_modifier(parent.rule, s.rule) if s.rule is not None else None
            merged[target.sign_id] = dataclasses.replace(parent, rule=rule)
        plates.append(dataclasses.replace(s, attached_to=target.sign_id))
    return [merged[s.sign_id] for s in mains] + plates


# --- arrows and extent ---------------------------------------------------------------------------

Extent = Literal["same_text", "any_pole", "hybrid"]
"""Where a sign's zone ends, going along its arrow (ADR 4): at the next pole with the same text
(``same_text``), at the next pole with any sign (``any_pole``), or ``any_pole`` for signs that
apply at all times and ``same_text`` for signs with hours (``hybrid``)."""


def directions(arrow: int, side: str) -> tuple[int, ...]:
    """Directions along the digitising direction (+1, -1) in which a sign applies.

    Facing a sign on the right-hand curb, the digitising direction runs to your left; on the
    left-hand curb, to your right. No arrow, a double arrow and rare codes apply both ways.
    """
    if arrow == LEFT_ARROW:
        return (1,) if side == "R" else (-1,)
    if arrow == RIGHT_ARROW:
        return (-1,) if side == "R" else (1,)
    return (1, -1)


def coverage(
    places: dict[int, PolePlace],
    signs: Iterable[PoleSign],
    lengths: dict[int, float],
    *,
    extent: Extent = "hybrid",
) -> list[Coverage]:
    """The metres each sign covers.

    A sign applies from its pole, in its arrow's direction(s), to the end of the segment (the
    block) or, before that, to the next pole on the same curb that ends it: by default (``hybrid``)
    any pole with a sign for a sign that applies at all times, a pole with the same text for a sign
    with hours (ADR 4 has the measurements behind this). A sign that says
    ``DEUX COTES`` covers the same metres of the opposite curb too. Sub-plates are covered through
    the sign they modify and are skipped here.
    """
    by_curb: dict[tuple[int, str], list[tuple[float, PoleSign]]] = defaultdict(list)
    for s in signs:
        p = places.get(s.pole_id)
        if p is not None and s.attached_to is None:
            by_curb[(p.segment_id, p.side)].append((p.pos_m, s))
    out: list[Coverage] = []
    for (seg, side), items in by_curb.items():
        length = lengths[seg]
        same_text: dict[str, list[float]] = defaultdict(list)
        for pos, s in items:
            same_text[s.text].append(pos)
        any_pole = sorted({pos for pos, _ in items})
        for v in same_text.values():
            v.sort()
        for pos, s in items:
            stop_anywhere = extent == "any_pole" or (
                extent == "hybrid" and (s.rule is None or not s.rule.schedules)
            )
            peers = any_pole if stop_anywhere else same_text[s.text]
            for d in directions(s.arrow, side):
                if d > 0:
                    end = next((q for q in peers if q > pos), length)
                    a, b = pos, end
                else:
                    start = next((q for q in reversed(peers) if q < pos), 0.0)
                    a, b = start, pos
                if b - a < MIN_STRETCH_M:
                    continue
                out.append(Coverage(seg, side, a, b, s.sign_id))
                if s.rule is not None and s.rule.side is Side.BOTH:
                    out.append(Coverage(seg, "R" if side == "L" else "L", a, b, s.sign_id))
    return out


def stretches(covs: Iterable[Coverage], lengths: dict[int, float]) -> list[CurbStretch]:
    """Cut every curb into the longest pieces with the same set of signs; uncovered pieces (and
    curbs with no sign at all) get an empty set."""
    by_curb: dict[tuple[int, str], list[Coverage]] = defaultdict(list)
    for c in covs:
        by_curb[(c.segment_id, c.side)].append(c)
    out: list[CurbStretch] = []
    for seg, length in lengths.items():
        for side in ("L", "R"):
            cs = by_curb.get((seg, side), [])
            cuts = sorted({0.0, length, *(c.start_m for c in cs), *(c.end_m for c in cs)})
            pieces: list[CurbStretch] = []
            carry: float | None = None  # start of a sliver at the curb start, absorbed forward
            for a, b in pairwise(cuts):
                if b - a < MIN_STRETCH_M:  # a sliver joins the piece before it (or after it)
                    if pieces:
                        pieces[-1] = dataclasses.replace(pieces[-1], end_m=b)
                    elif carry is None:
                        carry = a
                    continue
                mid = (a + b) / 2
                ids = tuple(sorted({c.sign_id for c in cs if c.start_m <= mid <= c.end_m}))
                if pieces and pieces[-1].sign_ids == ids:
                    pieces[-1] = dataclasses.replace(pieces[-1], end_m=b)
                else:
                    start = carry if carry is not None and not pieces else a
                    if pieces:
                        start = pieces[-1].end_m
                    pieces.append(CurbStretch(seg, side, start, b, ids))
            out.extend(pieces)
    return out
