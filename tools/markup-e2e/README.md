# Front Desk Markup: headless end-to-end check

`markup-e2e.mjs` starts a local stack, drives Front Desk Markup in system Chrome
(headless, temporary profile), checks the result, stops everything and removes
its temp files. It prints `markup e2e: PASS` and exits 0, or `markup e2e: FAIL: …`
and exits 1.

```bash
cd tools/markup-e2e
npm ci
node markup-e2e.mjs
```

## What it starts

| Piece | Where | How |
|---|---|---|
| PRO API (VistaProgram `src/cnstruct_api.py`) | `http://127.0.0.1:<free port>` | `run_api_server` with a temp DB and out dir; `CNSTRUCT_DEV_OPEN=1`, `CNSTRUCT_FRONTDESK_ENABLED=1`, `CNSTRUCT_FRONTDESK_MARKUP_ENABLED=1`, `CNSTRUCT_ALLOWED_ORIGINS` = the desktop origin, backups off, AI reading / Gmail / model keys set empty |
| Desktop (`desktop/`, Vite) | `http://localhost:<free port>` | `VITE_LAYOUT_PREVIEW=1` (no Clerk), `VITE_PRO_API_BASE` = the API, `VITE_MARKUP_BUNDLE_URL` = the bundle server |
| Open PDF Studio bundle (`markup-host/dist`) | `http://127.0.0.1:<free port>/ops/<version>/` | a small Node static server applying the `headers` of `markup-host/vercel.json` |

**Free space.** The marked-copy store refuses a save that would leave less than
20% of the volume free. When the temp volume is under that, the script starts
the API with the store's constructor override (`MarkedCopyStore(free_floor=…)`)
set to 1% for that temp API only; the check itself still runs. With enough free
space the production 20% is kept. The script prints which one it used.

## Data and network

Synthetic only: two generated one-page PDFs (upright, and `/Rotate 90`) attached
to a generated `.eml` (example.com addresses). No real drawing, customer or
address. Every browser request outside the three local origins is recorded,
blocked and fails the check. No model is called (AI reading is off and no key
is passed). The Classic API (`/api` via the Vite proxy) is not started; its 502s
in the console are expected and do not fail the check.

## Flow and assertions

For each PDF: open Front Desk → upload the `.eml` (once) → Mark up → wait for the
app's `geopend` → `app.run pdf_create_annotation` (textbox, measureDistance) →
Ctrl+S in the app's frame → the header shows "marked copy, version 2"; the
summary route lists copy 1 with exactly version 1 (base 0); the original's
SHA-256 is unchanged (summary, stored attachment bytes); the marked file reads
back. Close (no question, nothing unsaved) and reopen: both markups are listed at
the coordinates they were placed. At the end: no request left the local
origins, no CSP violation (reported from every frame), no unexpected dialog.

## Paths (env overrides)

| Variable | Default |
|---|---|
| `MARKUP_E2E_BACKEND` | `../VistaProgram-marked-copies` beside this checkout |
| `MARKUP_E2E_PYTHON` | `<backend>/.venv/bin/python`, else `VistaSteel/VistaProgram/.venv/bin/python` |
| `MARKUP_E2E_BUNDLE_HOST` | `<repo>/markup-host`, else `worktrees/markup/cnstruct_v1-bundle-host/markup-host` (must contain a built `dist/`) |
| `MARKUP_E2E_OPS_VERSION` | the single version folder under `dist/ops/` |
| `MARKUP_E2E_CHROME` | `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome` |
| `MARKUP_E2E_KEEP=1` | keep the temp folder (and a `failure.png` on failure) |

`desktop/node_modules` must be installed (`npm ci` in `desktop/`).
