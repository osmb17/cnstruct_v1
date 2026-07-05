# CNSTRUCT

CNSTRUCT is a Caltrans-standard rebar barlist generator for cast-in-place concrete structures.

---

## Overview

CNSTRUCT reads structure geometry - pipe diameter, wall height, span, cover, similar inputs, and produces a complete rebar barlist: bar mark, size, quantity, cut length, bend type, and leg dimensions. Output is fabrication ready and follows Caltrans standard plan conventions.

The calculation engine implements the governing formulas from the Caltrans standard plan sheets (D80, D84, D85, D89A/B, D91A/B, D73A, D74/D75) as deterministic rules. No AI or probabilistic guessing is involved in the bar calculations — given the same inputs, the engine always produces the same barlist.

---

## Supported Structure Types

| Structure | Standard Plan 2025 |
|---|---|
| Headwall | D89A / D89B |
| Junction Structure | D91A / D91B |
| Box Culvert | D80 |
| Double Box Culvert | D81 |
| G2 Expanded Inlet | D73A |
| G-Type Inlets (G1–G6) | D74 / D75 |
| L-Headwall | D89A / D89B|
| Wing Wall | D84 / D85 |
| Collar | — |
| Concrete Header | — |
| Pipe Encasement | — |
| Retaining Wall | — |
| Flat Slab / Dual Slab | — |
| Spread Footing | — |
| Equipment Pad | — |
| Slab on Grade | — |
| Sound Wall | — |
| Seatwall | — |

---

## Repository Layout

```
api/                            FastAPI backend (deployed to Fly.io via Dockerfile)
  main.py                       All /api/* routes — generate, export, diagram, history, billing
  auth.py  billing.py  db.py    Clerk JWT auth, Stripe billing, Neon plan store
desktop/                        React + Vite web frontend (deployed to Vercel)
  src/                          App.tsx, api.ts, components/ — the live UI
web/                            Rendering + config helpers imported by api/main.py
  assistant.py                  AI assistant integration
  caltrans_tables.py            Caltrans lookup tables (D-sheet)
  defaults.py                   Field visibility — inline vs. Advanced
  diagram_gen.py                Live diagram rendering
  pdf_gen.py  exporters.py      PDF / XML / XLSX export
vistadetail/engine/
  calculator.py                 generate_barlist() — runs templates + rules
  schema.py                     BarRow, InputField, Params, fmt_inches
  hooks.py                      Bend deductions and hook extension tables
  templates/                    One .py per structure type
  rules/                        One .py per structure type
    __init__.py                 RULE_REGISTRY — maps rule name → function
vistadetail/tests/
  test_engine.py                482 unit tests
static/shapes/                  Bar shape PNG thumbnails
```

---

## Authors

Vista Steel, OM

---

## License

Proprietary. All rights reserved.
