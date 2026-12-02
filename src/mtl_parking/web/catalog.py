"""Every live sign and its parsed rule, held in memory for the API.

``serving.sign`` is about 130,000 rows but only a few thousand distinct rules, so the rules are
parsed once per distinct JSON and shared. Curb stretches stay in PostGIS (the map asks for them by
bounding box); turning a stretch's sign ids into an engine :class:`Stretch` is then a dict lookup.
The catalog notices a new build (``meta.build_run``) and reloads itself, at most once a minute.
"""

from __future__ import annotations

import json
import threading
import time
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import psycopg

from mtl_parking.engine.evaluate import SignRule, Stretch
from mtl_parking.rules.model import Rule, rule_from_label

CHECK_EVERY_S = 60.0


@dataclass(frozen=True, slots=True)
class Sign:
    sign_id: int
    pole_id: int
    position: int
    code: str | None
    text: str
    arrow: int
    label: dict[str, Any] | None  # the rule in the fixture's label format (None: not parsed)
    reason: str | None  # why it was not parsed
    plates: tuple[str, ...] = ()  # texts of the sub-plates merged into this sign
    source: str = "sign"


@dataclass(slots=True)
class Catalog:
    build_id: int
    built_at: datetime | None
    signs: dict[int, Sign] = field(default_factory=dict[int, Sign])
    rules: dict[int, SignRule] = field(default_factory=dict[int, SignRule])

    def stretch(self, stretch_id: int, sign_ids: Iterable[int]) -> Stretch:
        return Stretch(stretch_id, tuple(self.rules[i] for i in sign_ids if i in self.rules))


SIGNS_SQL = """
SELECT sign_id, pole_id, position, code, text, arrow, rule::text, unparsed_reason, attached_to,
       source
FROM serving.sign
"""

BUILD_SQL = """
SELECT id, finished_at FROM meta.build_run WHERE status = 'built' ORDER BY id DESC LIMIT 1
"""


def latest_build(conn: psycopg.Connection) -> tuple[int, datetime | None] | None:
    row = conn.execute(BUILD_SQL).fetchone()
    return (int(row[0]), row[1]) if row else None


def load(conn: psycopg.Connection) -> Catalog:
    """Read the latest build. Raises ``LookupError`` when nothing has been built yet."""
    build = latest_build(conn)
    if build is None:
        raise LookupError("no build yet: run mtl-parking-loader all")
    cat = Catalog(build_id=build[0], built_at=build[1])
    parsed: dict[str, tuple[dict[str, Any], Rule]] = {}
    plates: dict[int, list[tuple[int, str]]] = defaultdict(list)
    rows = conn.execute(SIGNS_SQL).fetchall()
    for sid, pole, pos, code, text, arrow, rule_json, reason, attached_to, source in rows:
        if attached_to is not None:
            plates[attached_to].append((pos, text))
            continue
        label: dict[str, Any] | None = None
        rule: Rule | None = None
        if rule_json is not None:
            if rule_json not in parsed:
                lab = json.loads(rule_json)
                parsed[rule_json] = (lab, rule_from_label(lab))
            label, rule = parsed[rule_json]
        cat.signs[sid] = Sign(sid, pole, pos, code, text, arrow, label, reason, source=source)
        cat.rules[sid] = SignRule(sid, text, rule)
    for parent, ps in plates.items():
        if parent in cat.signs:
            s = cat.signs[parent]
            cat.signs[parent] = Sign(
                s.sign_id, s.pole_id, s.position, s.code, s.text, s.arrow, s.label, s.reason,
                plates=tuple(t for _p, t in sorted(ps)), source=s.source,
            )  # fmt: skip
    return cat


class CatalogHolder:
    """The current catalog, reloaded when a newer build is found (checked once a minute)."""

    def __init__(self) -> None:
        self._cat: Catalog | None = None
        self._checked = 0.0
        self._lock = threading.Lock()

    def get(self, conn: psycopg.Connection) -> Catalog:
        now = time.monotonic()
        cat = self._cat
        if cat is not None and now - self._checked < CHECK_EVERY_S:
            return cat
        with self._lock:
            if self._cat is not None and now - self._checked < CHECK_EVERY_S:
                return self._cat
            build = latest_build(conn)
            if self._cat is None or (build is not None and build[0] != self._cat.build_id):
                self._cat = load(conn)
            self._checked = now
            return self._cat
