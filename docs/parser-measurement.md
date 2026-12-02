## Coverage (all live signs)

- Live signs: 118,971; parsed: 117,236 = **98.5%**
- Distinct texts: 1,414; parsed: 1,293 = 91.4%

| Borough | Signs | Parsed | Coverage |
|---|---|---|---|
| Ahuntsic - Cartierville | 14,101 | 13,938 | 98.8% |
| Ville-Marie | 13,603 | 13,375 | 98.3% |
| Mercier - Hochelaga-Maisonneuve | 13,250 | 13,169 | 99.4% |
| Le Plateau-Mont-Royal | 12,821 | 12,742 | 99.4% |
| Rosemont - La Petite-Patrie | 11,726 | 11,269 | 96.1% |
| Côte-des-Neiges - Notre-Dame-de-Grâce | 10,864 | 10,795 | 99.4% |
| Le Sud-Ouest | 10,488 | 10,429 | 99.4% |
| Rivière-des-Prairies - Pointe-aux-Trembles | 10,328 | 10,189 | 98.7% |
| Villeray - Saint-Michel - Parc-Extension | 9,609 | 9,553 | 99.4% |
| Anjou | 3,955 | 3,755 | 94.9% |
| Outremont | 3,753 | 3,710 | 98.9% |
| Saint-Laurent | 1,367 | 1,349 | 98.7% |
| Saint-Léonard | 1,088 | 1,082 | 99.4% |
| Montréal-Nord | 940 | 936 | 99.6% |
| Lachine | 840 | 715 | 85.1% |
| L'Île-Bizard - Sainte-Geneviève | 90 | 84 | 93.3% |
| (none) | 88 | 86 | 97.7% |
| Verdun | 26 | 26 | 100.0% |
| LaSalle | 17 | 17 | 100.0% |
| Pierrefonds - Roxboro | 17 | 17 | 100.0% |

| Stratum | Signs | Parsed | Coverage |
|---|---|---|---|
| street_cleaning | 44,022 | 43,876 | 99.7% |
| no_stopping | 25,651 | 25,446 | 99.2% |
| no_parking_except | 21,094 | 20,671 | 98.0% |
| no_parking_always | 13,806 | 13,600 | 98.5% |
| parking | 6,572 | 6,478 | 98.6% |
| no_parking_timed | 5,748 | 5,307 | 92.3% |
| other | 2,078 | 1,858 | 89.4% |

### Why signs do not parse

| Reason | Signs |
|---|---|
| unknown words | 1,432 |
| grammar | 141 |
| conflict: EXCEPTE/RESERVE without a user class | 140 |
| conflict: user class without EXCEPTE/RESERVE | 16 |
| conflict: SEULEMENT without a user class | 6 |

### Most common unparsed texts

| Text | Signs | Reason |
|---|---|---|
| `\P ENTRETIEN (ORANGE) 07h-19h ou 19h-07h (flexible)` | 372 | unknown words: ENTRETIEN ORANGE OU FLEXIBLE |
| `\A POMPIER URGENCE` | 123 | unknown words: POMPIER URGENCE |
| `\P AUX REMORQUES` | 78 | unknown words: AUX REMORQUES |
| `\P EXCEPTE VEHICULES D'URGENCE` | 57 | unknown words: VEHICULES D'URGENCE |
| `Règlement 1333 Stationnement` | 54 | unknown words: REGLEMENT STATIONNEMENT |
| `\A VÉHICULES DE PLUS DE 2,3M` | 49 | unknown words: VEHICULES PLUS M |
| `\P EXCEPTE EMPLOYES DE L'EDIFICE` | 45 | unknown words: EMPLOYES L'EDIFICE |
| `A 10h30-14h EXCEPTÉ LIVRAISON (silhouette)` | 44 | grammar: UnexpectedToken |
| `\P 7H-23H AU CLIGNOTANT` | 42 | unknown words: CLIGNOTANT |
| `\P AUX AUTOBUS` | 38 | unknown words: AUX |
| `\P 6h30-7h30 LUNDI JEUDI 1 AVIL AU 1 DEC` | 35 | unknown words: AVIL |
| `\P EXCEPTE SERVICE D'INCENDIE` | 35 | unknown words: SERVICE D'INCENDIE |
| `\P 19h30-20h30 LUNDRI 1 AVRIL AU 1 DEC` | 34 | unknown words: LUNDRI |
| `\P CARAVANE  HABITATION MOTORISEE  VEHICULE RECREATIF` | 33 | unknown words: CARAVANE HABITATION MOTORISEE VEHICULE RECREATIF |
| `\P (FLÈCHE SEULEMENT)` | 31 | unknown words: FLECHE |
| `P EN FILE` | 28 | unknown words: EN FILE |
| `\P EXCEPTE 09h-17h MARDI` | 28 | conflict: EXCEPTE/RESERVE without a user class |
| `\P EXCEPTE 09h-17h LUN. ET JEU.` | 27 | conflict: EXCEPTE/RESERVE without a user class |
| `STAT MUNICIPAL - 48H` | 25 | unknown words: STAT MUNICIPAL 48H |
| `\P EXCEPTE 8h - 12h MERCREDI 1er AVRIL - 30 NOV` | 25 | conflict: EXCEPTE/RESERVE without a user class |
| `\P EXCEPTÉ CORPS DIPLOMATIQUE` | 22 | unknown words: CORPS DIPLOMATIQUE |
| `\P EXCEPTE GARDERIE 15 min` | 21 | grammar: UnexpectedToken |
| `\P EXCEPTE AIRE D'ATTENTE` | 20 | unknown words: AIRE D'ATTENTE |
| `\P EXCEPTE VISITEURS POSTE DE POLICE` | 20 | unknown words: VISITEURS POSTE POLICE |
| `STATIONNEMENT RESERVE AUX USAGERS DE L'ARENA - REMORQUAGE A VOS FRAIS` | 18 | unknown words: STATIONNEMENT USAGERS L'ARENA REMORQUAGE VOS FRAIS |

