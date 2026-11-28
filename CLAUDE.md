# CNSTRUCT — Rebar Barlist Generator
## Claude Working Context

Canonical direction and current status: [MISSION](docs/MISSION.md),
[ARCHITECTURE](docs/ARCHITECTURE.md), [ROADMAP](docs/ROADMAP.md),
[REPO_HEALTH](docs/REPO_HEALTH.md). The formula notes below retain historical
engineering context; a conflict with plans, tests or gold is an engineering
ambiguity to record and review, not permission to change calculations.
PRO is upstream extraction; SVG stays experimental; preserve correction data.

---

## What This Is

**CNSTRUCT** generates Caltrans-standard rebar barlists for cast-in-place concrete structures (headwalls, box culverts, inlets, junction structures, wingwalls, retaining walls, slabs, and more; 28 template entries registered at the 2026-09-14 audit).

- **Live app**: React frontend (`desktop/src`) at app.cnstruct.io (Vercel) + FastAPI backend (`api/main.py`) at Fly.io, auto-deployed from `main` via `.github/workflows/fly-deploy.yml`. Clerk auth, Neon DB, Stripe billing.
- **Marketing site**: `website/` (Next.js, cnstruct.io, Vercel). Has its own AGENTS.md; read it before touching website code.
- **Rebar expert / reviewer**: Dane Rios (feedback arrives by email). His feedback takes priority over any formula assumptions. Open review evidence lives in `docs/`; current rules also emit review flags and reasoning warnings.
- **Test suite**: `python -m pytest vistadetail/tests experiments/draft/tests -q` (env per requirements-test.lock; timing and current failures are recorded in REPO_HEALTH). Must stay green before any commit.

> Retired 2026-07-04, do not resurrect: the Streamlit app (`app.py`), the Tauri desktop wrapper (`desktop/src-tauri`), and the Excel/xlwings toolchain (`vistadetail/cli.py`, `excel_bridge.py`, `workbook/`). `desktop/` is now purely the React web frontend (the `IS_TAURI` flag was removed 2026-07-19).

---

## Repo Layout

```
api/                        FastAPI backend (Fly.io via Dockerfile, gunicorn+uvicorn)
  main.py                   All /api/* routes: templates, generate, diagram,
                            export (csv/pdf/xml/xlsx), history, standard-table,
                            assistant, billing, stripe webhook, admin grant/revoke,
                            orders (public order-form + authed inbox)
  orders.py                 Contractor order intake: shareable /order/<token> link
                            (validation + store dispatch; engine-validated submits)
  auth.py                   Clerk RS256 JWT verification (CLERK_DOMAIN → JWKS)
  billing.py                Stripe checkout / portal / webhook handlers
  db.py                     Neon (Postgres) plan store + history persistence
  history.py                Saved-run CRUD (parameterized SQL)
  assistant.py              AI assistant (Ask Ray) backend
  serializers.py            BarRow/params ↔ JSON for the API layer
  standard_tables.py        Caltrans standard-table payloads for the UI
desktop/                    React + Vite frontend (Vercel, app.cnstruct.io)
  src/App.tsx               Main app shell
  src/api.ts                Backend client
  src/types.ts              Shared TS types (mirror api/serializers.py)
  src/templateLayouts.ts    Per-template form layout hints
  src/components/           DynamicForm, BarlistTable, ReasoningLog,
                            HistoryPanel, AssistantChat, StandardTablePicker, ...
web/                        Rendering + config helpers imported by api/main.py
  defaults.py               PRIMARY_INPUTS dict: inline vs Advanced fields
  caltrans_tables.py        Caltrans lookup tables (D-sheet)
  diagram_gen.py            Live 2D diagram rendering (matplotlib)
  diagram_gallery.py        render_gallery(): the ordered view set (2D detail,
                            standard plan, each section, iso) that BOTH
                            /api/diagram and the PDF export walk
  iso_dispatch.py           Routes template → isometric 3D-fold renderer
  *_iso.py, iso_common.py   Per-template isometric renderers
  shapes.py                 Bar-shape drawings for the barlist Type column
  pdf_gen.py exporters.py   PDF / CSV / XML / XLSX export; make_release_xml()
                            emits aSa "ReleaseExchange" XML for shop import
                            (golden reference: SM3274, see the fixtures README)
  pdf_shopdrawings.py       The marked-up drawing sheets at the back of the PDF:
                            one landscape sheet per gallery view, every bar
                            called out on a leader (zones + bar_zones)
  assistant.py              Assistant prompt/config
vistadetail/engine/         The calculation engine (pure Python, no UI imports)
  schema.py                 BarRow, InputField, Params, fmt_inches
  calculator.py             generate_barlist(): runs template rules, merges rows
  hooks.py                  Bend deductions, hook extensions, bar weights
  bend_types.py             Caltrans/CRSI bend type leg definitions
  wingwall_tables.py        B3-1A/B/C retaining-wall tables (cell-verified)
  reasoning_logger.py       ReasoningLogger(sheet=None) for smoke tests
  templates/                One .py per structure; __init__.py = TEMPLATE_REGISTRY
  rules/                    One .py per structure; __init__.py = RULE_REGISTRY
vistadetail/tests/          engine, review store, export payloads, drafts;
                            run the whole dir before every commit
  data/g2_gold/             Dane's G2 gold barlists transcribed from the Box
                            "G2 details" PDFs (52 sheets) + a README listing
                            the known anomalies in the source sheets
website/                    Next.js marketing site (cnstruct.io), see website/AGENTS.md
static/shapes/              Bar shape PNG thumbnails; static/diagrams/ reference PNGs
docs/                       Dane review trackers + code audit (see Docs section)
```

