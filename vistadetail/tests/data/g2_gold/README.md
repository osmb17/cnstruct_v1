# G2 gold-barlist fixtures

Transcribed from Dane Rios's hand barlist PDFs in the Vista Steel Box account
(`Vista Steel Jobs / G2 details`, retrieved 2026-07-25). Each JSON entry is one
PDF sheet, transcribed **exactly as printed** — no normalizing, no inferring.

| File | Sheets | Source PDFs |
|---|---|---|
| `standard_g2_g1_sheets.json` | 21 | `ds400.ex2`–`ex10` (T=9", grate 24, X and H vary), the 8 `g2.inlet.grate18..t9.h.*` sheets (interior 3'-0"x3'-0", grate 18, two 24" OD pipes), and 4 `G1.*examples` sheets (3 sub-examples each, tagged with a `section` field) |
| `expanded_g2_sheets.json` | 31 | `Ex.g2.inlet.exp.t11.h.*` (25 sheets, T=11", H=8'-1"..20'-0") and `t12.h.*` (6 sheets, T=12", H=6'-0"..8'-5"); interior 3'-0"x4'-6", grate 24, two 24" OD pipes |

Schema per sheet: `file`, `header` (as printed), `rows[]` of
`{qty, size, spacing, desc, dims[]}`, and an optional `issues` note.
Dimensions are the printed strings in drawing order (`"5-10"`, `"0-6.5"`,
`"8in"`). Bar conventions: bent verticals are `[main, tail]`; U/hooked
horizontals are `[main, left leg, right leg]`; hoops are
`[top, left, right, bottom]`.

## Known anomalies in the source sheets

These are Dane's own internal contradictions, kept verbatim rather than
"corrected". Tests must not contort formulas to fit them.

- **`Ex.g2.inlet.exp.t11.h.14.6`** — every length row prints the T=12 value
  under a T=11 header (the B-matt rows still print the T=11 values).
- **`Ex.g2.inlet.exp.t11.h.9` and `t11.h.9.6`** — vertical split 43/12 where
  every other t11 sheet is 39/16. The total (55) is preserved, so it reads as
  a redistribution, not a different count rule.
- **`Ex.g2.inlet.exp.t11.h.8.1`** (H=8'-1") — horizontals 50 where the
  `2*(floor(H/4)+2)` rule that fits the other 30 sheets gives 52.
- **`ds400.ex3`** — the bent L1 bar prints 10'-0" where `2.5 x L1` (which fits
  the other 8 ds400 sheets) gives 10'-10".
- **`ds400.ex7`** — A and B counts are each +1 above the rule that fits the
  rest of the series.
- **`ds400.ex5`** — one "Horz @4oc Top 2ft" row prints 4'-6" where its matching
  @5oc row prints 4'-0".
- **`g2.inlet.grate18..t9.h.7.6`** — horizontals print 60; the series otherwise
  steps by 4 per 6" of height, which would give 56.
- **`G1.6.6..5.6H.examples.pdf` / `.t.6.pdf`** — the `.t.6` naming looks swapped
  on this pair (the first prints T=6", the `.t.6` one prints T=8"); the
  `5.0/4.0` pair follows the expected convention.
