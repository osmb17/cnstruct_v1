"""
Caltrans CIP Drainage Inlet Type GT3 -- the TOP by itself (DRAFT).

No barlist or standard detail exists for a GT3 top.  Rows are the whole-unit
GT3 wall steel over the top's height; every row is review-flagged.
See vistadetail/engine/templates/_inlet_top_draft.py.
"""

# Rules: vistadetail/engine/rules/inlet_top_draft_rules.py

from vistadetail.engine.templates._inlet_top_draft import InletTopDraftTemplate

TEMPLATE = InletTopDraftTemplate("GT3", "tandem grates, Type A curb")
