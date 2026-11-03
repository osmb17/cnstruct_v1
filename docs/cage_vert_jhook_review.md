# Circular Cage: 180° J-hook verticals (provisional)

Status: **PROVISIONAL, pending Dane.** Opt-in only (`vert_hook = "180 J-hook bottom"`);
the default (`"None"`) is unchanged and every existing job, gold and quantity is identical.

## What the `Hook` row is, and is not

* `shape = "Hook"` is a **provisional single-ended shape**: a straight body `B`
  (hole depth − top/bottom clearance, the existing vertical length) with one 180° hook at
  the bottom. It records that the drawing calls a hooked bar; it is not a fabrication shape.
* **No bend type is assigned** (`bend_type = ""`). Chart Type 1 is a straight bar with 180°
  hooks at *both* ends (A, G, J), so it is not used for a single J-hook.
* **No fabrication cut length.** `length_in = 0.0`, i.e. `BarRow.length_withheld`, on every
  path, including when a hook leg is drawn. There is no confirmed 180° bend deduction
  (`shape_1` is a 90° table) and chart note 1 says A is not out-to-out on 180° hooks.
* Hook leg `A`: a drawn leg (`vert_hook_leg_in > 0`) is recorded with drawing provenance;
  otherwise it stays blank. No default (5", 7", 9", CRSI, ACI 4db or estimator value) is applied.
* Every hooked row carries a review flag ending "Review required before fabrication".

## How outputs treat a withheld length

| Output | Behaviour |
|---|---|
| Review grid / CSV / XLSX / PDF barlist | `WITHHELD - REVIEW` instead of `0'-0"` |
| Thumbnail | dashed "SHAPE: REVIEW" glyph (not the 90° L SVG, not the Type 1 drawing) |
| Plain XML | no `length_in`; `length_withheld="true"` plus `review_flag` |
| aSa release XML | `ReleaseWithheldError` naming the marks; nothing is released |
| Edited export | explicit "cut length withheld, review required" error until a reviewer types a length |
| Assistant diff | length reported as absent with `length_withheld`, never 0 |

`length_withheld` is generic: the existing rectangular-cage pedestal rows (already stored as
0.0) now also show `WITHHELD - REVIEW` instead of `0'-0"`.

## Outstanding before this can be relied on

1. **API HTTP 500 on blocked release.** `make_release_xml` raises `ReleaseWithheldError`
   (a `ValueError`), but `api/main.py` does not catch it in `export_xml_asa` or the
   `format == "xml-asa"` route, so the user sees a generic 500. No file is produced, so
   nothing is fabricated, but the message is lost. Needs `except ValueError` → 422 in both.
2. **Incomplete weights.** Withheld rows contribute nothing to weight totals. The PDF
   material takeoff says so ("Incomplete: excludes N bar(s) …"); the XML, XLSX, UI and
   assistant totals are simply lower with no note.
3. **Scorer compatibility.** The benchmark scorers do not yet map `Hook`: VistaProgram
   `score.canon_shape` and vbench `_shape_key` need `Hook`/`hooked` → the single-hook class
   (`L` in the gauntlet vocabulary), otherwise a correct hooked vertical scores as a shape miss.
4. **Not wired into PRO.** VistaProgram vendors the cage engine (pinned in
   `vistadetail/UPSTREAM_CAGE.json`) and its param-solver bridge only flags
   `vertical_end_hook`. PRO is unchanged until this lands, is re-vendored, and the bridge
   sets `vert_hook`. That bridge change is deliberately out of scope here.

## Decisions needed from Dane

* Which bend type covers a single 180° J-hook?
* The 180° bend deduction, and whether `J` counts toward cut length.
* The shop's "STANDARD 180° J-HOOK" dimensions (and what an estimator "0-9" means).
* Whether the straight body stays hole depth − clearances when the bottom is hooked.
