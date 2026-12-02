"""Sub-plates filed with the road signs: every distinct live text and its hand-written label.

This is a census (all 109 texts of 2026-12-02), not a sample, and the parser's plate vocabulary
was written while looking at these texts, so agreement here is a regression test, not a measure
of precision (tests/fixtures/labelled/README.md).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from mtl_parking.rules.model import Rule, canonical
from mtl_parking.rules.parser import parse

LABELS: dict[str, Any] = json.loads(
    (Path(__file__).parent / "fixtures" / "labelled" / "road_plates_labels.json").read_text(
        encoding="utf-8"
    )
)


@pytest.mark.parametrize("text", sorted(LABELS))
def test_road_plate_matches_its_label(text: str) -> None:
    label = LABELS[text]
    result = parse(text)
    if label is None:
        assert not isinstance(result, Rule), result
    else:
        assert isinstance(result, Rule), result
        assert canonical(result.to_label()) == canonical(label)
