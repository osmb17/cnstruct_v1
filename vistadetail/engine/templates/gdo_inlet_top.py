"""
Caltrans CIP Drainage Inlet Type GDO -- the TOP by itself (DRAFT).

No barlist or standard detail exists for a GDO top.  Rows are the whole-unit
GDO wall steel over the top's height; every row is review-flagged.
See vistadetail/engine/templates/_inlet_top_draft.py.
"""

# Rules: vistadetail/engine/rules/inlet_top_draft_rules.py

from vistadetail.engine.templates._inlet_top_draft import InletTopDraftTemplate

TEMPLATE = InletTopDraftTemplate("GDO", "Type 24 grate, double opening")
