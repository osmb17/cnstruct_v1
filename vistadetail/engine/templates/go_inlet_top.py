"""
Caltrans CIP Drainage Inlet Type GO -- the TOP by itself (DRAFT).

No barlist or standard detail exists for a GO top.  Rows are the whole-unit
GO wall steel over the top's height; every row is review-flagged.
See vistadetail/engine/templates/_inlet_top_draft.py.
"""

# Rules: vistadetail/engine/rules/inlet_top_draft_rules.py

from vistadetail.engine.templates._inlet_top_draft import InletTopDraftTemplate

TEMPLATE = InletTopDraftTemplate("GO", "Type 24 grate opening")
