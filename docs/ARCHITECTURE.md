# CNSTRUCT architecture

Snapshot: 2026-09-14, RebarGenerator `50f4fc7` plus existing local SVG work.
“Production path” below means reachable application code and deployment
configuration, not verification of what is currently running on a hosted server.

## Intended boundary

```text
Plan Reader / PRO
  → normalized engineering inputs + source evidence/confidence
  → human confirmation / trust gate
  → deterministic detailing engine
  → bar records, bends, quantities, cut lengths, dimensions and marks
  → barlist + shop drawing
  → future field verification → fabrication release
```

This is the target contract. Current PRO exports and Classic overrides do not
uniformly enforce it; see the [trust-boundary maintenance report](maintenance/TRUST_BOUNDARIES.md)
and the original [Repo Health](REPO_HEALTH.md#reliability-findings).

## Current application paths

| Layer | Actual entry points and behavior | Status |
|---|---|---|
| App | `desktop/src/App.tsx`, `api.ts`, components; React/Vite SPA despite the folder name | Production path |
| Classic/report generator | `api/main.py`: `_resolve_template`, `_build_params`, `_generate_bars`; generation, diagram and export routes | Production path |
| Inputs and structure identity | `vistadetail/engine/templates/base.py`, per-family templates, `templates/__init__.py`: 28 registered entries, aliases and alias seed inputs | Production path; verification varies by family |
| Detailing | `calculator.py` runs template rules from `rules/__init__.py`; merges rows, multiplies structure counts, assigns numeric marks, retains `rule_mark`, attaches references and checks bend columns/stock length | Trusted core, with documented exceptions |
| Engineering rules | `vistadetail/engine/rules/*_rules.py`; `hooks.py`, `bend_types.py`, `wingwall_tables.py`, `units.py`, `schema.py` | Deterministic; assumptions still require review |
| Diagrams | `web/diagram_gallery.py` is shared by API and PDF; `diagram_gen.py`, `iso_dispatch.py`, `*_iso.py`, `bar_zones.py`; frontend `DiagramBarTags` | Production Matplotlib/reference-image path |
| Exports | `web/exporters.py`, `pdf_gen.py`, `pdf_shopdrawings.py`; `rebar3d.py`, DXF/IFC/GLB exporters | Reachable output paths, not universal engineering certification |
| SVG drafting | `experiments/draft/draft/`, `render*.py`, tests and local `out/` | Active experimental; no production imports found |
| PRO frontend | `desktop/src/components/CnstructPro.tsx`, `proApi.ts`; separate backend via `VITE_PRO_API_BASE` (localhost:8081 fallback) | Reachable UI; deployment depends on configuration |
| Assistant/tag OCR | `api/assistant.py`, `web/assistant.py`, `engine/claude_assistant.py`, `api/tag_vision.py`, frontend `lib/tagOcr.ts` | Model assistance; separate from Classic rule calculations |
| Reviews and feedback | `api/main.py` review/feedback routes, `api/feedback.py`, `db.py`, frontend review/feedback components | Active capture and triage |
| Operations | `api/auth.py`, billing, history, orders, profile; Dockerfile, Fly workflow; `website/` marketing site | Deployment/application infrastructure |
| Tools | `tools/lookup_plan.py`, plan index; `scripts/bake_website_glbs.py` | Reference lookup and asset generation, not dead imports |

Classic normally calls `generate_barlist(..., call_ai=False)` without a store.
Classic generation now retains an immutable source snapshot in the existing
application database. Edited exports require matching run/input/row identities;
validated changes append idempotent correction evidence, while explicit human
confirmation and curated gold remain separate states. Successful exports retain
final-row provenance and an artifact hash. See the focused
[Classic edited-row contract](maintenance/CLASSIC_EDITED_ROW_CONTRACT.md) for
invalidation, candidate export, existing-bank compatibility and current limits.

Optional AI notes do not alter bar calculations. After the 2026-09-14 maintenance follow-up, template input validation precedes
the template-wide gold CSV check. Loaded overrides receive scalar validation and
existing bend/stock review flags, but replace rules/count/mark processing.
Malformed overrides fail explicitly. They are still not job/revision-bound approvals. An optional store can adjust quantities/lengths after gates.
These exceptions mean unconditional “same inputs always imply the same output”
claims omit configuration and override state.

Lengths in `BarRow` are inches. Template keys distinguish `_ft` and `_in`;
formatted strings are boundary representations. Numeric marks are positional;
`rule_mark` preserves engineering identity for diagram zones. New renderers must
not infer bar identity from the numeric mark alone.

The gallery uses an `RLock` around mutable Matplotlib zone/hotspot state. Preserve
that sequencing. Missing views and swallowed rendering errors are not equivalent
to a complete shop drawing.

## PRO companion repository

`../VistaProgram` is a separate Git repository with substantial pre-existing
uncommitted work. It was inspected and tested, not modified by this pass.

| Concern | Companion implementation |
|---|---|
| Service/jobs | `src/cli.py`, `cnstruct_api.py`, queue/worker/tasks/store; local `webapp.py` remains a distinct entry point |
| PDF/OCR | `ingest.py`, `region_propose.py`, `region_splitter.py`, pipeline page/region processing |
| Recognition | `page_classifier.py`, `parametric_dispatcher.py`, standard-plan matching |
| Extraction/contracts | `bar_takeoff.py`, `param_extract.py`, `archetype_schemas.py`, `schema.py`, schedule-table extraction/recovery |
| Prompts/providers | `prompts*.py`, `llm_claude.py`; model configuration and exact-result caches belong to this service |
| Deterministic adapters | `param_solver_bridge.py`, `parametric_plans.py`, `vista_engine_adapter.py`, `rebar_calculator.py` |
| Engine copy | Its own `vistadetail/engine/`; runtime import verified to resolve there, not to this checkout |
| Dataset | `correction_capture.py`, `cnstruct_store.py`, `retrieval_memory.py`, `data/gold/`, `tools/goldlabel/` |
| Evaluation | `regression.py`, `archetype_eval.py`, `vlm_eval.py`, `data/vision/`, tests and repair evidence |

PRO is currently a hybrid: extraction, deterministic solver replacement or
augmentation where supported, and direct extracted bar rows elsewhere. Prompts
also request arithmetic. Review UI exists, but `/api/export_bars/{format}` in
this repository accepts explicit rows without an engine run or durable approval
record. A reviewed extraction and a verified deterministic detailing result
must not be described as interchangeable.

## Experimental, legacy and planned

- SVG stays isolated. Matplotlib and reference PNGs remain active; handwritten
  art and gold references are not disposable generated junk.
- Dual Slab/Fuel Foundation are retired from the picker but their rules and
  direct tests remain. Older G-family templates have compatibility/reference
  roles; current saved-name aliases must remain.
- The optional calculator `store` protocol is strategically dormant, distinct
  from active API correction capture. No caller supplying it was found here.
- Streamlit, Tauri and Excel bridge entry points are retired; surviving prose
  and CLI examples describing them are historical.
- Field scan verification, release approval, fabrication and installation
  outcome linkage are planned. Existing 3D/AR sharing is visualization.

## Validation and configuration

Install `requirements-test.txt` constrained by `requirements-test.lock` for the
complete backend regression environment (including psycopg2, ezdxf and pypdf).
`api/requirements-server.txt` remains the production dependency set. Run:

```sh
python -m pytest vistadetail/tests experiments/draft/tests -q
cd desktop
npm test
npm run build
npm run lint
```

The Fly workflow now requires the backend tests before deploying main. Hosted
CI still needs its first run after this local maintenance change. No deployment
or commit was performed in this consolidation pass. Test results and environment
limitations belong in Repo Health rather than hardcoded global test-count claims.