## Precision: held-out sample (never seen while writing the parser)

- Sample signs: 147; parsed: 109 (74.1% sample coverage)
- Parsed and equal to the label: 109 of 109 signs = **100.0%** (95% Wilson interval 96.6-100.0%); by distinct text 90 of 90
- Labelled not expressible: 24; correctly left unparsed: 24
- Expressible but left unparsed: 14

| Stratum | Sample | Parsed | Correct | Precision |
|---|---|---|---|---|
| no_parking_always | 22 | 4 | 4 | 100.0% |
| no_parking_except | 22 | 17 | 17 | 100.0% |
| no_parking_timed | 22 | 20 | 20 | 100.0% |
| no_stopping | 22 | 20 | 20 | 100.0% |
| other | 15 | 6 | 6 | 100.0% |
| parking | 22 | 20 | 20 | 100.0% |
| street_cleaning | 22 | 22 | 22 | 100.0% |

| Borough | Sample | Parsed | Correct | Precision |
|---|---|---|---|---|
| (none) | 1 | 0 | 0 | n/a |
| Ahuntsic - Cartierville | 10 | 7 | 7 | 100.0% |
| Anjou | 13 | 8 | 8 | 100.0% |
| Côte-des-Neiges - Notre-Dame-de-Grâce | 10 | 8 | 8 | 100.0% |
| L'Île-Bizard - Sainte-Geneviève | 3 | 0 | 0 | n/a |
| Lachine | 7 | 5 | 5 | 100.0% |
| Le Plateau-Mont-Royal | 12 | 8 | 8 | 100.0% |
| Le Sud-Ouest | 11 | 11 | 11 | 100.0% |
| Mercier - Hochelaga-Maisonneuve | 12 | 7 | 7 | 100.0% |
| Montréal-Nord | 5 | 4 | 4 | 100.0% |
| Outremont | 8 | 8 | 8 | 100.0% |
| Rivière-des-Prairies - Pointe-aux-Trembles | 10 | 8 | 8 | 100.0% |
| Rosemont - La Petite-Patrie | 13 | 8 | 8 | 100.0% |
| Saint-Laurent | 7 | 6 | 6 | 100.0% |
| Saint-Léonard | 6 | 5 | 5 | 100.0% |
| Ville-Marie | 12 | 9 | 9 | 100.0% |
| Villeray - Saint-Michel - Parc-Extension | 7 | 7 | 7 | 100.0% |

## Precision over all parsed live signs (estimate)

- Parsed live signs whose text is in the dev labels: 70,934 (60.5%); right: 70,934 (exact, every one checked)
- The other 46,302 parsed live signs: held-out precision of their stratum applied
- Estimate: **100.0%** of parsed live signs right
- Floor, with the held-out part at its 95% Wilson lower bound (96.6%): 98.7%

## Precision: dev sample (the parser was written against it)

- Sample signs: 300; parsed: 282 (94.0% sample coverage)
- Parsed and equal to the label: 282 of 282 signs = **100.0%** (95% Wilson interval 98.7-100.0%); by distinct text 141 of 141
- Labelled not expressible: 18; correctly left unparsed: 18
- Expressible but left unparsed: 0

| Stratum | Sample | Parsed | Correct | Precision |
|---|---|---|---|---|
| no_parking_always | 45 | 44 | 44 | 100.0% |
| no_parking_except | 45 | 45 | 45 | 100.0% |
| no_parking_timed | 45 | 42 | 42 | 100.0% |
| no_stopping | 45 | 44 | 44 | 100.0% |
| other | 30 | 18 | 18 | 100.0% |
| parking | 45 | 45 | 45 | 100.0% |
| street_cleaning | 45 | 44 | 44 | 100.0% |

| Borough | Sample | Parsed | Correct | Precision |
|---|---|---|---|---|
| (none) | 11 | 10 | 10 | 100.0% |
| Ahuntsic - Cartierville | 15 | 14 | 14 | 100.0% |
| Anjou | 20 | 16 | 16 | 100.0% |
| Côte-des-Neiges - Notre-Dame-de-Grâce | 17 | 17 | 17 | 100.0% |
| L'Île-Bizard - Sainte-Geneviève | 14 | 13 | 13 | 100.0% |
| LaSalle | 9 | 9 | 9 | 100.0% |
| Lachine | 17 | 13 | 13 | 100.0% |
| Le Plateau-Mont-Royal | 18 | 18 | 18 | 100.0% |
| Le Sud-Ouest | 14 | 14 | 14 | 100.0% |
| Mercier - Hochelaga-Maisonneuve | 16 | 16 | 16 | 100.0% |
| Montréal-Nord | 16 | 16 | 16 | 100.0% |
| Outremont | 17 | 17 | 17 | 100.0% |
| Pierrefonds - Roxboro | 8 | 8 | 8 | 100.0% |
| Rivière-des-Prairies - Pointe-aux-Trembles | 19 | 16 | 16 | 100.0% |
| Rosemont - La Petite-Patrie | 15 | 13 | 13 | 100.0% |
| Saint-Laurent | 19 | 19 | 19 | 100.0% |
| Saint-Léonard | 16 | 16 | 16 | 100.0% |
| Verdun | 6 | 6 | 6 | 100.0% |
| Ville-Marie | 15 | 15 | 15 | 100.0% |
| Villeray - Saint-Michel - Parc-Extension | 18 | 16 | 16 | 100.0% |

