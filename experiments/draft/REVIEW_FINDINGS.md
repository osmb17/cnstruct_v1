# Inlet placement audit

2026-09-15: user confirmed **2 inches** for the G5 drawn offset. The local
CS crank review now uses this value and preserves the engine's 6-inch
diagonal length. The existing 1.5-inch schedule offset and stock length are
unchanged and disclosed on the sheet. This resolves the drawing offset;
curb installation and stock-length reconciliation remain pending.

G3/G5 and G4/G6 sheets are envelope reviews, not completed reinforcement
details. Their engine schedules remain visible in the central gallery.

* G4/G6 `_gt_geometry` computes `int_l = l_in - 2*t_in` and bar lengths
  `l_in - 6`, `w_in - 6`. The drafting adapter previously added wall thickness
  twice. Exterior dimensions now match the legacy engine contract.
* G4/G6's previous renderer invented an 8-inch top slab, omitted the grate
  opening, drew hoops as straight lines, assigned different wall directions
  to opposite sides of one section, and placed three generic dot courses.
  Those placements have been withdrawn. Section envelopes measure H from
  flowline to grate; they assert no slab thickness or top profile.
* G3's 12-inch VC/VB leg difference does not establish the exact curb profile.
  The former adapter also retained VB on the curb side beneath VC.
* G5's former CS path extended beyond its assumed curb outline. The engine's
  `BEND_TYPE_0_FIXED_IN` documents schedule C=1.5 inches versus detail offset
  2 inches. The previous renderer mixed those quantities and did not retain
  the prescribed diagonal length. Curb placement needs resolution against
  the relevant detail before either interpretation can be represented.
* CH's total count did not establish the four vertical dot positions used in
  the former section. Those positions were unsupported.

No engine calculation changed. Rebuild review outputs with
`python3 -m experiments.draft.render_g35` and
`python3 -m experiments.draft.render_g46`; each refreshes the central index.
Next: establish dimensioned curb/deck profiles from the existing reference
assets, resolve G5's offset conflict, then restore physically placed bars
with containment, segment-length and leader-anchor checks.
