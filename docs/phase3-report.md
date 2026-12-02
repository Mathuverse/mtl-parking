# Phase 3 report: curb stretches and the evaluate engine

Measured on 2026-12-02 against the data downloaded that day (`docs/data-notes.md`), with
`mtl-parking-loader build` (build run 7) and `scripts/crosscheck_paid.py`. Re-running them after a
reload gives slightly different numbers.

## What was built

- `curbs/stretches.py`: sub-plates merged into their sign, arrows decoded, each sign's extent
  along the curb, curbs cut into stretches (ADR 4).
- `engine/`: `evaluate(stretch, moment, driver)`, a pure function giving the verdict, how long it
  holds and the next change, with Québec holidays and approximated school days (ADR 5).
- `serving` schema (migration 0003): `sign`, `pole`, `curb_stretch` with geometry, rebuilt by
  `mtl-parking-loader build` (also run at the end of `stage` and `all`) in about 18 s.

## Build numbers

| | |
|---|---|
| Live signs read | 118,946 |
| Parsed into rules | 117,138 (98.5%) |
| Sub-plates merged into a sign | 1,028 |
| Poles with a live sign | 89,453 |
| Snapped to a street segment (30 m) | 88,434 (98.9%) |
| of which with another segment within 15 m (near a corner) | 16,613 |
| Curb stretches | 144,369 |
| with at least one sign | 105,000 |
| Curb with signs | 4,150 km |
| Stretch length with signs: median / p90 / p99 | 30 m / 80 m / 150 m |

Share of curb (both sides of every street segment of classes 0, 5, 6, 7) that has at least one
sign, by borough of the curb:

| Borough | Curb km with signs | Curb km | Share |
|---|---|---|---|
| Le Plateau-Mont-Royal | 260 | 287 | 91% |
| Outremont | 79 | 92 | 86% |
| Ahuntsic-Cartierville | 532 | 636 | 84% |
| Le Sud-Ouest | 297 | 354 | 84% |
| Mercier-Hochelaga-Maisonneuve | 515 | 613 | 84% |
| Rosemont-La Petite-Patrie | 366 | 452 | 81% |
| Côte-des-Neiges-Notre-Dame-de-Grâce | 400 | 503 | 80% |
| Rivière-des-Prairies-Pointe-aux-Trembles | 662 | 825 | 80% |
| Ville-Marie | 320 | 434 | 74% |
| Anjou | 187 | 280 | 67% |
| Villeray-Saint-Michel-Parc-Extension | 277 | 463 | 60% |
| Saint-Léonard | 62 | 366 | 17% |
| Montréal-Nord | 53 | 363 | 15% |
| Lachine | 38 | 283 | 13% |
| Saint-Laurent | 80 | 730 | 11% |
| L'Île-Bizard-Sainte-Geneviève | 6 | 213 | 3% |
| Verdun | 3 | 225 | 1% |
| LaSalle | 1 | 377 | 0% |
| Pierrefonds-Roxboro | 2 | 522 | 0% |

A curb with no sign is shown as "no signs found", never as "allowed": in the last eight boroughs
it mostly means the inventory is empty there, not that parking is free.

## Check against the paid-parking agency

The Agence de mobilité durable lists, for each paid space, the bans (street cleaning, towing
zones) and reservations (disabled, electric) that apply there. That is a second, independent
record of the same street rules. `docs/paid-crosscheck.md` has the full output; in short, over
every half hour of one week in May and one in January:

- 18,185 on-street paid spaces compared (99.7% are within 10 m of a stretch; 406 left out
  because a sign on their stretch could not be read).
- **58.7% have exactly the same schedule** of "an ordinary car may not park" as the signs give,
  61.5% in the 11 boroughs whose sign inventory is maintained.
- 92.2% of space-moments agree. When the agency says a space is closed, the signs agree 76.5% of
  the time; when the signs say closed, the agency agrees 44.4%.

The extent rule in ADR 4 was picked with this check, on one half of the spaces, and confirmed on
the other half (58.9% and 58.4%; the first rule tried gave 55.2% and 55.1%).

Where the two still disagree, from the output's breakdowns:

1. **The sign inventory is empty.** Verdun (2% agree) and LaSalle (0%) have almost no signs in
   the inventory; their paid spaces fall on stretches with no sign. Overall 3,867 compared spaces
   (21%) are on a stretch with no sign.
2. **All-times bans still reach paid spaces.** `\A EN TOUT TEMPS`, `\P EN TOUT TEMPS` and
   `\P DEUX COTES` account for most "the signs ban, the agency allows" moments: a space next to
   a corner or a stop, within a few metres of where the zone ends.
3. **Reservations the agency does not record.** Taxi, motorcycle, hotel, delivery and some
   disabled and charging spaces are signed but not marked as reserved in the agency data.
4. **The two sources disagree on the hours.** Outremont (1% agree) is the clearest: for the
   sample checked, the agency's cleaning day and hours match neither curb's signs (for example
   Thursday 7-9 against signs saying Thursday 8-12 on one side and Monday 12-16 on the other).
   Which source is right needs a look at the street.

This check only covers paid streets, which are mostly commercial; residential streets have no
second source.

## Not done in this phase

- The 10 street corners checked on site or in Street View (prompt, "Accuracy") are planned with
  the map in Phase 4, where the answers can be read off the app.
- Géobase's one-line-per-side layer could replace the computed side; the opposite-curb test
  above (4.5% agreement) suggests the computed side is right, so this is not urgent.
- Resident-permit sectors: the signs say `EXCEPTE S3R` without the sector number. The city's SRRR
  zone outlines could fill that in (ADR 5); not loaded.
