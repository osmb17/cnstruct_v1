# CNSTRUCT Web Frontend

The React + Vite single-page app for CNSTRUCT (`app.cnstruct.io`). It talks to
the FastAPI backend (`api/main.py`) and is deployed to **Vercel**.

> Historically this bundle also shipped as a Tauri desktop app; that wrapper was
> retired on 2026-07-04. The wrapper and `IS_TAURI` flag are retired.

## Develop locally

Two processes: the API backend and the Vite dev server.

```bash
# 1. API backend (repo root) — Vite proxies /api to it (see vite.config.ts)
python3 -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload

# 2. Frontend dev server (this directory)
cd desktop
npm install       # first time only
npm run dev       # http://localhost:5180
```

## Build

```bash
npm run build     # tsc -b && vite build → dist/
```

Vercel runs this build. Set `VITE_CLERK_PUBLISHABLE_KEY` and the API base
(`VITE_API_BASE`, or leave empty for same-origin) in the Vercel project env.

## Requirements

- **Node.js** (React/Vite)
- **Python 3** with API deps: `pip install -r api/requirements.txt`

## PRO boundary

`proApi.ts` connects to the separate VistaProgram service using
`VITE_PRO_API_BASE` (localhost:8081 fallback). Classic uses `api.ts`.
See [Architecture](../docs/ARCHITECTURE.md) for current trust-boundary limits.
