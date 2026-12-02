# Test fixtures

`raw/` holds the first rows of each real file (same names and layout as `data/raw/`), plus a few
chosen edge cases from the paid-parking meter file (a `24:00:00` end time, test entries at 0,0,
exact duplicate rows). Encodings are kept as published: `amd/Places.csv`,
`amd/ReglementationPeriode.csv` and the two meter files are Windows-1252.

Sources, under CC BY 4.0: Ville de Montréal (signalisation, poteaux, Géobase) and Agence de
mobilité durable (stationnements tarifés), via donnees.montreal.ca.
