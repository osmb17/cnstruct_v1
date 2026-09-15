"""Incomplete geometry reviews; unplaced schedule rows have no leaders."""
from html import escape
from vistadetail.engine.schema import fmt_inches
from .svg import Canvas, View


def envelope(title, width, height, *, horizontal_label, vertical_label):
    v = View(0, 0, width, height)
    c = Canvas(v)
    c.sheet_frame(title, "ENVELOPE ONLY · REINFORCEMENT PLACEMENT PENDING",
                  f"SCALE {v.scale_label}")
    c.polyline("concrete", [v.p(0, 0), v.p(width, 0),
                            v.p(width, height), v.p(0, height)],
               "constr", eid="review-envelope", close=True)
    c.dim_h(v, 0, width, 0, v.bottom + 12,
            f"{horizontal_label} = {fmt_inches(width)}", eid="dim-width")
    c.dim_v(v, 0, height, width, v.right + 12,
            f"{vertical_label} = {fmt_inches(height)}", side="right", eid="dim-height")
    return c.to_svg()


def schedule(bars):
    rows = []
    for b in bars:
        values = (b.rule_mark, b.size, str(b.qty), fmt_inches(b.length_in),
                  str(b.bend_type or b.shape), b.notes)
        rows.append('<tr>' + ''.join(f'<td>{escape(v)}</td>' for v in values) + '</tr>')
    return ('<h3>Engine schedule — placement unresolved</h3><table><thead><tr>'
            '<th>Mark</th><th>Size</th><th>Qty</th><th>Stock length</th>'
            '<th>Bend</th><th>Engine notes</th></tr></thead><tbody>'
            + ''.join(rows) + '</tbody></table>')
