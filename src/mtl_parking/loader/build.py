"""Build step: staging -> serving, in one transaction.

1. Take the live signs (``Réel``), parse each text, merge sub-plates into the sign above.
2. Snap each pole to the nearest ground-level street segment (local street to main artery)
   within 30 m, in MTM8 metres, and note which side of it the pole stands on.
3. Spread each sign along its curb by its arrow (``curbs.stretches``) and cut every curb into
   stretches with one set of signs.
4. Replace the serving tables. A failed build leaves the previous one in place.
"""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

import psycopg

from mtl_parking import __version__
from mtl_parking.curbs.stretches import (
    CurbStretch,
    Extent,
    PolePlace,
    PoleSign,
    attach_modifiers,
    coverage,
    stretches,
)
from mtl_parking.rules.model import Rule
from mtl_parking.rules.parser import parse

log = logging.getLogger(__name__)

UNREADABLE_PLATE = "sub-plate not understood"

# In the SQL below, as literals: snap within 30 m; "ambiguous" = more than one segment within
# 15 m; segments of classes 0, 5, 6, 7 at ground level (position 5); stretches drawn 4 m off the
# centre line, to the left (L) or right (R).

# Live parking signs, plus the parking sub-plates filed with the road signs (STAT-PANONCEAUX) on
# poles that carry a live parking sign. Sign ids do not overlap between the two files.
LIVE_SIGNS = """
WITH parking AS (
  SELECT *, 'sign' AS source FROM staging.sign WHERE description_rep = 'Réel'
), plates AS (
  SELECT r.*, 'road_sign' AS source FROM staging.road_sign r
  WHERE r.description_rep = 'Réel' AND r.description_cat = 'STAT-PANONCEAUX'
    AND r.poteau_id_pot IN (SELECT poteau_id_pot FROM parking)
), s AS (SELECT * FROM parking UNION ALL SELECT * FROM plates)
SELECT DISTINCT ON (panneau_id_pan)
       panneau_id_pan, poteau_id_pot, position_pop, code_rpa, coalesce(description_rpa, ''),
       coalesce(fleche_pan, 0), nom_arrond, longitude, latitude, source
FROM s
ORDER BY panneau_id_pan, date_execution_act DESC NULLS LAST, src_row DESC
"""

SNAP = """
CREATE TEMP TABLE build_seg ON COMMIT DROP AS
  SELECT id_trc, geom_mtm8 AS g, ST_Length(geom_mtm8) AS len, odonyme, arr_gch, arr_drt
  FROM staging.street_segment WHERE classe IN (0, 5, 6, 7) AND position = 5;
CREATE INDEX ON build_seg USING gist (g);
CREATE TEMP TABLE build_pole ON COMMIT DROP AS
  SELECT DISTINCT ON (poteau_id_pot) poteau_id_pot AS pole_id, geom_mtm8 AS pg, geom
  FROM staging.sign WHERE description_rep = 'Réel';
CREATE TEMP TABLE build_snap ON COMMIT DROP AS
WITH near AS (
  SELECT p.pole_id, s.id_trc, s.g, s.len, ST_Distance(p.pg, s.g) AS d, p.pg
  FROM build_pole p
  CROSS JOIN LATERAL (
    SELECT id_trc, g, len FROM build_seg
    WHERE ST_DWithin(build_seg.g, p.pg, 30) ORDER BY build_seg.g <-> p.pg LIMIT 1
  ) s
), loc AS (
  SELECT *, ST_LineLocatePoint(g, pg) AS f FROM near
), dir AS (
  SELECT *, ST_LineInterpolatePoint(g, greatest(f - 0.002, 0)) AS a,
            ST_LineInterpolatePoint(g, least(f + 0.002, 1)) AS b FROM loc
)
SELECT pole_id, id_trc, f * len AS pos_m, d,
  CASE WHEN (ST_X(b) - ST_X(a)) * (ST_Y(pg) - ST_Y(a))
          - (ST_Y(b) - ST_Y(a)) * (ST_X(pg) - ST_X(a)) > 0 THEN 'L' ELSE 'R' END AS side,
  (SELECT count(*) FROM build_seg s2 WHERE ST_DWithin(s2.g, dir.pg, 15)) AS candidates
FROM dir;
"""

