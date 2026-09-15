# CNSTRUCT

CNSTRUCT simplifies and standardizes reinforcing-steel detailing: verified
construction information → deterministic rules → accurate barlists and shop
drawings. The current priority is reliable detailing for known structures,
validated through real fabrication work.

Start with [Mission](docs/MISSION.md), [Architecture](docs/ARCHITECTURE.md),
[Roadmap](docs/ROADMAP.md), and [Repo Health](docs/REPO_HEALTH.md).
[Engineering review records](docs/README.md) preserve unresolved questions.

## What exists today

- **Classic / report generator:** manual or verified geometry feeds the Python
  detailing engine. It produces bar sizes, quantities, spacing-derived counts,
  cut lengths, bend dimensions and marks, with drawings and PDF/CSV/XML/XLSX
  exports. Verification status varies by structure and input range.
- **PRO / plan reader:** the React UI connects to the separate VistaProgram
  service. Its intended role is recognition and evidence-backed extraction
  followed by human confirmation and deterministic detailing. Current direct-row
  exports and model arithmetic do not fully enforce that boundary.
- **Drafting:** production uses the shared Matplotlib/reference-image gallery.
  `experiments/draft` contains isolated SVG prototypes, including partial
  geometry-only reviews. It is not promoted to production.
- **Dataset:** corrections, reviewer feedback, gold fixtures and evaluation
  infrastructure are strategic assets. Field scan verification and linked
  fabrication/install outcomes are future capabilities.

There are **28 registered template entries** at the 2026-09-14 snapshot:
headwalls, junctions, single/double box culverts, wingwalls, retaining walls,
G/GT/GO/GDO/OS/OL/GOL inlet families, slabs, collars, encasements, cages and a
**draft** catch basin. One G entry selects multiple variants. Registration is
not engineering sign-off. The registry and review records define actual scope.

## Repository map

```text
desktop/             React + Vite web app (historical folder name)
api/                 FastAPI backend, persistence, reviews and exports
vistadetail/engine/  Templates, deterministic rules, bends, units and bar records
vistadetail/tests/   Engine, API, export, dataset and rendering tests
web/                 Matplotlib gallery, diagram zones, PDF and CAD exports
experiments/draft/   Isolated SVG drafting and tests
website/             Next.js marketing site with scoped agent instructions
docs/                Canonical direction, audit and engineering evidence
tools/, scripts/     Standards lookup and asset-generation utilities
```

The PRO backend is a separate sibling repository, `../VistaProgram`, with its
own engine copy. See Architecture before changing either boundary.

## Local development and validation

Use a dedicated Python 3.11 or 3.12 virtual environment. For the full backend
and regression dependency set:

```sh
python -m pip install -r requirements-test.txt -c requirements-test.lock
python -m pip check
python -m pytest vistadetail/tests experiments/draft/tests -q
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload
```

In another terminal:

```sh
cd desktop
npm install
npm run dev
```

Frontend validation: `npm test`, `npm run build`, `npm run lint` from `desktop/`.
See the [backend maintenance report](docs/maintenance/TRUST_BOUNDARIES.md) for
current test setup/results and trust-boundary fixes; Repo Health retains the
original audit and lint debt.
A green subset is not a full-suite pass.

## Deployment

The repository configures Fly deployment of the API on pushes to main and
Vercel-hosted web/marketing frontends (`app.cnstruct.io`, `cnstruct.io`). Hosted
state was not checked in this audit. The Fly workflow now requires the backend test workflow to pass before deployment.
Do not infer release approval from successful output generation.

Vista Steel, OM. Proprietary. All rights reserved.
