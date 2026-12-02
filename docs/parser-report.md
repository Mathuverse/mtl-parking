# Sign parser: coverage and precision

Measured 2026-12-02 on the 2026-12-02 download, parser at commit `f94a6f7`.
Regenerate the full tables with `make measure-parser` (writes
[parser-measurement.md](parser-measurement.md)). Design: [ADR 3](adr/0003-sign-parser-tokenizer-plus-lark.md).

## Headline

| | Value | How |
|---|---|---|
| **Coverage** | **98.5%** of live signs (117,162 of 118,971) | every live sign (`Réel`) parsed; a sign counts if its text gives a rule |
| Coverage by distinct text | 91.1% (1,288 of 1,414) | the long tail is one-off free text |
| **Precision, held-out** | **107 of 107** parsed signs right (88 of 88 texts); 95% Wilson interval **96.5–100%** | 147 signs the parser never saw, labelled blind (parser frozen at `f94a6f7`; a later change made 2 more parse, both right, and the sample is no longer blind: `tests/fixtures/labelled/README.md`) |
| Precision over all parsed live signs | point estimate 100%; **floor 98.6%** | exact for the 60.5% of parsed signs whose text is in the dev labels, held-out lower bound for the rest |
| Refusals on not-expressible signs | 24 of 24 (held-out), 18 of 18 (dev) | signs labelled `null` must stay unparsed |

The parser makes no mistakes that these samples can see; when it does not understand a sign it
says so. The price is coverage on rare texts: on the held-out sample, 16 of 123 expressible signs
were refused (unknown words such as `OBLIGATOIRE`, `PERSONNE HANDICAPEE`, `CORPS DIPLOMATIQUE`,
`TEMPORAIRE`, a misspelt `ECXEPTE`).

## How it was measured

1. **Dev sample** (`tests/fixtures/labelled/sample.csv`): 300 live signs, stratified by sign
   family and spread round-robin over boroughs, 152 distinct texts. Labels written by hand from
   the text and committed (`f1523be`) before any parser code existed.
2. The parser was then written **while looking at those texts**, so its 282 of 282 on them is a
   regression test, not a measure.
3. The parser was **frozen** (`f94a6f7`). A second sample of 147 signs was drawn (seed 18, half
   the quotas) **excluding every dev text**, labelled by hand from the text alone, and committed
   (`b8ef843`) before the parser was run on it. That run is the held-out number above. Nothing in
   the parser changed after it.
4. A parsed sign is right if its rule equals the label, with schedules compared as sets of
   (day, start, end). A sign labelled `null` (not expressible: a flashing light, a pictogram,
   a vehicle type the model lacks, a truncated text) that parses anyway counts as wrong.
5. Coverage counts every live sign, not a sample.

Caveats:

- One person wrote the parser and both sets of labels. Blind labelling after the freeze removes
  tuning to the answers, not shared blind spots in reading the signs.
- Per-borough precision rests on 3 to 13 held-out signs per borough: it shows no borough-specific
  failure, nothing finer.
- Excluding dev texts makes the held-out sample lean to rarer texts: 72.8% of it parses, against
  98.5% of all live signs.

## Coverage by borough

| Borough | Live signs | Coverage |
|---|---|---|
| Ahuntsic - Cartierville | 14,101 | 99.0% |
| Ville-Marie | 13,603 | 98.4% |
| Mercier - Hochelaga-Maisonneuve | 13,250 | 99.4% |
| Le Plateau-Mont-Royal | 12,821 | 99.4% |
| Rosemont - La Petite-Patrie | 11,726 | 96.1% |
| Côte-des-Neiges - Notre-Dame-de-Grâce | 10,864 | 99.5% |
| Le Sud-Ouest | 10,488 | 99.5% |
| Rivière-des-Prairies - Pointe-aux-Trembles | 10,328 | 98.8% |
| Villeray - Saint-Michel - Parc-Extension | 9,609 | 99.4% |
| Anjou | 3,955 | 94.9% |
| Outremont | 3,753 | 98.3% |
| Saint-Laurent | 1,367 | 98.6% |
| Saint-Léonard | 1,088 | 99.4% |
| Montréal-Nord | 940 | 99.6% |
| Lachine | 840 | 87.6% |
| L'Île-Bizard - Sainte-Geneviève | 90 | 93.3% |
| (no borough) | 88 | 97.7% |
| Verdun | 26 | 100.0% |
| LaSalle | 17 | 100.0% |
| Pierrefonds - Roxboro | 17 | 100.0% |

372 of Rosemont's 457 unparsed signs are one text, `\P ENTRETIEN (ORANGE) 07h-19h ou 19h-07h
(flexible)`, found only in that borough: a maintenance sign whose hours depend on a light,
refused on purpose.

## Why the 1,809 unparsed live signs are unparsed

| Reason | Signs |
|---|---|
| unknown words | 1,456 |
| grammar (words known, order not) | 191 |
| `EXCEPTE`/`RESERVE` that names nobody (`\P EXCEPTE 09h-17h MARDI`) | 140 |
| user class without `EXCEPTE`/`RESERVE` on a prohibition | 16 |
| `SEULEMENT` without a user class | 6 |

The most common unparsed texts, with counts, are in
[parser-measurement.md](parser-measurement.md).

## Bugs found on the way

- Hypothesis found three normalizer bugs (text that changed again when normalized twice:
  `./`, `)P0`, `/\`), fixed before the freeze.
- A span starting and ending on the same weekday (`19h DIM A 18h DIM`) dropped the six days in
  between; found while writing the span property, fixed before the freeze.
- `\P EXCEPTE 09h-12h MERCREDI ...` was read as a plain prohibition (the one dev mismatch on the
  first run). An `EXCEPTE` that names nobody is now refused. No label was changed.