---

## Standards Sources

| Book | Where | Lookup |
|---|---|---|
| Caltrans Standard Plans 2025 | ../VistaProgram/data/standards/caltrans/2025/ (vector PDF, text layer) | tools/lookup_plan.py + caltrans2025_plan_index.json |
| Greenbook / SPPWC 2021 (partial: 150-151, 212-225, 300-390, 601-640) | ../VistaProgram/data/standards/greenbook/greenbook1-4.pdf (SCANNED, no text layer) | ../research/greenbook/greenbook_plan_index.json; roadmap in ../research/greenbook/GREENBOOK_ROADMAP.md |

- Greenbook plan codes look like `309-3` (plan-revision); Caltrans codes look like `D72B`. Never mix them in notes or Ref.
- Greenbook OCR is a search aid only. Table values must be hand-transcribed and cell-verified like wingwall_tables.py.
- Greenbook 610-616 walls cite OLD Caltrans type numbers ("similar to Type 1A/1/2/5/6"), not the 2025 B3-1A/B/C cases.
- 390-1 Precast RCB is welded-wire area for precast plants, not a fabricated-bar template.
- Greenbook is LATER in docs/ROADMAP.md; no engine work without Dane demand + gold barlists.

---

## Architecture: How Generation Works

```
User inputs → Template.parse_and_validate() → Params object
           → calculator.generate_barlist()
           → runs each rule_name from template.rules list
           → each rule returns list[BarRow]
           → merged (key includes bend type + legs) into full barlist
```

### Template file (e.g. `templates/headwall.py`)
- Defines `InputField` list (name, dtype, label, choices, min, max, default, group, hint)
- Defines `self.rules` list of rule function name strings
- Must end with `TEMPLATE = MyTemplate()`

### Rule file (e.g. `rules/headwall_rules.py`)
- Each function: `def rule_xxx(p: Params, log: ReasoningLogger) -> list[BarRow]`
- `p.field_name` accesses validated input values
- `log.step(...)`, `log.result(...)`, `log.warn(...)`, `log.ok(...)` build the reasoning trace
- Geometry/validate rules return `[]` and set derived values via `setattr(p, ...)`

### Registries (both required)
- `rules/__init__.py`: import each rule function and add to `RULE_REGISTRY["rule_name"]`
- `templates/__init__.py`: import the TEMPLATE and add to `TEMPLATE_REGISTRY` (display name comes from `.name`)

### PRIMARY_INPUTS (`web/defaults.py`)
Fields listed under a template show inline; everything else goes into the "Advanced" expander. List all field names to remove the expander entirely.

---

## BarRow — Key Fields

```python
BarRow(
    mark="CB",           # bar mark label, e.g. "TF", "JA1", "CB"
    size="#5",           # "#3" through "#11"
    qty=12,
    length_in=105.0,     # always inches internally; fmt_inches() → 8'-9"
    shape="C",           # "Str", "U", "C", "L", "Hook", "S", "Rng", "Rect", "S6", "T9", "T14", "L13", ...
    bend_type="11",      # Caltrans/CRSI bend type number: "2"=U-bar, "11"=C-bar, "13", ...
    leg_a_in=80.0, leg_b_in=12.0, leg_c_in=14.0, leg_d_in=71.0, leg_g_in=9.0,
    notes="...",         # Notes column; use var(=value) format (below)
    source_rule="...",
)
```

**Barlist table columns** (React UI): Mark | Size | Qty | Length | Type(SVG) | Bend # | A | B | C | D | G | Notes | Ref | Review

