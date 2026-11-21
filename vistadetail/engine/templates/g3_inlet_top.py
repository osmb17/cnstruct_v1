"""
Caltrans CIP Drainage Inlet Type G3 -- the TOP by itself (DRAFT).

No barlist or standard detail exists for a G3 top.  Rows are the whole-unit
G3 wall steel over the top's height; every row is review-flagged.
See vistadetail/engine/templates/_inlet_top_draft.py.
"""

# Rules: vistadetail/engine/rules/inlet_top_draft_rules.py

from vistadetail.engine.templates._inlet_top_draft import InletTopDraftTemplate

TEMPLATE = InletTopDraftTemplate("G3", "curb on one 3' wall")
