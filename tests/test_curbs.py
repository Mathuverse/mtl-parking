"""Sub-plates, arrows and curb stretches."""

from __future__ import annotations

from itertools import pairwise

from hypothesis import example, given
from hypothesis import strategies as st

from mtl_parking.curbs.stretches import (
    Coverage,
    PolePlace,
    PoleSign,
    attach_modifiers,
    coverage,
    directions,
    stretches,
)
from mtl_parking.rules.model import Rule, Side, UserClass
from mtl_parking.rules.parser import parse


def sign(sid: int, text: str, pole: int = 1, pos: int = 1, arrow: int = 0) -> PoleSign:
    r = parse(text)
    return PoleSign(sid, pole, pos, text, arrow, r if isinstance(r, Rule) else None)


def test_subplate_merges_into_the_sign_above() -> None:
    out = attach_modifiers(
        [
            sign(2, "PANONCEAU EXCEPTÉ DETENTEURS DE PERMIS SECTEUR XX", pos=2),
            sign(1, "\\P 9h-17h", pos=1),
        ]
    )
    main, plate = out
    assert main.sign_id == 1
    assert main.rule is not None
    assert main.rule.exempt == {UserClass.PERMIT_HOLDER}
    assert plate.attached_to == 1


def test_subplate_alone_stays_alone() -> None:
    (plate,) = attach_modifiers([sign(2, "PANONCEAU   15 AOUT - 28 JUIN", pos=1)])
    assert plate.attached_to is None


def test_subplate_goes_to_the_nearest_sign_and_ties_go_up() -> None:
    out = attach_modifiers(
        [
            sign(1, "PANONCEAU EXCEPTÉ DETENTEURS DE PERMIS SECTEUR XX", pos=5),
            sign(2, "P 2h 8h - 22h", pos=6),
            sign(3, "\\P 8h - 12h LUNDI 1ER AVRIL - 30 NOV", pos=7),
        ]
    )
    by_id = {s.sign_id: s for s in out}
    assert by_id[1].attached_to == 2
    tie = attach_modifiers(
        [sign(1, "\\P 9h-17h", pos=4), sign(2, "10 MIN", pos=5), sign(3, "P 2h 8h - 22h", pos=6)]
    )
    assert {s.sign_id: s for s in tie}[2].attached_to == 3


def test_unreadable_plate_makes_its_sign_unreadable() -> None:
    signs = [
        sign(1, "\\P 8h-9h LUN", pos=7),
        sign(2, "PANONCEAU EXCEPTE 9h-17h LUNDI", pos=6),  # refused: a scoped exception
    ]
    assert signs[1].rule is None
    out = {s.sign_id: s for s in attach_modifiers(signs)}
    assert out[1].rule is None
    assert out[2].attached_to == 1


def test_plate_side_and_reservation_merge_into_a_ban() -> None:
    out = {
        s.sign_id: s
        for s in attach_modifiers(
            [
                sign(1, "\\P EN TOUT TEMPS", pos=7),
                sign(2, "PANONCEAU LIVRAISON SEULEMENT", pos=6),
                sign(3, 'PANONCEAU "DEUX COTES"', pos=5),
            ]
        )
    }
    rule = out[1].rule
    assert rule is not None
    assert rule.exempt == {UserClass.DELIVERY}  # reserved for deliveries = they may stop
    assert rule.reserved_for == frozenset()
    assert rule.side is Side.BOTH


def test_season_plate_limits_the_sign() -> None:
    out = {
        s.sign_id: s
        for s in attach_modifiers(
            [sign(1, "\\P 8h-9h LUN", pos=7), sign(2, "PANONCEAU 1 AVRIL AU 1 DEC.", pos=6)]
        )
    }
    rule = out[1].rule
    assert rule is not None and rule.season is not None
    assert (rule.season.start.month, rule.season.end.month) == (4, 12)


def test_plate_does_not_widen_the_sign() -> None:
    (main, _) = attach_modifiers([sign(1, "\\P 9h-17h", pos=1), sign(2, "10h-11h LUN", pos=2)])
    assert main.rule is not None
    assert main.rule.schedules == parse("\\P 9h-17h").schedules  # type: ignore[union-attr]


def test_arrow_directions() -> None:
    # right-hand curb: facing the sign, the digitising direction runs to your left
    assert directions(2, "R") == (1,)
    assert directions(3, "R") == (-1,)
    assert directions(2, "L") == (-1,)
    assert directions(3, "L") == (1,)
    assert directions(0, "L") == directions(8, "R") == (1, -1)