**Notes format** (Dane's preferred style: show the formula with actual values):
```
"H(=60\") + F(=12\") + 7\"(hook) = 6'-7\""
"A(=6'-8\") + B(=T+2=1'-0\") + C(=T+4=1'-2\") = 8'-9\""
"E(=0'-11\") = Y_exp/2 - 18\"(grate) - 5\"(clr)  C = E-2\" = 0'-9\""
```

---

## InputField — Choices Validation Rule

`choices` must always be `list[str]` even when dtype is `int`/`float`; the validator does `str(value) in choices` then casts.
```python
# Correct:
InputField("max_earth_cover_ft", int, choices=["10", "20"], default="10")
# Wrong (breaks validation):
InputField("max_earth_cover_ft", int, choices=[10, 20], default=10)
```

---

## Bend Deductions (`hooks.py`)

```python
bend_reduce("shape_1", "#5")  # 1 bend (90°) → 1.5"
bend_reduce("shape_2", "#5")  # 2 bends (U / C-bar) → 3.0"
bend_reduce("shape_3", "#5")  # 3 bends → 4.5"
bend_reduce("shape_4", "#5")  # 4 bends (closed hoop) → 6.0"
```

Stock = sum of all leg dimensions − bend_reduce(shape, size)

### Bend type 17 (Dane, 2026-10-23)
Rules still write L-bars as type 1 (A, B) and U-bars as type 2 (A, B, G).
`calculator._apply_dane_bend_types` relabels after the merge: a type 1 L becomes
type 17 with C = long leg, B = short leg, D blank; a U whose tails are both
>= 1'-0" becomes type 17 with B/D = tails, C = body. Shorter-tail U-bars stay
type 2. Cut length and weight do not move (`test_bend_type17.py` sweeps every
template). Drawing code reads legs through `bend_types.u_bar_legs` /
`l_bar_legs`, never `leg_a_in` directly, so either labelling draws the same.
U-bars the relabel leaves alone on purpose get a review flag, never a guessed
type (`bend_types.dane_bend_type_review`): mixed tails (one under 1'-0", one at
or over, e.g. GT1 curb) and the G Inlet G4/G6 wall U-bars whose second tail is
written in C. Unit is printed through `web.job_meta.clean_unit` (one line, no
control characters) in PDF, XLSX, plain XML and aSa.
Decisions 2026-10-30: type 8 stays 8 (2026-11-10, Dane: a right angle is never type 8 -- Junction JD1R/JD2R now write type 1 and relabel to 17, flagged 17-vs-2; the box culvert field-bent b-bar is still 8, unreviewed); G4/G6 wall U-bars stay off 17; cage rack
braces (circular G06 and rectangular) stay type 2 (`KEEP_BEND_TYPE_RULES`);
GT1 curb U is left as written (Dane: symmetric U -- unverified against his
barlist, so nothing moves); aSa type 17 L exports with D blank (receiving-side
compatibility unverified); aSa Structure = Unit.

Circular cage verticals: a typed `vert_count` is always kept. A cleared count
(`blank_is_none`) with `vert_spacing_in` gives ceil(pi x D_cl / s), D_cl = ring
OD - 2 x ring db - vert db; both typed and disagreeing = count kept + review
flag; neither = 422, never assumed. Vertical length (depth - clearances) is
PROVISIONAL. Ring count, spiral end turns (configurable, spiral only) and the
T3 no-hook default are unchanged; T13 hook length stays review-flagged.

---

## Template Accuracy Status (as of 2026-07-05; re-date after next audit — all rows are Caltrans)

| Template | Standard Plan | Status |
|---|---|---|
| Straight Headwall | D89A / D89B | Confirmed vs 3 gold barlists |
| L Headwall | D89A / D89B | Tracks SM3273 gold; open items in docs/l_headwall_dane_review.md |
| Junction Structure | D91A / D91B | Confirmed vs 3 gold barlists; custom mode for engineered structures |
| Box Culvert / Double | D80 / D81 | Confirmed |
| Box Culvert Wingwall (Types A–E) | D84 / D85 (2025) | Audited across 453 configs; notes in docs/wingwall_review.md. A/B/C stem = Retaining Wall Type 1 by load case (D84 Note 1) |
| Retaining Wall Type 1 | B3-1A/B/C (2025) | Standalone cantilever wall; tables cell-verified vs plan PDFs; Dane questions in docs/retaining_wall_dane_review.md |
| G2 Expanded Inlet | D72B / D72C | T14 notched hoop formula confirmed by Dane |
| G Inlet (G1/G3/G4/G5/G6) | D72B / D72C | ONE picker entry with an `inlet_type` selector (Waldo 8-3): same inputs for every type, each keeps its own diagram. G1/G3/G5 = Dane's 7-16 rebuild (fixed 3'-0"×2'-0" interior, only T and H ≤6'-6" vary); G4/G6 still the legacy variable-L model pending Dane barlists, so they additionally ask L1 + grate type. Retired names alias + seed their type (TEMPLATE_ALIAS_SEEDS) |
| GT1 / GT2 / GT3 Inlets | D72D / D73D | Match Dane's Job-1679817 barlists exactly at nominal (H=6'-6"); fixed tandem-grate interior, only T and H vary. Open items in docs/gt_inlet_dane_review.md |
| GT4 Inlet | D72D / D73D | PLAN-DERIVED (no Dane barlist yet): GT2 body + GT3 curb + tandem Type 24 grates, from the D73D sheet and the SB3129 job markups. Counts are ASSUMPTIONS; see docs/gt_inlet_dane_review.md item 5 |
| GO / GDO Inlets | D72E | Match Dane's 2026-07-26 barlists exactly at nominal (H=6'-6", T=6"), except the GDO below-top horizontals: his sheet prints 14 while calling @6oc (formula gives 20) — we emit 20, review-flagged. See docs/go_inlet_dane_review.md |
| OS Inlet | D72A | Matches Dane's 2026-07-27 barlist exactly. Cage is driven by the BOX height (top of footing to top of box), NOT H — his sheet is H=6'-6" but box 7'-6". Box height is an input; the 7'-6" default is INFERRED, see docs/os_inlet_dane_review.md. OL/GOL are registered; see their separate review tracker |
| OL / GOL Inlets | D72A | Initially plan-derived; the OL tracker records a 2026-07-31 gold review, while GOL still needs confirmation. The OS-related box plus a discrete-length channel extension (OL 7/10/14/21ft, GOL 7/10ft). T follows L (6" at 7', 9" above); wall steel from Table C, which predicts his OS/GO/GDO sheets exactly. All rows flagged; see docs/ol_gol_inlet_dane_review.md |
| Slabs (flat, on-grade), collar, encasement, cages | — | Field-practice ASSUMPTION constants, pending Dane. Dual Slab + Fuel Foundation retired from the picker 2026-07-18 (files kept, deregistered) |

