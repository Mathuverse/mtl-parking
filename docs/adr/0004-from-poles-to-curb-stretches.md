# 4. From sign poles to curb stretches

Date: 2026-12-02 · Status: accepted

## Context

The sign inventory gives, for each pole, a point and the signs on it, each with a text, a
position on the pole (`POSITION_POP`) and an arrow (`FLECHE_PAN`). It does not say which street
side a pole stands on or how far along the curb a sign applies. The map needs curb stretches: a
piece of one side of one block with the set of signs that govern it.

## Decision

`src/mtl_parking/curbs/stretches.py` (pure) and `src/mtl_parking/loader/build.py` (SQL and I/O).

**Snapping.** Each pole goes to the nearest ground-level Géobase street segment (classes 0, 5, 6,
7) within 30 m; the side (left/right of the digitising direction) comes from the sign of the cross
product, the position along the block from `ST_LineLocatePoint`. A pole with more than one
segment within 15 m is kept but counted as ambiguous (it is near a corner).

**Arrows** (`FLECHE_PAN`, seen from the street): 2 is ←, 3 is →, 8 is ↔, 0 is no arrow. Facing a
sign on the right-hand curb, the digitising direction runs to your left, so on the right curb 2
means "along the segment" and 3 "against it"; on the left curb the reverse. No arrow, ↔ and rare
codes apply both ways. Evidence, measured on the inventory: among arrowed signs that have a
same-text sign on only one side of them on the same curb, 81% point toward it (12,084 of 14,978
for code 2, 12,171 of 15,040 for code 3); the opposite reading would give 19%. One Street View
check agreed (sign 563047, Sherbrooke Est, code 2 on the right curb shows ←, imagery of August
2024); three other attempts could not see the sign.

**Extent.** A sign applies from its pole in its arrow's direction(s) to the end of the block, or
to an earlier pole on the same curb that ends it:

- a sign with hours (street cleaning, `P 2h 9h-17h`) runs to the next pole carrying the same
  text: these are block-wide rules repeated along the curb, and a pole in between (a bus stop, a
  hydrant) does not end them;
- a sign that applies at all times (`\A EN TOUT TEMPS`, `\P EXCEPTE TAXIS`, `\P DEUX COTES`)
  runs only to the next pole carrying any sign: these mark short zones (a corner, a stop, a
  reserved space), and the next pole starts whatever comes after.

`DEUX COTES` signs cover the same metres of the opposite curb too.

The rule was chosen by measurement, not by hand. The paid-parking agency records, for each of its
18,647 on-street spaces, the bans and reservations that apply there (`docs/paid-crosscheck.md`).
Spaces were split in two halves by a hash of their number; three rules were compared on the first
half and the result checked on the second (`scripts/crosscheck_paid.py --half tune|check`):

| Extent rule | Same schedule at every moment, tune half | check half | Space-moments that agree, tune / check |
|---|---|---|---|
| next pole with the same text, for every sign | 55.2% (4,926 of 8,929) | 55.1% (5,054 of 9,173) | 87.3% / 87.2% |
| next pole with any sign, for every sign | 57.4% (5,144 of 8,962) | 57.1% (5,264 of 9,223) | 92.6% / 92.3% |
| **any sign for all-times signs, same text for signs with hours** | **58.9%** (5,281 of 8,962) | **58.4%** (5,386 of 9,223) | 92.3% / 92.0% |

The first rule spread all-times bans over whole blocks (the largest source of "the signs ban, the
agency allows"); the second cut street cleaning short and left more spaces with no sign. The
third keeps both gains and held on the check half. The same check also tests the side
calculation: with the first rule, matching each tune-half space to the *opposite* curb instead
gives 4.5% (403 of 9,049).

**Sub-plates.** `POSITION_POP` orders the signs on a pole (0 to 7, a lone sign usually at 7), but
which end is the top is not consistent in the data. A sub-plate therefore merges into the nearest
main sign on its pole by position, a tie going to the higher position (the common stack is plate
at 5, `P 2h` at 6, street cleaning at 7). What the main sign states wins over the plate. Plates
come from the parking file and from the road-sign file (`STAT-PANONCEAUX` rows on a parking pole,
added in build 8). A plate the parser cannot read makes its main sign unknown, since the sign
alone could say more than it means; a plate that names users (`RESERVE`, `VEHICULES MUNIS D'UN
PERMIS`) under a ban exempts them from it.

**Stretches.** Each curb is cut at every coverage edge; pieces with the same sign set are merged,
slivers under 0.5 m are absorbed, and a property test checks that the pieces tile every curb with
no gap or overlap. The geometry is the block's substring offset 4 m to its side.

## Measured

See `docs/phase3-report.md` for the build numbers and `docs/paid-crosscheck.md` for the check
against the paid-parking agency's per-space regulations.

## Consequences

- Every rule above is a guess about how signs are placed, made from the data and written down;
  the paid-space cross-check is the one independent measure of how often it is right, and it
  only covers paid streets (mostly commercial). About 41% of paid spaces still disagree with the
  agency at some moment; `docs/phase3-report.md` says where.
- Géobase also publishes a "double" layer with one line per street side (`COTE_RUE_ID`), which
  could replace the computed side and offset; not adopted yet.
