# Gaps in the data, and what the portal has to fill them

A review of every dataset on [donnees.montreal.ca](https://donnees.montreal.ca) (451 listed on
2026-12-02, through the portal's CKAN API: `package_list`, `package_search`, `package_show`),
looking for anything that changes where and when a car may park. Numbers below were measured on
that day's files; "not measured" means only the metadata or the first rows were read.

## 1. Parking sub-plates filed with the road signs (changes verdicts) — loaded

**Done in build 8:** the loader stages this file and the build merges its 11,431 plates on
parking poles; see `docs/phase3-report.md`, "Sub-plates from the road-sign file".

The road-sign dataset, *Signalisation routière (excluant le stationnement)* (59 MB, daily),
holds **12,790 live parking plates** (`DESCRIPTION_CAT = STAT-PANONCEAUX` and similar), and
12,609 of them are on poles that also carry parking signs. The parking file this project loads
has only 1,525 plates. The most common ones:

| Plate | Live |
|---|---|
| `PANONCEAU EXCEPTE PERIODE INTERDITE` | 4,477 |
| `PANONCEAU ZONE DE REMORQUAGE` | 2,111 |
| `PANONCEAU - EXCEPTE VEHICULES MUNIS D'UN PERMIS` | 998 |
| `PANONCEAU NOUVELLE SIGNALISATION POUR PANNEAUX STATIONNEMENT` | 990 |
| `PANONCEAU DEBARCADERE SEULEMENT` | 389 |
| `PANONCEAU 1 AVRIL AU 1 DEC.` | 316 |
| `PANONCEAU 20 AOÛT AU 30 JUIN` | 285 |
| `PANONCEAU LIVRAISON SEULEMENT` | 238 |
| `PANONCEAU 1 DEC. AU 1 AVRIL` | 205 |
| `PANONCEAU EXCEPTE AUTOBUS SCOLAIRE` | 190 |

A season plate under `\P 8h-9h` means the ban only applies in season; without it the engine
applies it all year. A permit plate exempts residents. These plates had to be loaded and merged like
the others (same columns, same pole ids), and the parser needed their vocabulary. The Phase 2
held-out sample is spent, so no precision is claimed on them (a hand-labelled census is used as
a regression test instead).

## 2. Curb sides: Géobase double (better geometry and a join key)

*Géobase double* (weekly) has one line per street side with `COTE_RUE_ID`, `ID_TRC` and `COTE`
(Gauche/Droite), approximating the curb. The project computes the side itself and draws a 4 m
offset. The paid-space check says the computed side is right (ADR 4: 4.5% agreement with the
opposite curb), so the gain is elsewhere: `COTE_RUE_ID` is the key used by Planif-Neige and by
the delivery-zone dataset below. *Géobase - pôles* gives one point per side, and *Actifs de
voirie - trottoir* has real sidewalk and curb polygons (not measured).

## 3. Rules that apply without a sign

Québec's government page on stopping restrictions (updated 2026-07-13) forbids stopping without
any sign **within 3 m of a fire hydrant**, in an intersection, on a pedestrian or cyclist
crossing, on a sidewalk, in front of an accessible curb ramp, and in a few other places. It gives
no distance for intersections, stop signs or bus stops, so none is assumed here.

- *Bornes d'incendie* (12 MB, weekly; the portal warns it is only updated yearly): hydrant
  points with an active/abandoned status. That is enough for a 3 m no-stopping zone on the nearest
  curb. The engine has nothing for this today.

## 4. Reserved spaces that the sign inventory under-reports

The paid-space check found taxi, motorcycle, delivery, electric-vehicle and coach spaces among
the disagreements. Dedicated datasets exist:

| Dataset | Publisher, frequency | What it gives |
|---|---|---|
| *Aires de livraison sur rue* | City, annual | Delivery zones with `COT_RUE_ID`, `ID_TRC`, `CODE_RPA`, days, hours and length band: a second curb-level record, not limited to paid streets, so a second cross-check |
| *Postes d'attente de taxi* | Agence, daily | Taxi stands: point, number of places, hours |
| *Stationnements pour autocars touristiques* | Agence, irregular | Coach parking and drop-off zones, hours, capacity |
| *Bornes de recharge publiques* | City, monthly | EV chargers, with `sur rue` placement |
| *Espaces de stationnement des VNILSSA* | City, 2019 | Scooter/bike-share parking spaces (old) |

## 5. Temporary restrictions (not in any sign file)

| Dataset | Frequency | What it gives |
|---|---|---|
| *Entraves et travaux en cours* | daily | Road works with `streetimpacttype` such as "Voie de stationnement obstruée", the street and its from/to cross streets; JSON with more detail |
| *Permis et autorisations de tournage* | monthly | Film-shoot permits: dates, hours, affected street ranges as text, reason (e.g. "Stationnement pour véhicules de production") |
| *Déneigement des rues* (Planif-Neige API) | live in winter | Snow-loading no-parking per curb side; needs a token (**not requested: needs your OK**) |
| *Stationnements gratuits et payants (déneigement)* | annual | Lots open for free parking during snow removal |
| *Entraves à la circulation en temps réel* (CIFS) | continuous | Resource files dated 2022 on the portal; not checked further |

## 6. Freshness and validation

- *Ordres de travail émis pour la signalisation routière* (14 MB, daily): sign work orders and
  their status per borough. Pending orders could flag stretches whose signs are about to change.
- *Remorquages de véhicules gênants* (126 MB, daily since 2015): tows with place, time and
  reason, mostly snow removal and works. They show temporary bans, not the permanent signs, so
  they are not a check on the curb rules.
- *Limites administratives* (daily): borough polygons for the data-quality page.
- Sign images (ZIP, 2016) and catalogue (PDF, 2017) in the parking dataset: needed for "source
  signs with their official images" (Phase 4).

## 7. Resident permit sectors

- *Vignettes de stationnement* (weekly): every SRRR permit sold since 2007 (890,604 rows, 238
  sectors in 16 boroughs, median price $163 in 2026). `NO_PERMIS` is the sector number followed
  by what has the shape of a Québec licence plate (`A99AAA` 535,219 rows, `999AAA` 228,570), and
  the same plate repeats across years. **This project does not load or commit it**; at most a
  per-sector count without plates.
- It has no geometry. The signs say `EXCEPTE S3R` without the sector. A zone-outline dataset
  ("Stationnement sur rue réservé aux résidents") is listed on Données Québec, possibly from
  2017; it is not on donnees.montreal.ca today.

## Related work

The portal lists a *Carte CurbLR de Montréal* (2023, built with SharedStreets' Curb Map from the
same sign data, exporting the CurbLR standard). This project differs in parsing the sign text
into rules, answering for a moment and a driver, and measuring itself against a second source.
