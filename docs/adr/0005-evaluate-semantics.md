# 5. What "can I park here?" means: the evaluate engine

Date: 2026-12-02 · Status: accepted

## Context

A curb stretch carries a set of parsed sign rules (ADR 3, ADR 4). The engine answers, for one
stretch, one moment and one driver: may I park now, for how long, and when does that change.
Montréal's signs leave several things unsaid, and Python's datetimes make some of them easy to
get wrong.

## Decision

`src/mtl_parking/engine/evaluate.py`, pure functions over `Rule`s, no database.

**Statuses, most severe first:** `no_stopping`, `no_parking`, `reserved`, `unknown`, `paid`,
`limited`, `allowed`, `no_signs`. At a moment each rule in force gives an effect for the driver;
the verdict is the most severe effect, and the shortest time limit among `limited` / `paid`.
A sign the parser refused gives `unknown`: it hides every milder answer (we cannot say "allowed"
next to a sign we cannot read) but not a stricter one (a readable `\A EN TOUT TEMPS` still wins).
A stretch with no sign at all is `no_signs`, not `allowed`: the map shows it differently.

**Exemptions and reservations.** `EXCEPTE <class>` lifts a ban for a driver who belongs to the
class; `RESERVE <class>` turns a space into `reserved` for everyone else. A permit exemption
(`SECTEUR 12`) needs the driver's permit zone to match. Most signs do not name the sector: the
inventory writes `EXCEPTE S3R` and the sector number is on a separate plate it does not record.
A driver who holds a resident permit is therefore exempted from a sign that names no sector; the
map must tell them to check the sector on the plate. The city publishes SRRR zone outlines
("Stationnement sur rue réservé aux résidents", Données Québec), which could name the sector of
a stretch; they are not loaded yet, and the copy found may date from 2017.

**When a rule is in force.** Days, windows and seasons are read on the local wall clock
(`America/Toronto`). A window that runs past midnight (`17h-9h`) belongs to the day it starts:
`17h-9h LUN` is Monday 17:00 to Tuesday 09:00. Seasons are inclusive at both ends and may wrap the
new year (`1 DEC AU 1 AVRIL`).

**Holidays: signs still apply.** Montréal's parking signs apply on public holidays unless they
say otherwise; the paid-parking agency's own "free days" are a separate layer (Phase 5).
`engine/calendar.py` still knows the Québec holidays, because school-day signs need them.

**School days are approximated.** `JOURS D'ECOLE` signs depend on each school service's calendar,
which is not open data. The engine uses weekdays from 27 August to 23 June, minus Québec
holidays, 22 December to 5 January and the week of the first Monday of March. Any verdict that
depends on that guess carries the note "school days are approximated".

**Time arithmetic is done in UTC.** Two aware datetimes with the same `tzinfo` compare and
subtract by wall clock in Python, which is wrong across a DST change (01:30 EDT and 01:30 EST
look equal). So `evaluate` converts every candidate moment to UTC to order and subtract them, and
only uses wall-clock time to read the rules.

**Look-ahead.** "When does this change" is answered by checking candidate moments: every window
edge and midnight from yesterday (an overnight window that began yesterday ends today) to the
horizon (14 days, cut at local midnight), the second occurrence (`fold=1`) of each in the
repeated autumn hour, and the DST jump instants themselves. A property test checks the result
against a minute-by-minute scan.

## Consequences

- The engine is deterministic and needs no database, so the API, the `.ics` export and the
  paid-space cross-check (`docs/paid-crosscheck.md`) all reuse it.
- Two assumptions are guesses about the real world (holidays, school days). They are written
  here and surfaced in the verdict's notes; they are not hidden in code.
- Effects keep the sign id and text, so every answer can show the signs it came from.
