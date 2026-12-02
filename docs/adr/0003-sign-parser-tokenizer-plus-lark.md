# 3. Read sign texts with a hand-written tokenizer and a Lark grammar

Date: 2026-12-02 · Status: accepted

## Context

Each live sign carries a free-text description (`DESCRIPTION_RPA`) such as
`\P 15h-23h LUN A VEN ET 9h-23h SAM DIM EXCEPTE S3R` or
`P 60 min 09h-18h LUN. MAR. MER. SAM. 09h-21h JEU. VEN.`. The 118,971 live signs share 1,414
distinct texts. The same idea is written many ways (`\P`, `/P`, `\\P`; `1ER AVRIL`, `1AVRIL`,
`1 AVRIL`; `9h-17h`, `9H A 17H`, `9 @ 17H`; `LUN A VEN`, `DU LUNDI AU VENDREDI`), and hours,
days, seasons and exemptions come in any order. The RPA code table does not help: it is from
2020 and does not cover the codes in use (see `data-notes.md`).

A wrong answer ("you can park here") is worse than no answer. The parser must refuse what it does
not understand, and say why, rather than guess.

## Options

1. **A pile of regular expressions**, one per sign family. Quick to start, but the families
   overlap, the order of clauses varies, and nothing says which regex won or why a text was
   refused.
2. **A Lark grammar over raw characters.** One grammar, but the vocabulary (accents, typos,
   `S3R`, `PARCOJOUR`, multi-word user classes) would swamp the structure.
3. **A hand-written tokenizer for the vocabulary, a Lark grammar for the structure, and an
   assembly pass for the meaning.**
4. **An LLM.** Not allowed to decide parking legality in this project, and not reproducible.

## Decision

Option 3, in `src/mtl_parking/rules/`:

- `tokens.py` normalizes the text (case, accents, the spellings above) and turns it into typed
  tokens: heads (`\P`, `\A`, `P`, paid), times, days, months, numbers, durations, user classes,
  permit zones, sides, vehicles, school days. Words it does not know become `UNKNOWN`, and a
  text with any unknown word is refused with those words as the reason.
- `sign.lark` is the structure: a head, then clauses in any order (windows, day specs, day
  ranges, spans like `19h DIMANCHE A 19h MERCREDI`, seasons, exemptions). Lark's Earley parser
  runs over the tokenizer's output through a custom lexer, so the grammar never sees raw text.
- `parser.py` walks the tree: it groups windows with the days that follow or precede them,
  expands spans into per-day windows, attaches `EXCEPTE` / `RESERVE` / `SEULEMENT` to the
  right classes, and refuses contradictions (`EN TOUT TEMPS` with hours, two seasons, an
  `EXCEPTE` that names nobody, an empty window, an impossible date).
- The result is a `Rule` (`model.py`), or an `Unparsed` with a short reason that can be counted.
  Parsing is pure and cached by text.

## Consequences

- Every refusal has a reason, and the reasons are counted in `docs/parser-measurement.md`,
  so the next words to teach the tokenizer are known.
- Adding a spelling is a table entry in `tokens.py`; adding a structure is a grammar rule.
  Neither changes the other.
- Precision is measured on signs the parser never saw (see `docs/parser-report.md`). Every
  change to the parser after that measurement spends the held-out sample: a new one has to be
  drawn and labelled before precision can be claimed again.
- Earley is slower than LALR, but with 1,414 distinct texts and a cache, parsing all 118,971
  live signs took 1.3 s on the development laptop (measured 2026-12-02).