---

## Key Rules to Know

### Headwall (D89A/D89B) — `headwall_rules.py`
- **CB bar**: shape="C", bend_type="11". `leg_d = body` = `ceil((H+9)/2)*2`, `leg_b = T+3` (inner leg), `leg_c = 15"` fixed (1'-3", same for T=10 and T=12 per Dane's May-2026 gold barlists). R=9" lives in the notes; type 11 has no G column. Stock = `body + B + C − bend_reduce("shape_2", size)`.
- **VW bar**: no-pipe length = `H + F + 7"(hook)`; pipe length = `ceil((H+18)/6)*6`
- **Count table** `_D89A_COUNT_TABLE`: {(D_in, H_in): {vert, c_bar, wall_horz, li}}. Only 3 confirmed entries; others use nearest-neighbour (ASSUMPTION). L-headwall pipe-case vert counts are plan-spacing-driven instead (see docs).

### Junction Structure (D91A/D91B) — `junction_structure_rules.py`
- **JA1/JA2**: shape="U", bend_type="2", `leg_a = leg_g = slab_thick − 3"`, `leg_b = body`
- **JB1**: shape="U", `leg_a = B` (slab lap), `leg_b = Hb`
- **a-bar qty**: `2 × (floor(S_in / a_sp) + 2)` per slab (×2: square plan, both directions)
- **JX1 Note 12**: `ceil((floor(D_in/a_sp)+1) / 2) × 2 sides × 2 slabs` per pipe

### G2 Expanded Inlet — `inlet_wall_rules.py`
- **HP1**: shape="S6", regular hoop at grate level
- **HP2**: shape="T14", notched hoop. `E = Y_exp_ext/2 − 18"(grate/2) − 5"(clr)`, `C = E − 2"`. Stock = `3E + 3` for #5.

