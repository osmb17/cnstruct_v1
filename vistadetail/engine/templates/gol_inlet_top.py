"""
Caltrans CIP Drainage Inlet Type GOL -- the TOP by itself (DRAFT).

No barlist or standard detail exists for a GOL top.  Rows are the whole-unit
GOL wall steel over the top's height; every row is review-flagged.
See vistadetail/engine/templates/_inlet_top_draft.py.
"""

# Rules: vistadetail/engine/rules/inlet_top_draft_rules.py

from vistadetail.engine.templates._inlet_top_draft import InletTopDraftTemplate

TEMPLATE = InletTopDraftTemplate("GOL", "the grate box of a GOL, extension steel not included")
