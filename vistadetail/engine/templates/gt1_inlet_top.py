"""
Caltrans CIP Drainage Inlet Type GT1 -- the TOP by itself (DRAFT).

No barlist or standard detail exists for a GT1 top.  Rows are the whole-unit
GT1 wall steel over the top's height; every row is review-flagged.
See vistadetail/engine/templates/_inlet_top_draft.py.
"""

# Rules: vistadetail/engine/rules/inlet_top_draft_rules.py

from vistadetail.engine.templates._inlet_top_draft import InletTopDraftTemplate

TEMPLATE = InletTopDraftTemplate("GT1", "tandem Type 18 grates, Type D curb")