STRETCH_GEOM = """
UPDATE serving.curb_stretch c SET street = x.street, borough = x.borough, geom = x.geom
FROM (
  SELECT c2.stretch_id, s.odonyme AS street,
    CASE c2.side WHEN 'L' THEN s.arr_gch ELSE s.arr_drt END AS borough,
    ST_Transform(
      CASE WHEN GeometryType(o.off) = 'LINESTRING' AND NOT ST_IsEmpty(o.off) THEN o.off
           ELSE l.sub END,
      4326) AS geom
  FROM serving.curb_stretch c2
  JOIN build_seg s ON s.id_trc = c2.segment_id
  CROSS JOIN LATERAL (
    SELECT ST_LineSubstring(s.g, least(c2.start_m / s.len, 1), least(c2.end_m / s.len, 1)) AS sub
  ) l
  CROSS JOIN LATERAL (
    SELECT ST_OffsetCurve(l.sub,
      CASE c2.side WHEN 'L' THEN 4.0 ELSE -4.0 END) AS off
  ) o
) x
WHERE x.stretch_id = c.stretch_id
"""


@dataclass(frozen=True, slots=True)
class LiveSign:
    sign: PoleSign
    code: str | None
    borough: str | None
    lon: float
    lat: float
    reason: str | None
    source: str  # staging table the sign came from: "sign" or "road_sign"


def _read_signs(cur: psycopg.Cursor[Any]) -> list[LiveSign]:
    out: list[LiveSign] = []
    for sid, pole, pos, code, text, arrow, borough, lon, lat, source in cur.execute(LIVE_SIGNS):
        r = parse(text)
        rule = r if isinstance(r, Rule) else None
        reason = None if isinstance(r, Rule) else r.reason
        out.append(
            LiveSign(
                PoleSign(sid, pole, pos, text, arrow, rule), code, borough, lon, lat, reason, source
            )
        )
    return out


def _attach(signs: list[LiveSign]) -> list[PoleSign]:
    by_pole: dict[int, list[PoleSign]] = defaultdict(list)
    for s in signs:
        by_pole[s.sign.pole_id].append(s.sign)
    return [s for group in by_pole.values() for s in attach_modifiers(group)]


def build(
    conn: psycopg.Connection, load_run_id: int | None = None, *, extent: Extent = "hybrid"
) -> int:
    """Rebuild the serving tables; returns the build run id."""
    with conn.transaction():
        row = conn.execute(
            "INSERT INTO meta.build_run (load_run_id, loader_version) VALUES (%s, %s) RETURNING id",
            (load_run_id, __version__),
        ).fetchone()
    if row is None:
        raise RuntimeError("INSERT ... RETURNING gave no row")
    run_id = int(row[0])
    try:
        stats = _build(conn, extent=extent)
    except Exception as exc:
        with conn.transaction():
            conn.execute(
                "UPDATE meta.build_run SET status = 'failed', error = %s, finished_at = now()"
                " WHERE id = %s",
                (str(exc), run_id),
            )
        raise
    with conn.transaction():
        conn.execute(
            "UPDATE meta.build_run SET status = 'built', stats = %s, finished_at = now()"
            " WHERE id = %s",
            (json.dumps(stats), run_id),
        )
    log.info("build run %d: %s", run_id, stats)
    return run_id


