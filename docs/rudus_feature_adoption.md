# Rudus Feature Adoption Plan for CnstructPRO

> Historical design/report snapshot. Status and recommendations below describe
> that work at its recorded date, not current deployment or authorization.
> Current direction and priorities: [Mission](MISSION.md), [Roadmap](ROADMAP.md).

Source: Rudus v0.5 demo (Sahil Goel, AI takeoff for concrete), reviewed 2026-07-26.
Rudus is a quantity-takeoff platform; CnstructPRO is a rebar-extraction platform.
They share the same core loop (upload plan set, AI reads it, structured rows come
out, export to the estimator/shop). This doc maps every Rudus capability to what
CnstructPRO already has and what is worth adopting.

Most of the build lands in the PRO backend (VistaProgram repo, :8081) plus
`desktop/src/components/CnstructPro.tsx` and `desktop/src/proApi.ts` here.

## Feature map

| Rudus feature | CnstructPRO today | Verdict |
|---|---|---|
| Project list, PDF upload, per-page rendering | Have it: `uploadProJob`, job list, `proPageImageUrl` page images, progress events | Done |
| AI auto-names every sheet + auto-detects scale from the title block | Nothing; pages are just numbers | ADOPT, Phase 1 |
| AI chat grounded in the whole plan set ("find rebar specs, schedules, details across all sheets") | Ray exists but is engine-grounded (explains classic-generator derivations), not plan-grounded | ADOPT, Phase 1 |
| Detail bubble -> find every reference across all sheets, click-to-navigate pills | Rows already carry `GoverningDetailRef`; no navigation from it | ADOPT, Phase 1 |
| Select a schedule region on the sheet, chat generates conditions from it | Extraction is whole-PDF, no region-scoped "read this schedule" flow | ADOPT, Phase 2 |
| Ghost-overlay autocomplete while tracing (press Tab to place all similar) | No interactive canvas | Phase 3, rebar-flavored (verification, not tracing) |
| AI Scan: one click places all detected elements on a sheet | Closest analog is the extraction run itself; no on-sheet visualization of what was found where | ADOPT as provenance overlay, Phase 2 |
| Summary tab -> estimating spreadsheet, custom one-click export integrations | Done and better for our niche: XLSX/CSV/PDF plus aSa ReleaseExchange XML | Done |

## Phase 1: sheet intelligence and grounded chat (BUILT 2026-07-27)

Shipped frontend-side in this repo, no PRO backend changes needed: the sheet
index is derived from the SheetNumber column already in barlist.csv, PRO Ray is
a new /api/assistant/pro/chat route on the main API (client sends the job
context up), and detail pills ride on GoverningDetailRef/PlanViewRef.

1. **Sheet auto-index.** During extraction, have the PRO pipeline read each
   title block: sheet number, sheet name, stated scale. Store per-page metadata
   on the job; render a named page list in `CnstructPro.tsx` (like Rudus's Pages
   panel) instead of bare page numbers. Scale metadata is also the foundation
   for Phase 2/3 overlays.
2. **Plan-grounded Ray in PRO mode.** When a PRO job is open, give Ray the
   job's sheet index and extracted rows as context so it can answer "where is
   the footing schedule", "what size are the W3 dowels", "which sheets show
   wall sections". Keep classic Ray untouched (engine-grounded, lecture voice).
3. **Detail reference pills.** The barlist Ref column (`GoverningDetailRef`)
   becomes clickable: jump to the page image where that detail lives, and list
   every sheet that references it. This is Rudus's most-loved convenience and
   we already have the data on every row.

## Phase 2: region-scoped extraction and provenance overlay

4. **"Read this schedule" region select.** Let the user drag a box on a page
   image and send that region to the extractor/chat ("generate bar marks from
   this schedule", "re-read this bending schedule"). Rudus uses this for
   conditions; for us it is targeted re-extraction and correction, which feeds
   the existing feedback/triage loop.
5. **Provenance overlay (our version of AI Scan).** For each extracted row,
   show where on the sheet it came from: highlight the schedule row, callout,
   or plan region that produced it, with instance counts that justify Quantity.
   This turns review from "trust the table" into "see it on the plan", which is
   exactly the trust gap PRO has with detailers.

## Phase 3: interactive takeoff canvas (big lift, decide later)

6. Full Rudus-style tracing with ghost autocomplete and one-click AI scan
   placement. For rebar the payoff is count verification (e.g. confirm 46 P1
   footings that drive dowel quantities), not linear-foot takeoff. Only worth
   building after Phases 1-2 prove out and if PRO customers ask for quantity
   takeoff proper. Would need a real canvas layer (zoom/pan/vector overlay)
   in the React app.

## Explicitly not adopting

- Estimating-platform integrations marketplace (WinEst, Sage): our export
  target is shop/detailing (aSa XML), already shipped.
- Auto-scaling for measurement-based takeoff math: we adopt scale *detection*
  (metadata) in Phase 1 but defer measurement tools to Phase 3.
