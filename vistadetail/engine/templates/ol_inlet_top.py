"""
Caltrans CIP Drainage Inlet Type OL -- the TOP by itself (DRAFT).

No barlist or standard detail exists for a OL top.  Rows are the whole-unit
OL wall steel over the top's height; every row is review-flagged.
See vistadetail/engine/templates/_inlet_top_draft.py.
"""

# Rules: vistadetail/engine/rules/inlet_top_draft_rules.py

from vistadetail.engine.templates._inlet_top_draft import InletTopDraftTemplate

TEMPLATE = InletTopDraftTemplate("OL", "the OS box of an OL, extension steel not included")