def _build(conn: psycopg.Connection, *, extent: Extent = "hybrid") -> dict[str, Any]:
    with conn.transaction(), conn.cursor() as cur:
        live = _read_signs(cur)
        attached = _attach(live)
        cur.execute(SNAP)
        places = {
            pole: PolePlace(pole, seg, side, pos)
            for pole, seg, pos, _d, side, _c in cur.execute("SELECT * FROM build_snap")
        }
        lengths = {
            int(seg): float(length)
            for seg, length in cur.execute("SELECT id_trc, len FROM build_seg")
        }
        covs = coverage(places, attached, lengths, extent=extent)
        pieces = stretches(covs, lengths)
        _write(cur, live, attached, pieces)
        cur.execute(STRETCH_GEOM)
        # Other cities of the agglomeration are in the Géobase but not in the sign data.
        cur.execute(
            "DELETE FROM serving.curb_stretch"
            " WHERE (borough IS NULL OR borough = 'N/A') AND cardinality(sign_ids) = 0"
        )
        return _stats(cur, live, attached, places, pieces)


def _write(
    cur: psycopg.Cursor[Any],
    live: list[LiveSign],
    attached: list[PoleSign],
    pieces: list[CurbStretch],
) -> None:
    cur.execute("TRUNCATE serving.sign, serving.pole, serving.curb_stretch")
    extra = {s.sign.sign_id: s for s in live}
    with cur.copy(
        "COPY serving.sign (sign_id, pole_id, position, code, text, arrow, rule, unparsed_reason,"
        " attached_to, borough, geom, source) FROM STDIN"
    ) as copy:
        for s in attached:
            e = extra[s.sign_id]
            rule = json.dumps(s.rule.to_label(), ensure_ascii=False) if s.rule else None
            reason = None if s.rule is not None else (e.reason or UNREADABLE_PLATE)
            copy.write_row(
                (
                    s.sign_id,
                    s.pole_id,
                    s.position,
                    e.code,
                    s.text,
                    s.arrow,
                    rule,
                    reason,
                    s.attached_to,
                    e.borough,
                    f"SRID=4326;POINT({e.lon} {e.lat})",
                    e.source,
                )
            )
    cur.execute(
        """
        INSERT INTO serving.pole (pole_id, segment_id, side, pos_m, dist_m, candidates, geom)
        SELECT p.pole_id, s.id_trc, s.side, s.pos_m, s.d, coalesce(s.candidates, 0), p.geom
        FROM build_pole p LEFT JOIN build_snap s USING (pole_id)
        """
    )
    with cur.copy(
        "COPY serving.curb_stretch (stretch_id, segment_id, side, start_m, end_m, sign_ids)"
        " FROM STDIN"
    ) as copy:
        for i, p in enumerate(pieces, start=1):
            copy.write_row((i, p.segment_id, p.side, p.start_m, p.end_m, list(p.sign_ids)))


def _stats(
    cur: psycopg.Cursor[Any],
    live: list[LiveSign],
    attached: list[PoleSign],
    places: dict[int, PolePlace],
    pieces: list[CurbStretch],
) -> dict[str, Any]:
    poles = {s.sign.pole_id for s in live}
    by_id = {s.sign_id: s for s in attached}
    row = cur.execute("SELECT count(*) FROM serving.pole WHERE candidates > 1").fetchone()
    ambiguous = int(row[0]) if row else 0
    no_geom = cur.execute("SELECT count(*) FROM serving.curb_stretch WHERE geom IS NULL").fetchone()
    kept = cur.execute("SELECT count(*) FROM serving.curb_stretch").fetchone()
    with_signs = [p for p in pieces if p.sign_ids]
    return {
        "live_signs": len(live),
        "road_file_plates": sum(1 for s in live if s.source == "road_sign"),
        "unknown_from_plate": sum(
            1 for s in live if s.reason is None and by_id[s.sign.sign_id].rule is None
        ),
        "parsed": sum(1 for s in live if s.sign.rule is not None),
        "subplates_attached": sum(1 for s in attached if s.attached_to is not None),
        "poles": len(poles),
        "poles_snapped": len(places),
        "poles_ambiguous_15m": ambiguous,
        "stretches": int(kept[0]) if kept else 0,
        "stretches_with_signs": len(with_signs),
        "curb_km_with_signs": round(sum(p.end_m - p.start_m for p in with_signs) / 1000, 1),
        "stretches_without_geometry": int(no_geom[0]) if no_geom else 0,
    }
