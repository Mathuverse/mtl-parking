# Labelled sign sample

The fixture the parser's precision is measured on.

- `sample.csv`: **300 live signs** drawn by [`scripts/sample_signs.py`](../../../scripts/sample_signs.py)
  (seed 17) from the 2026-12-02 download, stratified by sign family and spread round-robin across
  boroughs. 152 distinct texts. Families and quotas: no stopping 45, street cleaning 45, no
  parking at all times 45, timed no parking 45, no parking with an exemption 45, parking allowed
  45, other (sub-plates, free text) 30. The families come from simple patterns on the raw text,
  not from the parser.
- `labels.json`: the expected meaning of each distinct text, **written by hand from the text
  alone, before the parser existed**. Labels are keyed by the exact `DESCRIPTION_RPA` string, so
  the 300 signs share 152 labels.

## Held-out sample

The parser was written while looking at the 152 texts above, so on them it is right by
construction: `labels.json` is a regression test, not a measure of precision. Precision is
measured on a second sample the parser never saw:

- `holdout.csv`: **147 live signs** (seed 18, half of each quota above), drawn after the parser
  was frozen (commit `f94a6f7`), **leaving out every text already in `labels.json`**. 115 distinct
  texts, 17 borough groups.
- `holdout_labels.json`: their labels, written by hand from the text alone and committed before
  the parser was run on them. Same format as below.

Because the texts of the first sample are left out, the held-out sample leans towards rarer
texts than a plain draw would: a harder test, not an easier one.

## Label format

`null` means the text is not a rule the model can express (unclear meaning, a rule that
depends on a light or a pictogram not in the text, a lot name...). The parser must **not**
produce a rule for those; if it does, the sign counts as a wrong parse.

Otherwise an object; omitted keys take the default shown.

| key | meaning | default |
|---|---|---|
| `action` | `no_stopping` (`\A`), `no_parking` (`\P`), `parking` (`P`, allowed), `modifier` (a sub-plate or text that changes the sign above it) | required |
| `schedules` | list of `{"days": [...], "windows": [["HH:MM", "HH:MM"], ...]}`; no `days` = every day; no `windows` = all day on those days; `[]` = at all times. An end before the start runs past midnight; `24:00` is the end of the day | `[]` |
| `season` | `["MM-DD", "MM-DD"]` as written on the sign (both ends inclusive; may wrap the new year) | `null` |
| `school_days` | only on school days (`JOURS D'ECOLE`, `JOURS DE CLASSE`) | `false` |
| `max_minutes` | time limit for parking | `null` |
| `exempt` | user classes the restriction does not apply to (`EXCEPTE ...`, `RESERVE ...` on a prohibition) | `[]` |
| `reserved_for` | the only user classes allowed to park (`RESERVE ...`, `... SEULEMENT` on a permission) | `[]` |
| `permit_zone` | permit sector when the sign names one (`XX` and `#` alone are placeholders: `null`) | `null` |
| `paid` | paid parking | `false` |
| `vehicle` | the restriction only applies to this vehicle type (`truck`) | `null` |
| `side` | `both`, `left` or `right` when the text names the side | `null` |

User classes: `resident_permit` (S3R), `permit_holder` (other permits, vignettes), `disabled`,
`disabled_drop_off`, `delivery`, `taxi`, `ev_charging`, `school_bus`, `bus`, `daycare`,
`drop_off`, `car_sharing`, `authorized_vehicles`.

A span such as `19h DIMANCHE A 19h MERCREDI` is written as per-day schedules (Sunday 19:00–24:00,
Monday and Tuesday all day, Wednesday 00:00–19:00).

## Comparing

Schedules are compared as sets of (day, start, end), so order and grouping don't matter.
Everything else must match exactly. Any label corrected after the parser first ran is listed
below with the reason, so the measurement stays honest.

### Corrections after the first parser run

None yet.

## Parser changes after the freeze

The held-out result in `docs/parser-report.md` (107 of 107 parsed signs right) is for the parser
frozen at `f94a6f7`. The parser was changed afterwards to read the sub-plates filed with the road
signs (`road_plates_labels.json`, 109 texts, labelled by hand before the change): new words,
an optional dash after `PANONCEAU`, informational plates. On the held-out sample that change
made two more `other`-family signs parse (`DÉBARCADÈRE` and `PANONCEAU   15 AOUT - 28 JUIN`),
both equal to their label written before the parser saw them, so `make measure-parser` now reports 109 of 109. But the
held-out texts had been seen by then, so this sample is **no longer blind**: a precision claim for
a later parser needs a new held-out draw.

`road_plates_labels.json` is a census of every distinct live plate text in the road-sign file, not
a sample; the vocabulary was written while looking at it, so `tests/test_road_plates.py` is a
regression test, not a precision measure.
