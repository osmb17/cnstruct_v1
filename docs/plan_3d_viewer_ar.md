# 3D Viewer + AR ("furniture store" projection) — Schema & Game Plan

2026-07-31; phases 1-2 built 2026-08-01, phases 3 + 3.5 built 2026-08-02.
Status: full flow implemented and browser-verified locally (share mint ->
QR -> /ar/{token} -> model streams from the public GET URL; Ghost/Solid/Off
concrete modes on both viewers; suite green at 988). Real-phone AR pass
(Android WebXR + iOS Quick Look) still pending a deploy — QR links to
localhost can't be scanned from another device. FastAPI gotcha recorded:
GET routes don't answer HEAD automatically; the AR page's liveness probe
needed an explicit @app.head route.

The goal: the product-page experience furniture stores have. A "View in 3D"
spinner in the app for any CAD-supported template, and an AR button that
places the cage on a real site at 1:1 scale from a phone.

**END GOAL (Waldo, 2026-08-01):** stand where the structure goes (e.g. a
G2 inlet), point a phone, see it there at true size, and judge whether it
fits. Everything below serves that moment; the phases are ordered by what
that moment still needs.

---

## Data flow

```
inputs ──> engine run ──> Geometry3D (web/rebar3d.py, already exists)
                              │  tube_mesh() per bar @ real dia, concrete shell,
                              │  check_geometry() gate (same as DXF/IFC)
                              ▼
                    make_glb_bytes() (web/glb_export.py, DONE)
                              │  binary glTF 2.0, no dependencies
                              ▼
                    POST /api/export/glb (api/main.py, DONE)
                              │  model/gltf-binary
                              ▼
              <model-viewer> in a modal (desktop/src, TODO)
                    │                        │
              orbit/zoom spinner      AR button (phase 2/3)
```

One geometry source of truth: the GLB reuses `_build_3d_geometry()`, so the
viewer can never disagree with the DXF/IFC files or the barlist. Templates
without 3D placement 400 cleanly, odd configs 422 exactly like DXF today.

## API contract

`POST /api/export/glb` — request body is the existing `GenerateRequest`
(template, inputs, job_info, call_ai:false). No new schema. Responses:

| Case | Status | Body |
|---|---|---|
| OK | 200 | GLB bytes, `model/gltf-binary`, Content-Disposition filename |
| Template has no 3D layout | 400 | detail: not available for X yet |
| Placement check failed | 422 | detail: config not verified, use defaults |

Rate-limited under the existing `/api/export` heavy prefix. Not Pro-gated
(parity with DXF/IFC).

## GLB internal schema (what the file contains)

- Units meters, +Y up (glTF spec), baked in: `(x,y,z)_in -> (x, z, -y) * 0.0254`.
  Real-world scale means AR placement is automatically 1:1.
- One glTF primitive per bar group. Material name = DXF layer name
  (`REBAR-<label>`), color = the group's ACI color, steel-ish PBR
  (metallic 0.55 / roughness 0.45). Smooth normals so tubes shade round.
- `material.extras = {mark, size, qty}` — the viewer can build a
  legend/BOM overlay straight from the file, no second API call.
- Concrete = one flat-shaded primitive, gray, `alphaMode: BLEND`,
  alpha 0.30, doubleSided. Ghosted shell by default; a viewer-side
  opacity slider or hide toggle is trivial (set material alpha at runtime).
- Size: full 8x6x20 box culvert = 0.44 MB (~17k tris). Phones are fine.

## Frontend plan (phase 1 — the spinner)

> SUPERSEDED 2026-08-03 (Waldo): the in-app spinner modal was cut after
> the first field test. Desktop 3D = the CAD download; "View in 3D" is
> now device-aware (ArShare.tsx): phones mint a share and jump straight
> to /ar/<token>, computers get the QR immediately. The sections below
> describe the retired modal for history.

- `@google/model-viewer` (installed). Lazy `import()` inside the viewer
  component only, so the ~300 KB gz never touches the main bundle until
  someone opens the viewer.
