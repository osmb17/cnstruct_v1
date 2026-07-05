# CNSTRUCT

CNSTRUCT is a Caltrans-standard rebar barlist generator for cast-in-place concrete structures, live at [app.cnstruct.io](https://app.cnstruct.io).

---

## Overview

CNSTRUCT reads structure geometry (pipe diameter, wall height, span, cover, and similar inputs) and produces a complete, fabrication-ready rebar barlist: bar mark, size, quantity, cut length, bend type, and leg dimensions, plus a live 2D/isometric diagram, a step-by-step reasoning log, and PDF / CSV / XML / XLSX export.

The calculation engine implements the governing formulas from the Caltrans standard plan sheets as deterministic rules. No AI or probabilistic guessing is involved in the bar calculations: given the same inputs, the engine always produces the same barlist. Formulas are reviewed against gold barlists and by a rebar detailing expert; open review items are tracked in [docs/](docs/).

## Supported Structure Types

30 templates. Those tied to a Caltrans standard plan:

| Structure | Standard Plan (2025) |
|---|---|
| Straight Headwall / L Headwall | D89A / D89B |
| Junction Structure | D91A / D91B |
| Box Culvert / Double Box Culvert | D80 / D81 |
| Wingwall (Types A–E) | D84 / D85 |
| Caltrans Retaining Wall (Type 1) | B3-1A / B3-1B / B3-1C |
| G2 Expanded Inlet (+ tops) | D73A |
| G-Type Inlets (G1–G6, 9" wall) | D72B / D74 / D75 |

Plus general field-practice templates: Retaining Wall, Sound Wall, Seatwall, Concrete Pipe Collar, Pipe Encasement, Concrete Header, Flat Slab, Dual Slab, Slab on Grade, Equipment Pad, Switchboard Pad, Fuel Foundation, Spread Footing, Drilled Shaft Cage.

## Architecture

```
desktop/  React + Vite SPA  ──HTTPS──▶  api/  FastAPI on Fly.io  ──imports──▶  vistadetail/engine/
(Vercel, app.cnstruct.io)              (Clerk auth, Neon DB,                  (pure-Python rule engine)
                                        Stripe billing)                        + web/ (diagrams, exports)
```

## Repository Layout

```
api/                 FastAPI backend: generate, diagram, export, history,
                     assistant, billing (Clerk + Neon + Stripe)
desktop/             React + Vite web frontend (see desktop/README.md)
web/                 Diagram rendering, exports, Caltrans tables, form defaults
vistadetail/engine/  Calculation engine: templates/ (inputs) + rules/ (formulas)
vistadetail/tests/   test_engine.py: 494 unit tests
website/             Next.js marketing site, cnstruct.io (see website/README.md)
static/              Bar-shape thumbnails and reference diagrams
docs/                Expert review trackers and code audit
```

## Local Development

```bash
# Engine tests (run before every commit)
python3 -m pytest vistadetail/tests/test_engine.py -x -q

# API backend
pip install -r api/requirements.txt
python3 -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload

# Frontend (proxies /api to the backend)
cd desktop && npm install && npm run dev    # http://localhost:5180
```

## Deployment

Pushing to `main` auto-deploys the API to Fly.io (`.github/workflows/fly-deploy.yml`, Dockerfile at repo root). Vercel auto-deploys `desktop/` (app.cnstruct.io) and `website/` (cnstruct.io).

## Authors

Vista Steel, OM

## License

Proprietary. All rights reserved.