def test_zone_between_two_arrows() -> None:
    # 100 m right-hand curb; a zone from 20 m (arrow pointing along) to 60 m (pointing back)
    places = {1: PolePlace(1, 9, "R", 20.0), 2: PolePlace(2, 9, "R", 60.0)}
    signs = [
        sign(1, "\\A EN TOUT TEMPS", pole=1, arrow=2),
        sign(2, "\\A EN TOUT TEMPS", pole=2, arrow=3),
    ]
    covs = coverage(places, signs, {9: 100.0})
    assert {(c.start_m, c.end_m) for c in covs} == {(20.0, 60.0)}
    st_ = stretches(covs, {9: 100.0})
    right = [(s.start_m, s.end_m, s.sign_ids) for s in st_ if s.side == "R"]
    assert right == [(0.0, 20.0, ()), (20.0, 60.0, (1, 2)), (60.0, 100.0, ())]
    assert [(s.start_m, s.end_m, s.sign_ids) for s in st_ if s.side == "L"] == [(0.0, 100.0, ())]


def test_sign_without_peer_runs_to_the_block_end() -> None:
    places = {1: PolePlace(1, 9, "L", 30.0)}
    covs = coverage(places, [sign(1, "\\P 9h-17h", arrow=0)], {9: 100.0})
    assert sorted((c.start_m, c.end_m) for c in covs) == [(0.0, 30.0), (30.0, 100.0)]


def test_zone_can_stop_at_the_next_pole_with_any_sign() -> None:
    places = {1: PolePlace(1, 9, "L", 30.0), 2: PolePlace(2, 9, "L", 50.0)}
    signs = [sign(1, "\\P 9h-17h", pole=1, arrow=0), sign(2, "\\A EN TOUT TEMPS", pole=2, arrow=0)]
    same_text = coverage(places, signs, {9: 100.0}, extent="same_text")
    any_pole = coverage(places, signs, {9: 100.0}, extent="any_pole")
    assert sorted((c.start_m, c.end_m) for c in same_text if c.sign_id == 1) == [
        (0.0, 30.0),
        (30.0, 100.0),
    ]
    assert sorted((c.start_m, c.end_m) for c in any_pole if c.sign_id == 1) == [
        (0.0, 30.0),
        (30.0, 50.0),
    ]
    # hybrid: the sign with hours keeps going; the all-times sign stops at the next pole
    hybrid = coverage(places, signs, {9: 100.0}, extent="hybrid")
    assert sorted((c.start_m, c.end_m) for c in hybrid if c.sign_id == 1) == [
        (0.0, 30.0),
        (30.0, 100.0),
    ]
    assert sorted((c.start_m, c.end_m) for c in hybrid if c.sign_id == 2) == [
        (30.0, 50.0),
        (50.0, 100.0),
    ]


def test_both_sides_sign_covers_the_other_curb() -> None:
    places = {1: PolePlace(1, 9, "L", 30.0)}
    covs = coverage(places, [sign(1, "\\P DEUX COTES", arrow=3)], {9: 100.0})
    assert {(c.side, c.start_m, c.end_m) for c in covs} == {("L", 30.0, 100.0), ("R", 30.0, 100.0)}


@example(10.0, [(0.0, 0.109375, 1), (0.25, 0.15625, 1)])  # a sliver between two coverages
@given(
    st.floats(10, 500),
    st.lists(st.tuples(st.floats(0, 1), st.floats(0, 1), st.integers(1, 5)), max_size=8),
)
def test_stretches_tile_each_curb(length: float, raw: list[tuple[float, float, int]]) -> None:
    covs = [
        Coverage(1, "L", min(a, b) * length, max(a, b) * length, sid)
        for a, b, sid in raw
        if abs(a - b) * length >= 0.5
    ]
    out = [s for s in stretches(covs, {1: length}) if s.side == "L"]
    assert out[0].start_m == 0.0
    assert out[-1].end_m == length
    for a, b in pairwise(out):
        assert b.start_m == a.end_m  # no gaps: slivers are absorbed
        assert a.sign_ids != b.sign_ids  # maximal pieces
    # every piece between coverage edges that is not a sliver keeps exactly its own signs
    cuts = sorted({0.0, length, *(c.start_m for c in covs), *(c.end_m for c in covs)})
    for a, b in pairwise(cuts):
        if b - a < 0.5:
            continue  # a sliver: absorbed by a neighbour
        mid = (a + b) / 2
        want = {c.sign_id for c in covs if c.start_m <= mid <= c.end_m}
        piece = next(s for s in out if s.start_m <= mid <= s.end_m)
        assert set(piece.sign_ids) == want
