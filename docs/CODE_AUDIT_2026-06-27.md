# CNSTRUCT — Code Audit

**Date:** 2026-06-27
**Scope:** Full repository (Python engine, FastAPI sidecar, Streamlit app, Tauri/React desktop app, Next.js marketing site)
**Method:** Read-only static review. No files were modified. Tests were collected (not run). Findings carry exact `file:line` anchors; where a line came from a tool sweep it is marked *(verify line)*.

---

## Resolution status (updated 2026-06-28, commit `8efa5e5`)

Most findings were fixed and the changeset was adversarially reviewed before
landing on `main`. Test suite: 471 passing (4 new `_merge_identical` tests).

| Item | Status |
|---|---|
| 1.2 Gold CSV drops D/G/J/K/O | **Fixed** — CSV now round-trips Bend # + all 8 legs; old 3-leg CSVs still load |
| 1.3 Sidecar wildcard CORS | **Fixed** — restricted to Tauri/localhost origins (regex), `CNSTRUCT_CORS_ORIGINS` override |
| 2.1 Merge ignores bend geometry | **Fixed** — merge key now includes bend type + all displayed legs; direct unit tests added |
| 2.2 Test-count doc drift | **Fixed** — CLAUDE.md + api docstring corrected (471) |
| 2.4 Tracked journal / local settings | **Fixed** — untracked + gitignored; stray root DB removed |
| 2.5 Tauri CSP disabled | **Fixed** — CSP set (locks connect-src, allows data: images + dev HMR). *Needs a rebuild smoke-test to confirm at runtime.* |
| 2.7 Silent `except: pass` in pipeline | **Fixed** — now `log.warn` |
| 1.1 Gold override input-blind | **Partial** — override rows now flagged in the Review column (loud surfacing); full input-scoping still open |
| 2.6 Placeholder site copy | **Owner** — left as an intentional placeholder per Waldo |
| 3.1 / 3.2 Duplicated splice / spacing helpers | **Deferred** — speculative refactor, skipped to avoid regression risk during consolidation |
| 3.3 Hardcoded ASSUMPTION constants | **By design** — domain calls for Dane |
| Build: two-app confusion | **Fixed** — `build-app.sh` auto-installs to /Applications, builds `.app` only |

Items below are kept as the original point-in-time record.

---

## 0. How to read this

Findings are grouped by severity. Each one says whether it is **confirmed** (I read the code and reproduced the reasoning) or **flagged** (worth a look, lower confidence). Severity is about *this* product: a single-user, local-first desktop tool plus a public marketing site and a Streamlit deployment. None of this is a remote multi-tenant service, which keeps most security findings at moderate rather than critical.

Overall: the architecture is sound. The engine is cleanly separated from every UI, the SQL layer is parameterized, no live secrets are committed, and the sidecar binds to loopback only. The issues below are mostly **governance, correctness-edge-cases, and hygiene**, not structural defects.

---

## 1. High severity

### 1.1 Gold-override replaces *all* output for a template regardless of inputs — confirmed
`vistadetail/engine/gold_overrides.py:65` (`load_gold_override`) keys only on `template_name`. `vistadetail/engine/calculator.py:53-65` runs this *before* validation and *before* any rule, and returns the CSV verbatim.

Consequence: if `vistadetail/overrides/Box_Culvert.csv` exists, **every** Box Culvert run returns those exact bars — a 4 ft span and a 12 ft span produce identical barlists, silently, with no dimension check. The only signal is a line in the reasoning log; the barlist itself looks normal.

*Currently latent:* `vistadetail/overrides/` is empty on disk, so nothing is overridden today. The risk is operational — the first time someone exports a gold CSV for a template, that template stops responding to inputs until the file is deleted.

Recommendation: scope overrides by a hash of the validated inputs (or at least the governing dimensions), or render the "GOLD OVERRIDE ACTIVE" notice somewhere the estimator cannot miss (banner on the barlist, not just the log).

### 1.2 Gold-override CSV round-trip drops bend dimensions D/G/J/K/O — confirmed
`save_gold_override` writes only `Leg A/B/C` (`gold_overrides.py:175-194`) and `_row_to_barrow` reads only `Leg A/B/C` (`gold_overrides.py:138-155`). But the barlist model and CSV export carry **A,B,C,D,G,J,K,O** (`calculator.py:456-457`).

Consequence: "export current barlist as gold, then reload it" is **lossy** for every multi-bend shape (notched hoops, S-bars, Type-13/14 shapes). The reloaded override loses D/G/J/K/O, so the detail drawing and stock-length math degrade silently. This compounds 1.1: the lossy copy then becomes the permanent output.

Recommendation: make the gold CSV columns match `barlist_to_rows` exactly (all eight legs), or refuse to export/round-trip shapes whose dimensions the CSV can't represent.

