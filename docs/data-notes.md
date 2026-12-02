# Data notes (Phase 1)

What the open datasets actually contain, measured on the files downloaded on **2026-12-02 (UTC)**
and staged into PostGIS. Every number here comes from one of two scripts, so it can be re-measured
after any reload:

- `uv run python scripts/explore_raw.py` reads the raw files through the loader's own validation
  step (so it describes exactly what gets staged);
- `scripts/measure_staging.sql` runs the spatial measurements on a staged database
  (`make measure` runs both against the local database).

The data changes daily, so re-running the scripts later will give slightly different numbers.

## Sources, licences and dates

All four datasets are on [donnees.montreal.ca](https://donnees.montreal.ca) under
**CC BY 4.0**. Checked on 2026-12-02: the licence matches the prompt. The paid-parking dataset
also asks that the source be credited as **Agence de mobilité durable**, not the city.

| Dataset (portal name) | Files used | Publisher | Portal update frequency | Portal timestamp of the file used |
|---|---|---|---|---|
| Signalisation (stationnement sur rue) | `signalisation_stationnement.csv` (31.4 MB) | Ville de Montréal | daily | 2026-12-02 00:09 UTC |
| same dataset, *codification RPA* | `signalisation-codification-rpa.csv` (0.2 MB) | Ville de Montréal | (not updated) | **2020-07-27** |
| Poteaux de signalisation | `poteaux-de-signalisation.csv` (11.5 MB) | Ville de Montréal | daily | 2026-12-02 00:09 UTC |
| Géobase - réseau routier | `geobase.json` (43.2 MB, GeoJSON) | Ville de Montréal | weekly | 2026-11-26 14:20 UTC |
| Stationnements municipaux tarifés, sur rue et hors rue | 8 CSV files (`Places`, `Reglementations`, …) | Agence de mobilité durable | irregular | export date in `DateExportation.csv`: **2026-11-25** |

Attribution text for the UI and README: *"Contains data from the Ville de Montréal and the Agence
de mobilité durable, licensed under CC BY 4.0."*

Not downloaded in Phase 1: the sign images ZIP (2016) and the visual sign catalogue PDF (2017),
which Phase 4 needs for the "source signs" view; the GeoJSON/Shapefile copies of the sign and
pole files (the CSVs carry the same coordinates); Planif-Neige (needs a token: not requested).

### Things the prompt has slightly out of date

- **Île-Bizard–Sainte-Geneviève is not empty.** The portal still says "aucune donnée", but the
  sign file has 96 rows there (90 live). It is still near-empty: 0.4 live signs per km of curb.
- Python: the current stable release is **3.14** (3.14.5); 3.15 is in beta. The repo pins 3.14
  and declares `>=3.13`.

## Signalisation (parking signs)

**145,316 rows, 21 columns.** A row is one sign (`PANNEAU_ID_PAN`) on one pole
(`POTEAU_ID_POT`) at one position (`POSITION_POP`, top to bottom), with the last action taken on
it. The file mixes current and historical signs; `DESCRIPTION_REP` says which is which:

| `DESCRIPTION_REP` | rows | share |
|---|---|---|
| Réel (installed now) | 118,971 | 81.9 % |
| Enlevé (removed) | 12,478 | 8.6 % |
| En conception (planned) | 8,085 | 5.6 % |
| Archive | 5,782 | 4.0 % |

**Only `Réel` rows describe the street today.** Everything below says "live" for them.

- Live: 118,971 rows, 118,946 distinct sign ids (45 live rows share a sign id with another live
  row), on **89,453 distinct poles**.
- Across all statuses there are only 137,051 distinct sign ids: removed signs reappear once per
  action (e.g. "Installer" in 2014, then "Corr.: Enlever" in 2023).
- Signs per live pole: 1 sign on 64,480 poles, 2 on 20,767, 3 on 3,934, 4+ on 272.
- Category: 99.7 % `STATIONNEMENT`, 290 `STAT-$` (paid), 28 `STAT. HORS RUE`.
- Last action on live signs: `Aucune` 33.9 %, `Installer` 30.3 %, `Corr.: Installer` 19.5 %,
  `Corr.: Aucune` 7.5 %, `Changer` 5.5 %, `Redresser` 3.2 %; 19 live signs whose last action is
  a removal (`Enlever` / `Corr.: Enlever`).

### Coordinates

- `Longitude`/`Latitude` are WGS84 (EPSG:4326); `X`/`Y` are NAD83 / **MTM zone 8 (EPSG:32188)**,
  metres. They are the pole's position (all signs on a pole share it).
- The two agree: reprojecting lon/lat to EPSG:32188 lands within **0.068 m** of the given X/Y for
  every live sign (median 0.037 m). The loader keeps both and uses EPSG:32188 for distances.
- No missing or zero coordinates; all inside lon −73.94…−73.48, lat 45.43…45.70.

### Codes and texts (`CODE_RPA`, `DESCRIPTION_RPA`)

Live signs use **1,426 distinct codes** (1,414 distinct texts). The distribution is very skewed:

| codes | share of live signs covered |
|---|---|
| 24 | 50 % |
| 139 | 80 % |
| 287 | 90 % |
| 476 | 95 % |
| 914 | 99 % |

The 15 most common:

| `CODE_RPA` | `DESCRIPTION_RPA` | live signs | share |
|---|---|---|---|
| AD-TT | `\A EN TOUT TEMPS` | 19,647 | 16.5 % |
| SD-TT | `\P EN TOUT TEMPS` | 12,424 | 10.4 % |
| R-PF | `\P 9h-23h EXCEPTE S3R` | 5,997 | 5.0 % |
| R-TD | `\P EXCEPTE HANDICAPES (PICTO)` | 2,635 | 2.2 % |
| R-QG | `\P (EN TOUT TEMPS) EXCEPTE S3R` | 2,111 | 1.8 % |
| R-PD | `\P 9h-21h EXCEPTE S3R` | 1,449 | 1.2 % |
| R-PE | `\P 9h-21h LUN A VEN EXCEPTE S3R` | 1,313 | 1.1 % |
| RD-TB | `\P EXCEPTE PICTOGRAMME VOITURE ELECTRIQUE - EN RECHARGE` | 1,156 | 1.0 % |
| SU-AE-A | `\P 8h30-11h30 MERCREDI 1 AVRIL AU 1 DEC` | 1,055 | 0.9 % |
| SU-AB-A | `\P 8h30-11h30 LUNDI 1AVRIL AU 1DEC` | 1,042 | 0.9 % |
| SD-TC | `\P DEUX COTES` | 980 | 0.8 % |
| OUT-SRV-10 | `PANONCEAU EXCEPTÉ DETENTEURS DE PERMIS SECTEUR XX` | 892 | 0.7 % |
| OUT-SPH-11 | `P 2h 8h - 22h` | 866 | 0.7 % |
| SU-PH-A | `\P 12h30-15h30 JEUDI 1 AVRIL AU 1 DEC` | 845 | 0.7 % |
| RD-TT | `\P EXCEPTE HANDICAPES DEBARCADERE SEULEMENT` | 803 | 0.7 % |

How the text is written (first token of live texts):

| first token | reading (to confirm against the city's sign catalogue PDF) | share |
|---|---|---|
| `\P` | "P" with a slash: **no parking** | 70.2 % |
| `\A` | stop sign shape with a slash: **no stopping** | 21.5 % |
| `P` | **parking allowed**, usually time-limited (`P 2h 8h - 22h`) | 5.5 % |
| `PANONCEAU` | a sub-plate that modifies the sign above it | 0.8 % |
| `\\P`, `\p`, `\p13h` | typing variants of `\P` | 1.0 % |
| other (`8H`, `STATIONNEMENT`, `Règlement`, `ARRÊT`, `HORAIRE`, …) | free text | ≈ 1 % |

Features that the parser will have to handle (share of live signs whose text matches):

| feature | live signs | share |
|---|---|---|
| a time range such as `9h-17h` | 72,241 | 60.7 % |
| seasonal `1 AVRIL AU 1 DEC` (street cleaning), in several spellings | 41,694 | 35.0 % |
| `EN TOUT TEMPS` (at all times) | 34,803 | 29.3 % |
| `EXCEPTE`/`EXCEPTÉ` (exemptions) | 22,171 | 18.6 % |
| `S3R` (resident-permit exemption) | 13,668 | 11.5 % |
| a maximum duration (`P 2h`, `P 60 min`) | 4,921 | 4.1 % |
| handicapped-parking wording | 3,605 | 3.0 % |
| other month names (other seasons) | 2,299 | 1.9 % |

Spelling varies for the same meaning: `1 AVRIL AU 1 DEC`, `1AVRIL AU 1DEC`, `1 AVRIL AU 1 DEC.`;
weekdays as `LUNDI`, `LUN`, `LUN.`; ranges as `LUN A VEN`, `LUN. AU VEN.`; times as `9h`, `09h`,
`9H`, `9-23h`, `8h - 22h`. Sub-plates (`PANONCEAU …`) only make sense together with the sign
above them on the same pole, so the parser must work per pole, not per row.

The code prefix groups signs loosely (`SU` 31.3 %, `AD` 17.0 %, `R` 14.6 %, `SD` 13.4 %, `AV`
3.9 %, `SB` 3.3 %, `OUT` 2.5 %, …) and some prefixes are borough-specific (`ANJ`, `LAC`, `OUT`).
The prefix is not documented, so the parser should read the text, not the code.

### The RPA code table is stale

`signalisation-codification-rpa.csv` (3,982 codes) was last updated in **2020**. Compared with the
live sign file:

- 2,571 live signs (250 RPA ids, e.g. `ANJ-20`, `AV-JL`) use an id that is **not in the table**;
- 65,856 live signs (699 ids) carry **different wording** than the table for the same id, e.g.
  `\P 09h30-10h30 MAR. JEU. 1 AVRIL AU 1 DEC.` in the table vs
  `\P 9h30-10h30 MARDI JEUDI 1 AVRIL AU 1 DEC` in the sign file; 195 have a different code.

Decision: **the sign file's own `DESCRIPTION_RPA` is the text the parser reads**. The table is
staged for reference only.

### Other field quirks

- `FLECHE_PAN` (arrow) is **not documented** in the data dictionary. Live values: 0 (70,373),
  3 (23,963), 2 (23,603), 8 (959), and rare 22, 10, 11, 5, 1 (73 together). The working
  hypothesis is 0 = no arrow, 2 = left, 3 = right, 8 = both ways (2 and 3 are almost equally
  common, as left and right arrows should be), but it is unverified: Phase 3 checks it on known
  corners against Street View before any curb stretch depends on it.
- `PAS_SUR_RUE` ("not on the street") is described in the dictionary as "indicates whether the
  pole is on the street", i.e. the opposite. It is `1` on 1,272 live signs and empty otherwise.
- `TOPONYME_PAN` is set on 773 live signs and holds coordinate- or id-like strings
  (`290866.72----5033368.28`, `208747---2`), not street names.
- Placeholder dates: the earliest live `DATE_CONCEPTION_POT` is 1969-12-31 (a Unix epoch default)
  and the earliest `DATE_EXECUTION_ACT` is year 0010. Dates are kept as published.
- `NOM_ARROND` is empty on 117 rows (88 live), and borough names are spelled differently from the
  Géobase (`Ahuntsic - Cartierville` vs `Ahuntsic-Cartierville`): join on the name with spaces
  around hyphens removed.

## Coverage per borough

Live signs per kilometre of curb, where curb length is both sides of every Géobase segment of
classes 0, 5, 6 and 7 (local streets to main arteries) whose side lies in the borough. The last
column is the most recent action date on a live sign in that borough.

| Borough | live signs | live poles | curb km | live signs per curb km | latest action |
|---|---|---|---|---|---|
| Le Plateau-Mont-Royal | 12,821 | 7,779 | 291 | 44.1 | 2026-11-28 |
| Outremont | 3,753 | 1,680 | 93 | 40.3 | 2026-09-02 |
| Ville-Marie | 13,603 | 9,437 | 448 | 30.4 | 2026-12-01 |
| Le Sud-Ouest | 10,488 | 7,989 | 369 | 28.4 | 2026-11-26 |
| Rosemont-La Petite-Patrie | 11,726 | 8,343 | 457 | 25.7 | 2026-12-01 |
| Ahuntsic-Cartierville | 14,101 | 11,027 | 644 | 21.9 | 2026-12-01 |
| Mercier-Hochelaga-Maisonneuve | 13,250 | 10,442 | 618 | 21.4 | 2026-12-01 |
| Côte-des-Neiges-Notre-Dame-de-Grâce | 10,864 | 8,491 | 510 | 21.3 | 2026-12-01 |
| Villeray-Saint-Michel-Parc-Extension | 9,609 | 7,606 | 468 | 20.5 | 2026-12-01 |
| Anjou | 3,955 | 3,462 | 285 | 13.9 | 2026-12-01 |
| Rivière-des-Prairies-Pointe-aux-Trembles | 10,328 | 9,264 | 832 | 12.4 | 2026-12-01 |
| Saint-Léonard | 1,088 | 1,065 | 369 | 2.9 | 2020-12-23 |
| Lachine | 840 | 682 | 285 | 2.9 | 2026-11-12 |
| Montréal-Nord | 940 | 869 | 364 | 2.6 | 2026-10-14 |
| Saint-Laurent | 1,367 | 1,124 | 745 | 1.8 | 2017-07-04 |
| L'Île-Bizard-Sainte-Geneviève | 90 | 85 | 214 | 0.4 | 2021-08-07 |
| Verdun | 26 | 15 | 226 | 0.1 | 2025-11-03 |
| LaSalle | 17 | 13 | 379 | 0.0 | 2026-10-13 |
| Pierrefonds-Roxboro | 17 | 16 | 523 | 0.0 | 2025-08-21 |
| (no borough) | 88 | 64 | – | – | 2026-07-06 |

Reading: 11 boroughs are maintained (12+ signs per curb km and edits this year); **8 are close
to empty** and two of those (Saint-Léonard, Saint-Laurent) have not been edited in years. In
those boroughs a "no sign found" answer means "no data", not "no restriction", and the UI must say
so. Signs per curb km is a coverage *indicator*, not a completeness measure: a quiet residential
borough legitimately has fewer signs than downtown.

The Géobase also covers the agglomeration's other cities (Westmount, Mont-Royal, Dorval, …):
10,174 of its 48,057 segments have no borough on either side. The sign data has none of them.

## Poteaux de signalisation (poles)

**187,640 poles** (traffic and parking), unique `POTEAU_ID_POT`, WGS84 lon/lat only (no MTM8).
Design dates 2010-01-05 to 2026-12-01. `PAS_SUR_RUE` set on 1,492.

- Of the 89,453 poles carrying a live parking sign, **6,522 are missing from the pole file**.
  Where a pole is in both files, version and coordinates are identical. So the pole file adds
  nothing the sign file does not already have for parking: the loader stages it, but snapping
  should take positions from the sign file.

## Géobase (street segments)

**48,057 segments**, all `LineString` in WGS84, ids 1,010,001–4,019,423 (the Montréal range per
the dictionary). Digitised in the direction of increasing civic numbers, so "left" and "right"
(`*_GCH`, `*_DRT`) are relative to that direction.

| `CLASSE` | meaning | segments |
|---|---|---|
| 0 | local street | 29,216 |
| 5 | collector | 6,921 |
| 6 | secondary artery | 4,546 |
| 7 | main artery | 3,888 |
| 8 | highway | 2,127 |
| 4 | private | 1,117 |
| 1, 2, 3, 9 | footpaths, business places, quays, planned | 242 |

`SENS_CIR`: two-way 57.0 %, one-way with digitising direction 22.0 %, against it 20.9 %.
`POSITION`: 96.4 % at ground level (5); the rest are bridges, overpasses, underpasses, tunnels
(snapping must ignore non-ground segments or it will attach a curb sign to an overpass).

## Paid parking (Agence de mobilité durable)

Eight CSV files, **not all in the same encoding**: `Places.csv`, `ReglementationPeriode.csv`,
`BornesSurRue.csv` and `BornesHorsRue.csv` are Windows-1252; the others are UTF-8. The loader
detects this per file.

- `Places`: **20,326 paid spaces**, all `sStatut = 1`; 289 for disabled permit holders; `sType` 73.5 %
  "Double", 26.5 % "Simple" (meaning undocumented in the CSV); 91.7 % on-street (`S`) vs 8.3 % off-street lots (`H`); 95.5 %
  pay-and-leave, 4.5 % "Parcojour". Hourly rate in **cents**: 425 (50.0 %), 250 (24.0 %),
  350 (9.2 %), 275 (6.5 %), …
- `Reglementations`: 685 codes; type `I` 532, `R` 38, `U` 37, `Q` 23, others ≤ 14. Seasons are
  `DDMM` strings: `0101`–`3112` (328 codes), `0104`–`0112` (247, the same April–December season
  as street cleaning), a few others. The type letters are explained in the publisher's PDF
  (`DescriptionDonneesOuvertes.pdf`), to read in Phase 5.
- `EmplacementReglementation`: 90,595 place↔regulation links; **459 point to a place that is not
  in `Places`**.
- `ReglementationPeriode` (793) → `Periodes` (671 time windows with weekday flags): all keys
  resolve.
- Meter files contain **test and inventory entries**: an id `passport`, `BORNE TEST` zones,
  lots named `Terrain 7777 TI` / `8888 Inventaire` / `9999`, 7 on-street and 17 off-street
  meters at 0,0, exact duplicate rows, and an end time of `24:00:00`. Staged as published
  (geometry NULL at 0,0); the paid layer must filter them.
- Paid places sit a median 10.8 m from the nearest live sign pole (90th percentile 53.3 m).
- There is **no real-time availability** in this dataset or anywhere public: the app shows where
  parking is paid and what it costs, never whether a space is free.

## How poles, signs and streets will be linked

1. **Sign → pole**: by `POTEAU_ID_POT` within the sign file itself (live rows only). Not through
   the pole file, which lacks 6,522 of the live parking poles.
2. **Signs on a pole → rules**: parse per pole, top to bottom by `POSITION_POP`, so a
   `PANONCEAU` sub-plate is attached to the sign above it.
3. **Pole → street segment** (Phase 3), in EPSG:32188 metres, ground-level segments of classes
   0/5/6/7 only. Measured on live sign poles against all segments:
   - distance to the nearest centre line: median **6.9 m**, 90th percentile 9.2 m,
     99th percentile 24.4 m; 84,263 poles (94.2 %) within 10 m, 88,706 (99.2 %) within 30 m,
     323 farther than 50 m;
   - segments within 15 m: exactly one for 70,599 poles (78.9 %), two or more for 17,527
     (19.6 %, mostly near intersections), none for 1,327. The ambiguous ones need a tie-breaker
     (the street name is not on the sign, so: the segment whose direction is parallel to the
     sign's arrow axis, then the nearest);
   - side of the street: the sign of the cross product between the segment's direction and the
     pole, relative to the digitising direction: left 44,210, right 44,188, beyond a segment end
     308, nothing within 30 m 747.
4. **Curb stretch**: position along the segment from `ST_LineLocatePoint`, then the arrow
   (`FLECHE_PAN`, once its codes are confirmed) says whether the rule applies before, after or on
   both sides of the pole, up to the next pole on the same side carrying the same sign.

## What the loader does with all this (Phase 1)

`mtl-parking-loader all` (or `make load`) downloads every file through the CKAN API (by resource
id, so moved URLs are followed), validates each one (exact headers, types, required values,
unique keys, Montréal bounding box, a minimum row count per file so a truncated download fails),
applies the migrations, and replaces all staging tables **in one transaction**. If anything fails,
the previous load stays in place and the failed run is recorded in `meta.load_run`. Rows are
staged as published (removed and planned signs included, typed, with derived geometry); choosing
live signs, snapping and parsing are later phases.

Measured on the homelab Mac (OrbStack): a full `all` run took 96 s, of which about 88 s was
downloading; validating and staging the files already on disk took 6.9–8.1 s. The staged
database is 154 MB on the homelab's shared Postgres.
