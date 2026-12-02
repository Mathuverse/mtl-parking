# Ten street corners, end to end

The prompt asks for 10 real street corners whose signs are checked on site or in Street View, with
the expected answers at a few times recorded as end-to-end fixtures. This is that check, done on
2026-12-02. Fixture: `web/e2e/corners.json`; test: `web/e2e/corners.spec.ts` (run against a server
with the full city data: `cd web && npx playwright test`).

## How the corners were chosen

One pole per borough whose inventory is maintained (10 boroughs), drawn at random
(`setseed(0.17)`) among poles that are near an intersection (another street within 15 m), carry
at least two signs, and whose signs all parse. For each, Street View was opened about 14 m along
the street from the pole, facing it, and the signs were read as far as the imagery allows.

## What Street View showed

The imagery is 2020 to 2025 and, at the resolution the viewer gives, sign **types, order and
arrows** are usually readable but small text often is not. "Matches" below compares what was
visible with the city's inventory for that pole.

| # | Borough, street | Imagery | Visible on the pole | Matches the inventory |
|---|---|---|---|---|
| 1 | Ahuntsic-Cartierville, Joseph-Lamarche | Oct 2020 | a `\P` sign; below it a sign whose pictogram looks like a plain `P`; text unreadable | partly: the inventory has two `\P` signs. Unresolved |
| 2 | Anjou, Goncourt | May 2021 | `\P` "8h-11h MARDI 1 AVRIL - 1 DÉC" (readable) | the cleaning sign yes; the inventory's `\P EN TOUT TEMPS` (→) on the same pole is not visible (newer, or on the hidden face) |
| 3 | Côte-des-Neiges-NDG, Décarie | Sep 2024 | a `\P` sign above a `P` sign; text unreadable | yes (types and count) |
| 4 | Plateau-Mont-Royal, Garnier | Nov 2022 | two signs, seen edge-on | count only |
| 5 | Sud-Ouest, Allard | Aug 2024 | `\P` above a `P` sign | yes (types) |
| 6 | Mercier-Hochelaga-Maisonneuve, Sherbrooke Est | May 2025 | no-stopping sign "6h-9h LUN. AU VEN." above a `\P` | yes, with the text of the no-stopping sign |
| 7 | Outremont, Place du Vésinet | Oct 2024 | pole hidden by a parked van and trees | not checked |
| 8 | Rosemont-La Petite-Patrie, Brossard | Dec 2020 | two `\P` signs | partly: the inventory has three `\P` signs and a sub-plate |
| 9 | Ville-Marie, Notre-Dame Ouest | Aug 2024 | `\P` "9h-23h" with a ← arrow and a plate below it; a paid-parking sign with a → arrow | yes, arrows included |
| 10 | Villeray-Saint-Michel-Parc-Extension, Foucher | May 2025 | no-stopping sign above a `\P`, next to a stop sign | yes (types) |

So the imagery confirms the sign types on 6 of 10 poles (2, 3, 5, 6, 9, 10), some of the text on 3
(2, 6, 9) and the arrows on 1
(corner 9: the inventory's codes 2 and 3 read ← and → as ADR 4 decodes them). It does not confirm
every word of every sign, and two poles differ from the imagery in the number of signs (1, 8),
which may be changes since the imagery was taken.

## Expected answers

For an ordinary car with no permit, on the curb the pole stands on, at Tue 2027-05-11 08:30 and
13:45, Wed 2027-05-12 12:45, Sat 2027-05-15 10:00 and Tue 2027-01-12 08:30 (out of the
cleaning season). Written from the sign texts; the app's answers had already been printed, so
this is not a blind test.

| # | Signs that apply there | Expected | App |
|---|---|---|---|
| 1 | `\P 12h30-13h30 MERCREDI 1 AVRIL AU 1 DEC` (the Tuesday sign points the other way) | allowed, allowed, **no parking**, allowed, allowed | same |
| 2 | `\P 8h-11h MARDI 1 AVRIL AU 1 DÉC`; `STATIONNEMENT RÉSERVÉ VÉHICULE DE PROMENADE 24H-8H` (an ordinary car may park) | **no parking**, allowed, allowed, allowed, allowed | no parking, then **unknown** (miss) |
| 3 | `\P 8h-9h30 LUN A VEN 1 AVRIL AU 1 DEC`; `P 60 min 09h30-18h LUN. AU VEN.` | no parking, 60 min, 60 min, allowed, allowed | same |
| 4 | `\P 9h-23h EXCEPTE S3R`; `\P 10h-11h MARDI 1 AVRIL AU 1 DEC` | allowed, no parking, no parking, no parking, allowed | same |
| 5 | `\P 8h-9h MARDI VENDREDI 1 AVRIL AU 1 DEC`; `P 60 min 09h-18h LUN.AU SAM.` with `EXCEPTE PERIODE INTERDITE` | no parking, 60 min, 60 min, 60 min, allowed | same |
| 6 | `\A 06h-09h LUN. AU VEN.`; `\P 9h-10h VENDREDI 1 AVRIL AU 1 DEC.` | no stopping, allowed, allowed, allowed, no stopping | same |
| 7 | `P 2h 8h - 22h` (plate: except permit holders); `\P 8h - 12h MARDI 1ER AVRIL - 30 NOV` | no parking, 2 h, 2 h, 2 h, 2 h | same |
| 8 | `\P EN TOUT TEMPS` (→ side of the pole) | no parking at all five times | same |
| 9 | `STATIONNEMENT TARIFÉ` (→); `\P 9h30-10h30 LUNDI JEUDI 1 AVRIL AU 1 DEC` | paid at all five times (and no parking on Thu 10:00, checked separately) | same |
| 10 | `\A EN TOUT TEMPS` (← side of the pole, toward the stop sign) | no stopping at all five times | same |

**Result: 9 of 10 corners give the expected answers at all five times; corner 2 is a miss.** A
sign on the next pole that the parser does not read makes the stretch "unknown" whenever the
cleaning ban is off, where a driver reading it would know an ordinary car may park. The app errs
on the side of "don't know", never "yes", but it is still wrong there. It is listed under known
limitations in the README.

Two answers are only as good as the inventory, since the imagery could not confirm them (corners
4 and 7), and on corner 9 the paid hours come from the sign alone, which gives none: the
paid-parking layer shows the agency's hours and rates for that space.
