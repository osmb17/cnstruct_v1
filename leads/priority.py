"""Commercial priority for the Vista Bids dashboard: deterministic and explainable.

Separate from the other two signals a lead carries:
  * rebar confidence (leads.rebar_score.rank): how strong the evidence of rebar is
  * advertisement state: planned (look-ahead) vs advertised (bidding now)

Priority answers one question: does this deserve Dane's attention now? Points
come only from published facts, and every point has a reason:

  +30  advertised and the bid date has not passed       (actionable now)
  +30/+20/+10/+3  published rebar >= 50 / 15 / 5 / >0 short tons
  +12  rebar likely (structural evidence) but no quantity published
  +10  structural scope named (bridge, culvert, retaining wall, foundation, ...)
  +15  an existing Vista customer has a verified role on this project
  +5   bids open within 30 days, or expected advertisement within 180 days
  low or excluded rebar confidence caps priority at Low.

High >= 50, Medium >= 20, else Low. Tons are Caltrans planning estimates;
nothing here estimates revenue, rebar package value or a quantity that was
not published.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Optional

from leads.rebar_score import STRUCTURAL, Ranking, _hits

HIGH, MEDIUM = 50, 20


@dataclass
class Priority:
    label: str                       # High | Medium | Low
    points: int
    reasons: list[str] = field(default_factory=list)


def priority(ranking: Ranking, ad_state: str, key_date: Optional[date], key_kind: str,
             title: str, description: str, contractors: list[dict[str, Any]],
             today: Optional[date] = None) -> Priority:
    today = today or date.today()
    pts, why = 0, []
    days = (key_date - today).days if key_date else None

    if ad_state == "advertised" and (days is None or days >= 0):
        pts += 30
        why.append("advertised now" + (f": bids open in {days} days" if days is not None else ""))
    elif ad_state == "advertised":
        why.append("advertised, but the bid date has passed")

    lb = ranking.rebar_lb
    if lb and lb > 0:
        tons = lb / 2000
        pts += 30 if tons >= 50 else 20 if tons >= 15 else 10 if tons >= 5 else 3
        why.append(f"Caltrans publishes {lb:,.0f} lb (~{tons:,.1f} short tons) of rebar (planning estimate)")
    elif ranking.tier == "likely":
        pts += 12
        why.append("structural evidence, but rebar quantity not established")

    structural = _hits(STRUCTURAL, f"{title}\n{description}")
    if structural:
        pts += 10
        why.append("structural scope: " + ", ".join(structural))

    customers = sorted({c["name"] for c in contractors if c.get("is_customer")})
    if customers:
        pts += 15
        roles = sorted({c["role_label"] for c in contractors if c.get("is_customer")})
        why.append(f"existing customer {', '.join(customers)} listed as {', '.join(roles).lower()}"
                   " (not proof they will bid)" if roles == ["Plan holder"] else
                   f"existing customer {', '.join(customers)}: {', '.join(roles).lower()}")

    if days is not None and ((key_kind == "bids_open" and 0 <= days <= 30)
                             or (key_kind == "expected_advertise" and 0 <= days <= 180)):
        pts += 5
        why.append(("bids open" if key_kind == "bids_open" else "expected to advertise") + f" in {days} days")

    label = "High" if pts >= HIGH else "Medium" if pts >= MEDIUM else "Low"
    if ranking.tier in ("low", "excluded"):
        label = "Low"
        why.append("not construction work" if ranking.tier == "excluded"
                   else "rebar confidence is low (non-structural scope)")
    return Priority(label, pts, why)