### Retaining Wall Type 1 (B3-1A/B/C) — `caltrans_ret_wall_rules.py`, `wingwall_rules.py`
- Wingwall A/B/C stems ARE RW Type 1, driven by load case (the case is asked directly; it is independent of the A/B/C flare letter).
- **c bar**: Type 13 bend (B/C/K/O/R in `bend_types.py`); C = 1'-3" foot at R = 9"; K = batter × stem rise; B = rise + F − 14¼" (B3-1A c-bar drawing: 4'-1½" at H4, not 4'-11½" — corrected 2026-11-28; cut length O unchanged).
- **T9 support pins** (Cases 2/3): #5, A = G = 5", B = F − 6", rows per table × @2S along wall.
- Splice tiers: b laps c at h2, a laps at h3; lap = 35db/45db with per-case height switch.
- Tables in `wingwall_tables.py` were verified cell-by-cell against the 2025 plan PDFs (20 cells corrected). Do not "fix" table values without re-checking the PDFs.
- **Case 1, H 4'-12' = shop-sheet model** (`rule_ct_rw_sheet_*`, 2026-11-28): built from Dane's five B3-1A barlists. c-bar Type 13 with B/D/K from the detailer's c-bar drawing (`_DETAILER_CBAR`), hooked into the footing, no dowels. Counts = spaces + 2. Standees, spreaders, long bars per the sheets. e-bars are an option (default no). Taller walls and Cases 2/3 keep the table model. Wingwalls do not use these rules.

---

## Adding a New Template

1. `vistadetail/engine/templates/new_thing.py`: subclass `BaseTemplate`, define `self.inputs` and `self.rules`, end with `TEMPLATE = NewThingTemplate()`
2. `vistadetail/engine/rules/new_thing_rules.py`: write `def rule_xxx(p, log) -> list[BarRow]`
3. Register in BOTH `rules/__init__.py` (RULE_REGISTRY) and `templates/__init__.py` (TEMPLATE_REGISTRY)
4. Add to `web/defaults.py` PRIMARY_INPUTS with all field names
5. Optional: form layout in `desktop/src/templateLayouts.ts`, diagram in `web/diagram_gen.py` + iso renderer
6. Run tests: `python3 -m pytest vistadetail/tests/test_engine.py -x -q`

---

## Docs (`docs/`)

- `junction_dane_review.md` — D91A/D91B open items: Oswaldo's pipe-opening right-angle rule, the unmodelled lateral stirrups + Section B-B collar, D91B table cells to re-verify (ACTIVE)
- `retaining_wall_dane_review.md` — RW Type 1 open questions for Dane + resolved items (ACTIVE)
- `l_headwall_dane_review.md` — L-headwall open items; SM3273 gold is over-quantified, anchor to the D89 plan, not the detailer's counts (ACTIVE)
- `wingwall_review.md` — D84/D85 modeling choices on record (settled)
- `QUESTIONS_FOR_DANE.md` — the open questions rewritten in shop language, ready to send (ACTIVE)

Open accuracy questions remain in these files. Current rules and validation gates also emit review flags; see REPO_HEALTH for the distinction between review signals and a release gate.

---

## Commit & Push Conventions

- No `Co-Authored-By` lines in commit messages
- Never push without explicit user approval ("push")
- One session = one worktree. Feature work happens on the assigned worktree branch
  (see ../CNSTRUCT_WORKTREE_OWNERSHIP.md); `main` is integration, final validation
  and deliberate commits only. Never edit another session's worktree.
- Pushing `main` auto-deploys the Fly backend (`.github/workflows/fly-deploy.yml`); Vercel auto-deploys `desktop/` and `website/`
- Test suite must pass before any commit; run vistadetail/tests and experiments/draft/tests. See REPO_HEALTH for measured collection/results.

---

## Common Pitfalls

- `ReasoningLogger()` requires the sheet arg in smoke tests: `ReasoningLogger(sheet=None)`
- `fmt_inches(None)` returns `""`; guard with `if x is not None`
- `choices` fields always validate as strings even for int/float dtypes
- `to_row()` (CSV/Excel) emits A, B, C, D, G, J, K, O. Only `leg_e_in`, `leg_f_in`, `leg_h_in` (Type 16 run, also in aSa) and `leg_r_in` are UI/PDF-only — moving a dimension into one of those three drops it from the CSV
- After changing `to_row()` column count, update `TestBarRowToRow::test_to_row_length`
- The "Advanced" expander appears when any field is missing from PRIMARY_INPUTS
- New rule gives "unknown rule": you registered in one registry but not the other
- Diagrams run headless: keep `MPLBACKEND=Agg` assumptions (no GUI matplotlib calls)
- The PDF export renders the WHOLE gallery, so a new section view ships to
  customers the moment it is registered in `_SECTION_VIEW_FN` — check it reads
  at landscape-letter size, not just in the app's viewer
- A bar only gets a leader tag on a view whose renderer called `zone()` for it;
  no entry is a normal state, not a bug