### 1.3 Local sidecar API is unauthenticated with wildcard CORS — confirmed (moderate-to-high)
`api/main.py:77-82` sets `allow_origins=["*"]`, `allow_methods=["*"]`, `allow_headers=["*"]`. The sidecar binds to `127.0.0.1` only (`api/sidecar.py:91`), on a **now-public fixed port 8765** (`desktop/src-tauri/src/lib.rs:9`, `desktop/.env.production:3`).

Loopback binding blocks the LAN, which is the main mitigation. But it does **not** block a malicious web page open in the user's own browser: while the desktop app is running, any site's JavaScript can reach `http://127.0.0.1:8765/api/*`, and the wildcard CORS policy lets it read the responses. With no auth token, that page could:
- `GET /api/history` — exfiltrate saved job data (project names, job numbers, detailer names) (`api/main.py:384`).
- `POST /api/assistant/chat` — spend the user's Anthropic credits (`api/main.py:460`).
- `POST /api/assistant/key` — overwrite the stored API key (`api/main.py:450`).

The code comment already flags "tighten before any public web deploy" — the gap is that for a desktop sidecar, *localhost is already reachable from the browser*. Recommendation: restrict `allow_origins` to the Tauri app origin, and/or have the Tauri shell inject a per-launch bearer token that the API requires. This is the single most worthwhile hardening item.

---

## 2. Medium severity

### 2.1 Row-merge ignores bend geometry — confirmed (latent correctness risk)
`_merge_identical` (`calculator.py:436-448`) keys on `(mark, size, round(length_in,3), shape)` and sums `qty`, keeping the **first** row's legs. Two genuinely different bent bars that happen to share mark+size+length+shape but differ in leg A/B/C/D would be folded into one, and the second geometry is lost.

Because numeric marks are assigned *after* the merge (`calculator.py:88`, `_apply_numeric_marks:396`), the merge runs on the letter marks the rules set — so collisions depend on two rules emitting the same letter mark with coincidentally equal length. Plausibility is moderate, not high, but the failure is silent. Recommendation: include the leg dimensions (and `bend_type`) in the merge key.

### 2.2 Documentation drift on the test count — confirmed
Actual: **467 tests collected** (`pytest --collect-only`). `CLAUDE.md` cites three different, all-wrong numbers: 462 (line 12), 392 (line 35), 243 (line 184). The `api/main.py:5` docstring also says "462-test suite." Pick one source of truth and update the rest; this directly affects the "must stay green before commit" gate.

### 2.3 No CI and no lint/type configuration — confirmed
There is no `.github/workflows/`, and no `ruff`/`mypy`/`flake8`/`pyproject.toml`/`pre-commit` config at the root. The 467-test suite is the project's stated safety net but nothing enforces it on push — it depends on a human remembering to run it. For a tool whose output goes onto fabrication drawings, a CI job that runs the suite on every push/PR is high-value and low-effort.

### 2.4 Tracked machine-local artifacts — confirmed
- `web/cnstruct_history.db-journal` is **tracked**. The `.gitignore` pattern `*.db` (line: "SQLite databases") catches `*.db` but **not** the `-journal` sidecar file, so a SQLite journal — potentially holding fragments of real job data — slipped into version control.
- `.claude/settings.local.json` is tracked. It contains only local permission config (no secrets), but it is machine-specific and normally belongs in `.gitignore`.

Recommendation: add `*.db-journal`, `*.db-wal`, `*.db-shm` and `.claude/settings.local.json` to `.gitignore`, and `git rm --cached` the journal file.

### 2.5 Tauri CSP is disabled — confirmed
`desktop/src-tauri/tauri.conf.json:26` sets `"csp": null`, disabling Content-Security-Policy for the app webview. The capability grant itself is appropriately minimal (`capabilities/default.json` grants only `core:default`, no broad `fs`/`shell`), which limits blast radius — but a real CSP (`default-src 'self'`) is cheap defense-in-depth against injected/inline script, especially given the app renders engine-generated SVG/HTML.

### 2.6 Placeholder marketing copy is live in source — confirmed
`website/src/components/WhyCnstruct.tsx:8-9` ships a feature card titled `"Placeholder"` with body `"Placeholder until I have an idea."` (awaiting copy from Dane per the comment on line 3). Must be replaced before any public launch of cnstruct.io.

### 2.7 Silent exception swallowing in the generation pipeline — confirmed
- `calculator.py:63-64` and `calculator.py:118-119` — `except Exception: pass` around `store.log_run(...)`. The intent ("never let logging break generation") is reasonable, but a *bare* swallow means a persistently failing correction store is invisible. Log it via `log.warn(...)` instead of `pass`.
- `gold_overrides.py:222-223` — read failure masked as `rows = -1` in the override listing.

---

## 3. Low severity / hygiene

### 3.1 Duplicated splice-with-lap logic across rule files — flagged
Three near-identical "split a long run into stock lengths with a Class-B lap" implementations:
`concrete_header_rules.py:35-77`, `seatwall_rules.py:36-74`, `sound_wall_rules.py:37-63` *(verify lines)*. If the ACI lap basis changes, it must change in three places. Extract a shared `hooks.py` helper.

