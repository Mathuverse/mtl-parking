# The paid-parking layer

Source: the Agence de mobilité durable's *Stationnements municipaux tarifés* (eight CSV files,
export of 2026-11-25), staged as published (`docs/data-notes.md`). Served by `/api/paid` and
drawn as dots from zoom 16 when "Places tarifées" is ticked.

## What each regulation type means here

Every one of the 20,326 paid spaces has **exactly one** regulation of type `U` (measured:
20,326 of 20,326). Its periods are the paid hours and `max_heures` is the maximum stay in hours
(2 h for 25 of the 37 codes, up to 24 h).

| Type | Links | Read as | Used by the app |
|---|---|---|---|
| `U` | 20,443 | paid hours, maximum stay | yes: `paid_now`, `paid_hours`, `max_hours` |
| `I` | 18,217 | no parking in a period (street cleaning, …), with a season | yes: `bans`, `banned_now` |
| `R` | 1,933 | towing zone at rush hour | yes: `bans`, `banned_now` |
| `Z` | 21,324 | the text "Excepté périodes interdites" only | no (says what the bans already say) |
| `Q`, `P` | 19,021 / 6,352 | different time limits, several marked "test GTR" | listed as text, not evaluated |
| `D`, `M` | 1,344 / 1,105 | daily maximum prices (`max_heures` holds cents) | listed as text |
| `H`, `B`, `G`, `F` | ≤ 578 | disabled, EV charging, free periods (test), 24 h permit (test) | listed as text |

"Links" are rows of `EmplacementReglementation`, counted in staging on 2026-12-02. The type
letters are not explained in the CSV files; the meanings above are read from the regulation
texts, not from the publisher's PDF.

## Time rules

- A period covers `[start, end)` on its listed days. The agency writes midnight as `23:59:59`
  (and `24:00:00` in the meter files); both are read as the end of the day.
- Five periods end before they start (e.g. `17 h - 6 h LUN - VEN`): they start on a listed day
  and run into the next morning.
- Seasons are inclusive `DDMM` pairs, and may wrap over New Year.
- Times are Montréal local time, the same as the curb engine.

## What it does not do

- **No availability.** Nothing public says whether a space is free right now; the layer says
  whether it is paid, free of charge or banned at the chosen time, and what it costs.
- It does not merge with the curb answer. A curb stretch's answer comes from the city's sign
  inventory; this layer is the agency's own record. Where they differ is measured in
  [paid-crosscheck.md](paid-crosscheck.md) (58.8% of spaces get exactly the same ban schedule).
- Rates are the agency's `nTarifHoraire`, which can be out of date after a price change.
