# Phase 3 report: curb stretches and the evaluate engine

Measured on 2026-12-02 against the data downloaded that day (`docs/data-notes.md`), with
`mtl-parking-loader build` (build run 8, which adds the sub-plates filed with the road signs) and
`scripts/crosscheck_paid.py`. Re-running them after a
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
| Live signs read (parking file + parking plates from the road-sign file) | 130,377 (118,946 + 11,431) |
| Parsed into rules | 128,169 (98.3%) |
| Sub-plates merged into a sign | 12,509 |
| Signs made unknown by a plate the parser could not read | 461 |
| Poles with a live sign | 89,453 |
| Snapped to a street segment (30 m) | 88,434 (98.9%) |
| of which with another segment within 15 m (near a corner) | 16,613 |
| Curb stretches | 144,363 |
| with at least one sign | 104,978 |
| with a sign that carries a road-file plate | 10,803 (352 km) |
| Curb with signs | 4,150 km |
| Stretch length with signs: median / p90 / p99 | 30 m / 80 m / 150 m |

The borough table below is from build 7 (before the road-file plates); plates add no poles, and
the curb with signs moved by 0.2 km in all.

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

- 18,152 on-street paid spaces compared (99.7% are within 10 m of a stretch; 439 left out
  because a sign on their stretch could not be read).
- **58.8% have exactly the same schedule** of "an ordinary car may not park" as the signs give,
  61.6% in the 11 boroughs whose sign inventory is maintained.
- 92.4% of space-moments agree. When the agency says a space is closed, the signs agree 77.0% of
  the time; when the signs say closed, the agency agrees 45.4%.

The extent rule in ADR 4 was picked with this check, on one half of the spaces, and confirmed on
the other half (58.9% and 58.4% in build 7; the first rule tried gave 55.2% and 55.1%).

## Sub-plates from the road-sign file

The parking file has only 1,525 sub-plates; the road-sign file (*Signalisation routière*) files
11,431 more on the same poles (`DESCRIPTION_CAT = STAT-PANONCEAUX`), such as `EXCEPTE PERIODE
INTERDITE`, `ZONE DE REMORQUAGE`, `EXCEPTE VEHICULES MUNIS D'UN PERMIS` and season plates
(`1 AVRIL AU 1 DEC.`). The loader now stages that file too and the build merges these plates like
the others: a season plate limits the sign above it, an exemption plate exempts, and a plate the
parser cannot read makes its sign unknown rather than letting the sign apply without it.

All 109 distinct plate texts were labelled by hand before the parser vocabulary was extended
(`tests/fixtures/labelled/road_plates_labels.json`); the parser now agrees with all of them, 95.9%
of live plates parse and the rest (474) are labelled as not expressible (scoped exceptions such
as `EXCEPTE 9h-17h LUNDI`). Because the vocabulary was written while looking at this census, that
agreement is a regression test, not a precision measure.

Effect on the paid-space check (same day's data; tune / check halves):

| | build 7 | build 8 (with road-file plates) |
|---|---|---|
| Same schedule at every moment, all spaces | 58.7% (10,667 of 18,185) | 58.8% (10,668 of 18,152) |
| tune / check half | 58.9% / 58.4% | 59.0% / 58.5% |
| Space-moments that agree | 92.2% | 92.4% |
| Spaces left out (a sign could not be read) | 406 | 439 |

The plates barely move the paid-space check because it does not reach most of them: of the
10,803 stretches whose signs carry a road-file plate, 1,404 (13%) are within 10 m of a paid space
(`staging.paid_place`). The other 87% have no second source, so the effect there is not measured.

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