### 3.2 Repeated `floor(dimension / spacing)` quantity math — flagged
The same spacing-count pattern is open-coded across `equipment_pad_rules.py`, `slab_on_grade_rules.py`, `flat_slab_rules.py`, `fuel_foundation_rules.py`, `dual_slab_rules.py`, `collar_rules.py` *(verify lines)*. A single `qty_at_spacing(dim_in, spacing_in)` helper would remove the drift risk.

### 3.3 Hardcoded engineering ASSUMPTION constants — flagged (by design, but worth surfacing)
Several rule modules embed unconfirmed field-practice defaults as module constants, e.g. `cage_rules.py:10-22` (embed 6", lap 3'-0", confinement 3"/6"), `collar_rules.py:10` (9" o/c), `equipment_pad_rules.py:350` (12" dowel embed). These are documented inline as ASSUMPTIONs but can only be changed by editing source. This matches the project's known "anchor to plan, confirm with Dane" posture — the suggestion is only to keep a single registry of these so they're auditable in one place rather than scattered.

### 3.4 Inconsistent rounding precision in inlet rules — flagged
`inlet_wall_rules.py` rounds the same `gut_dim * 1.5` style calculation to 4 decimals in one place and 2 in another *(verify lines ~382/608/985)*. Cosmetic today (final lengths pass through `fmt_inches` → nearest 1/8"), but worth standardizing on a `round_dimension()` helper to avoid future compounding.

### 3.5 Index-based React list keys — flagged
`desktop/src/components/AssistantChat.tsx`, `BarlistTable.tsx`, `ReasoningLog.tsx` use array index as `key` *(verify lines)*. All three lists are append-only / read-only slices, so the risk is currently nil; switching the barlist table to `key={b.mark}` would future-proof it against sort/filter features.

### 3.6 Fixed sidecar port has no fallback — flagged
The dev/prod port split (8000 vs 8765) is well-reasoned and documented (`desktop/src-tauri/src/lib.rs:8-9`). The minor gap: 8765 is a hard constant with no "port busy → pick another" path, so a second instance or an unrelated process on 8765 makes the app fail to reach its sidecar. Low impact for a single-user app.

### 3.7 Long, multi-responsibility functions — flagged
`app.py` (2,158 lines) is a single Streamlit script mixing UI, validation, export, diagrams, history, and assistant chat. In the engine, `junction_structure_rules.py::rule_junc_hoops` and `wingwall_rules.py::rule_ww_type_e` are 110-160 line functions *(verify lines)*. Workable, but each is now large enough that targeted extraction would lower regression risk.

---

## 4. What is in good shape (verified)

- **Engine/UI separation** — `vistadetail/engine/` has no Streamlit/Tauri imports; the same `generate_barlist` backs the Streamlit app, the FastAPI sidecar, and the Excel bridge. This is the strongest part of the design.
- **SQL is parameterized** — `api/history.py` uses bound parameters everywhere (`save_run`, `list_runs`, `load_run`, `delete_run`); no injection surface.
- **No live secrets committed** — `.env.example` is a template; `desktop/.env.production` holds only the local API base; the Anthropic key lives per-machine in `~/Library/Application Support/CNSTRUCT/config.json` and is never bundled (`api/assistant.py`).
- **Loopback-only sidecar** — binds `127.0.0.1` (`api/sidecar.py:91`), with a parent-PID watchdog so it doesn't outlive the app and hold the port.
- **Stale-key guard** — `calculator.py:388-393` raises at import if `_REF_MAP` drifts from `RULE_REGISTRY`, a nice self-checking invariant.
- **Dependencies are lockfile-backed on the JS side** — both `website/` and `desktop/` ship `package-lock.json`; Python deps are range-pinned (no lockfile, acceptable for the deploy target).

---

## 5. Suggested priority order

| # | Item | Severity | Effort |
|---|------|----------|--------|
| 1 | Restrict sidecar CORS / add per-launch token (1.3) | High | Low |
| 2 | Make gold CSV carry all 8 legs (1.2) | High | Low |
| 3 | Scope or loudly surface gold overrides (1.1) | High | Med |
| 4 | Add `bend_type`+legs to merge key (2.1) | Med | Low |
| 5 | Add CI running the 467-test suite (2.3) | Med | Low |
| 6 | Fix the test-count docs + untrack `*.db-journal` / local settings (2.2, 2.4) | Med | Low |
| 7 | Enable a Tauri CSP (2.5) | Med | Low |
| 8 | Replace placeholder site copy (2.6) | Med | Low |
| 9 | Log instead of `pass` in the store hooks (2.7) | Low | Low |
| 10 | De-duplicate splice / spacing helpers (3.1, 3.2) | Low | Med |

---

*Read-only audit. Line numbers marked "verify line" came from an automated sweep and should be confirmed before acting. Engineering ASSUMPTION constants (3.3) are domain calls for Dane, not code defects.*