- `api.ts`: `fetchGlbUrl(template, inputs) -> object URL` (same
  fetch/auth/error pattern as downloadExport; caller revokes the URL).
- `components/Viewer3D.tsx`: modal using the existing
  `history-overlay`/`history-modal` pattern. `<model-viewer src=...
  camera-controls auto-rotate>` + template name header + a legend from
  material extras + Close. Error state shows the API's 400/422 detail
  verbatim (those strings are already user-facing).
- `App.tsx`: "View in 3D" button in the export menu's CAD block (gated by
  `CAD_3D_TEMPLATES`, same as Download 3D model), plus `show3D` state.

## Phase 2 — Android AR (nearly free)

Shipped as `ar ar-modes="webxr scene-viewer"` on the tag. Caveat found
during the build: Scene Viewer is an external app and needs a public GET
URL for the GLB, which our POST-only route doesn't give it, so on Android
the working path is WebXR (in-browser AR, works with the blob URL).
If Scene Viewer matters later, add a short-lived GET URL for the model.

## Phase 3 — get the model onto a phone on-site (the real unlock)

Nobody generates a barlist standing in a trench. The field flow is:
detailer opens the job at a desk, the viewer shows a QR code, the person
on-site scans it, AR opens. That needs:

1. **Short-lived GET URL for the model.** Today the GLB only exists behind
   a POST. Add a server-side model cache: POSTing the job returns a random
   token; `GET /api/model/{token}.glb` serves the bytes for ~1 hour, no
   auth (the unguessable token is the capability, like a share link).
   This also fixes the Scene Viewer limitation from phase 2 for free.
2. **A tiny AR handoff page** (`/ar/{token}` route in the React app):
   just model-viewer, full screen, AR button front and center. The QR in
   the desktop viewer points here.
3. **iOS = USDZ (Quick Look).** iPhones have no WebXR AR in Safari, so
   this is mandatory for the field, not optional. Preferred route:
   client-side conversion with three.js's USDZExporter on the handoff
   page (GLB is already in memory there; Safari accepts a blob anchor
   with rel="ar"), which keeps the Fly image lean. Fallback if Quick Look
   is picky about blobs: `usd-core` server-side (~100 MB image cost).

## Phase 3.5 — "does it fit" aids

- AR shows the ghosted concrete + cage; for fit checks, add a viewer
  toggle for a SOLID opaque envelope (fit is judged against concrete,
  not steel). Optionally an excavation/clearance box (envelope + working
  room) as a second ghosted shell — dimension source: template dims
  already in Geometry3D.dims.
- Expectation to set with users: ARKit/ARCore placement is honest to a
  few centimeters at room scale. Great for "does this 5'-6" box clear
  the curb and the gas line", not survey-grade.
- G2 Inlet / G2 Expanded (+ Top variants) are already in the supported
  list, so the named use case works the day phone delivery lands.

## Phase 4 — ideas parked (not committed)

- Click a bar -> highlight the group + flash its barlist row (needs
  model-viewer's scene-graph API or a switch to raw three.js; defer).
- Exploded view / mark labels floating on hotspots.
- GLB as a download target in CAD_TARGETS (Blender/Godot users).
- Marketing: bake a few GLBs into the website for an interactive hero.
  (DONE 2026-08-04: "3D & AR" section on cnstruct.io with three baked
  models, regenerated via scripts/bake_website_glbs.py.)

## Decisions taken (flag if wrong)

1. model-viewer over raw three.js: AR + orbit + lighting for free; we give
   up per-mesh picking until phase 4.
2. Viewer-only for now: GLB is not in the download menu.
3. Concrete ghosted at 0.30 alpha, toggle in the viewer, not a re-export.
4. No Pro gate (matches DXF/IFC).

## Test plan

- Engine side (extends `TestRebar3D`): GLB header/chunk structure parses,
  accessor/bufferView alignment, primitive count = groups + concrete,
  POSITION min/max within concrete bounds, runs for every LAYOUT_REGISTRY
  template at defaults.
- Frontend: `tsc -b` clean; manual dev-server pass (generate box culvert,
  open viewer, orbit, error path via an unsupported template).
