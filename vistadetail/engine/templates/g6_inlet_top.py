"""
Caltrans CIP Drainage Inlet Type G6 -- the TOP by itself (DRAFT).

No barlist or standard detail exists for a G6 top.  Rows are the whole-unit
G6 wall steel over the top's height; every row is review-flagged.
See vistadetail/engine/templates/_inlet_top_draft.py.
"""

# Rules: vistadetail/engine/rules/inlet_top_draft_rules.py

from vistadetail.engine.templates._inlet_top_draft import InletTopDraftTemplate

TEMPLATE = InletTopDraftTemplate("G6", "same-slope gutter, legacy variable-L model")
