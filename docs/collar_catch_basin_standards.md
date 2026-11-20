# Concrete collars & catch basins — governing standards (research, 2026-11-07)

Which document governs each template variation, and what kind of rule each
number is. Do not merge Caltrans and Greenbook geometries into one template.

Legend for every value we use:
**D** drawing-specified · **STD** set by a standard · **SHOP** Vista shop
convention (seen on Vista lists) · **EST** estimator allowance · **?** needs Dane.

## Concrete collars

| Variation | Governing document | What it fixes | Status in Classic |
|---|---|---|---|
| Rectangular collar block around one pipe (engineered detail) | The project's own collar detail | W, H, L, bar size/spacing, clears, min concrete — all **D** | `Rectangular Concrete Collar (Draft)` v0.1 (this branch) |
| Circular collar at a pipe angle point / joint, RCP 12"–72" | **SPPWC Standard Plan 380-4** "Concrete Collar for RCP 12" through 72"" (Greenbook 2021, local copy `greenbook2.pdf` p.113–114) | L and T by pipe D (table), #4 @ 12" longitudinal, circular ties: 3 (≤30") / 4 (33"–57") / 5 (60"–72"); tie diameter = D + 2·wall + T (Note 8); reinforce when D > 21" or end gap ≥ 3" (Note 9); Grade 40 (Note 7); > 72" needs special detail | **Not built** — no Vista barlist yet (see Q CC-6) |
| Same circular family, city plate | Oxnard Plate 512 (2002), closely follows the SPPWC 380 table | same D/L/T table and tie rules | reference only |
| Two-pipe encasement collar at a fitting | Project detail (e.g. Soledad Cyn LA4530) | kinked longitudinals, U-pairs lapped 24", end bars | out of scope for v0.1 (single-pipe model fits only partly) |
| Pipe-through-wall collar | Project detail (e.g. Simi WQCP headworks) | stirrups, diagonals, EF horizontals | out of scope |

The reference image's "TYPE PC-1 / PC-2 concrete collar connection" and
"SW-211 storm sewer pipe connections" are Iowa (SUDAS / Iowa DOT 4020.211)
details — not a California standard, so not used here.

## Catch basins

| Variation | Governing document | What it fixes | Status |
|---|---|---|---|
| Curb-opening catch basin | **SPPWC 300-4** (+ 301–307 variants) for geometry; **SPPWC 309-3 sheet 1** for steel | 309-3 table by max W and max V: wall t, top slab tf, A&B / C / D / E / F / G bars (e.g. #4 @ 12"/18", #5 @ 15"); W > 28' or B > 4' "see plans"; 2" clear, 3" clear bottom | Not built |
| Grating catch basin | SPPWC 303-4/304-4/305-4 for geometry; **SPPWC 309-3 sheet 2** for steel | V ≤ 4': t 6", G bars #4 @ 10"; V ≤ 8': 8", #4 @ 6"; V ≤ 12': 10", #5 @ 6"; V > 12' see plans; bars terminate 2" from face | Not built — **best first standard catch basin**: smallest table, one bar family |
| Caltrans drainage inlets (G, GO, GDO, GT, OS, OL, GOL) | Caltrans 2025 D72A–D72G, D73A–D73G, D74 (Revised Standard Plans, mid-cycle update 2026-04-20) | per-sheet tables | Existing Classic inlet templates |
| Engineered rectangular vault ("catch basin" on Yara Port Hueneme) | Project drawings only — Dane: engineered, not off a standard | everything **D**; extras (standees, spreaders, drain supports, opening trim) **SHOP/EST** | `Catch Basin (Draft)` v0.1, 11 open questions (VistaProgram docs/DANE_QUESTIONS.md §A) |

## Sources

- Caltrans 2025 Standard Plans and Specifications:
  https://dot.ca.gov/programs/design/2025-ccs-standard-plans-and-standard-specifications
  (TOC: …/2025-standard-plans-toc). Inlet sheet grouping per the Caltrans
  Standard Plans User Guide for drainage inlets.
- SPPWC (Greenbook) 2021, Public Works Standards, Inc. — copyrighted; local
  scanned copy under `../VistaProgram/data/standards/greenbook/` (not in Git).
  Plan index `../research/greenbook/greenbook_plan_index.json`.
- City of Burbank storm drain plan list (cites SPPWC 380 for RCP collars).
- City of Oxnard Plate 512 "Concrete Collar":
  https://oxnard.gov/wp-content/uploads/Plate-512-Concrete-Collar.pdf
- ACI 318-19 Table 20.6.1.3.1 (3" cover cast against earth) — already cited
  by `collar_rules.py`.

Greenbook values above were read off the scanned sheets by eye for scoping.
Before any engine table is built from them they must be hand-transcribed and
cell-verified, per CLAUDE.md.
