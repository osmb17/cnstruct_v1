"""Deterministic, explainable rebar-opportunity ranking (no LLM).

Tiers, strongest evidence first:
  confirmed  the source publishes a bar reinforcing steel quantity > 0
             (Caltrans look-ahead: a planning estimate, NOT a takeoff)
  likely     published structural concrete or a bridge capital estimate, or
             the scope names reinforced-concrete work (bridge, culvert,
             retaining wall, abutment, headwall, seismic, scour, footing,
             foundation, sound wall, inlet/drainage structure, ...)
  low        the scope is clearly non-structural construction (landscaping,
             striping, seal coat, roofing, ...) with no evidence above
  excluded   not construction at all (janitorial, IT services, office
             supplies, insurance, ...) with no evidence above
  unknown    everything else — the safe tier for an ambiguous listing, which
             is kept and shown rather than discarded

"Concrete" alone never makes a lead likely (curbs, sidewalk, barrier and
pavement often carry no rebar package). A total contract or capital
estimate is never treated as rebar value; it is only shown as context.
Every point carries a reason that names the source field it came from.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Optional

STRUCTURAL = [
    (r"\bbridges?\b", "bridge"), (r"\bbox culverts?\b", "box culvert"), (r"\bculverts?\b", "culvert"),
    (r"\bretaining walls?\b", "retaining wall"), (r"\babutments?\b", "abutment"),
    (r"\bheadwalls?\b", "headwall"), (r"\bwing ?walls?\b", "wingwall"),
    (r"\bseismic\b", "seismic work"), (r"\bscour\b", "scour mitigation"),
    (r"\b(over|under)(crossing|pass)(es)?\b", "over/undercrossing"), (r"\binterchange\b", "interchange"),
    (r"\bsound ?walls?\b", "sound wall"), (r"\bfootings?\b", "footing"), (r"\bfoundations?\b", "foundation"),
    (r"\b(drainage|drain) (inlets?|structures?)\b", "drainage structure"),
    (r"\bstructural (concrete|conc)\b", "structural concrete"), (r"\bpump(ing)? station\b", "pump station"),
    (r"\b(waste)?water treatment\b", "treatment plant"), (r"\breservoirs?\b", "reservoir"),
    (r"\bseawalls?\b", "seawall"), (r"\bpiers?\b", "pier"),
]
WEAK = [  # relevant but not enough on its own
    (r"\bdrainage\b|\bdrn sys\b", "drainage"), (r"\bconcrete barrier\b", "concrete barrier"),
    (r"\bmaintenance (station|yard)\b|\bdistrict office\b", "building/facility"),
    (r"\bslope paving\b", "slope paving"), (r"\bfish passage\b", "fish passage"), (r"\bchannels?\b", "channel"),
    # Concrete work that routinely carries a rebar package, but can also be
    # flatwork with none. Enough to keep a lead out of the "low" tier.
    (r"\bconcrete (repair|rehabilitat|restorat|replacement)", "concrete repair/replacement"),
    (r"\b(cast[- ]in[- ]place|cip) concrete\b", "cast-in-place concrete"),
    (r"\bshotcrete\b|\bgunite\b", "shotcrete"), (r"\bpost[- ]tension", "post-tensioning"),
    (r"\bslabs?\b", "slab"), (r"\bvaults?\b", "vault"), (r"\bmanholes?\b", "manhole"),
    (r"\bwell\b|\bwells\b", "well"), (r"\bcatch basins?\b", "catch basin"),
    (r"\bcurb ramps?\b|\bada ramps?\b", "curb ramp"), (r"\bstorm drain\b", "storm drain"),
    (r"\bwidening\b", "widening"), (r"\bbarrier rail\b|\bguardrail\b", "barrier/guardrail"),
]
# Scopes with no reinforcing-steel package. These only decide the tier when
# nothing in STRUCTURAL or WEAK matched: a bridge job that also mentions
# striping is still a bridge job.
LOW = [
    (r"\blandscap", "landscaping"), (r"\bplanting\b|\brevegetat", "planting"), (r"\brumble strips?\b", "rumble strips"),
    (r"\bstriping\b", "striping"), (r"\bsign(age| panels?)\b", "signage"), (r"\blighting\b", "lighting"),
    (r"\bhvac\b", "HVAC"), (r"\bhazardous waste\b", "hazardous waste"),
    (r"\bpavement preservation\b|\bcapm\b|\bpreserve [\d.]+ (lm|lane miles)\b", "pavement preservation"),
    (r"\bdrilling\b", "drilling"), (r"\bbmps?\b|\bstormwater\b", "stormwater BMP"),
    (r"\bslurry seal\b|\bchip seal\b|\bcrack seal", "seal coat"),
    (r"\btree (trimming|removal)\b|\barborist\b", "tree work"),
    (r"\bfenc(e|ing)\b", "fencing"), (r"\broof(ing|s)?\b|\bre-?roof", "roofing"),
    (r"\bpaint(ing)?\b", "painting"), (r"\bcarpet\b|\bflooring\b", "interior finishes"),
    (r"\belevator\b", "elevator"), (r"\bsolar\b|\bphotovoltaics?\b", "solar"),
]
# Plainly not construction at all. Same rule as LOW: structural evidence wins.
# Listed separately so the reason reads "not construction work" rather than
# "non-structural scope", and so this list can be tightened on its own.
NON_CONSTRUCTION = [
    (r"\bjanitorial\b|\bcustodial\b", "janitorial"),
    (r"\boffice supplies\b|\bstationery\b|\btoner\b", "office supplies"),
    (r"\b(information technology|it) (services?|support|consulting)\b", "IT services"),
    (r"\bsoftware\b|\bsaas\b|\blicens(e|ing) renewal\b|\bwebsite (design|redesign)\b", "software/IT"),
    (r"\b(audit|auditing|accounting) services?\b|\bfinancial audit\b", "audit/accounting"),
    (r"\binsurance\b|\bbroker services?\b", "insurance"),
    (r"\b(legal|attorney|counsel) services?\b", "legal services"),
    (r"\b(staffing|temporary personnel|recruit(ment|ing))\b", "staffing"),
    (r"\buniforms?\b|\blaundry\b", "uniforms/laundry"),
    (r"\bprinting\b|\bcopier\b|\bmailing services?\b", "printing/mailing"),
    (r"\b(food|catering|vending)\b", "food service"),
    (r"\b(fuel|gasoline|diesel) (supply|delivery|purchase)\b", "fuel supply"),
    (r"\b(medical|dental|health) (services?|plan)\b", "medical services"),
    (r"\b(advertis(ing|ement)|public relations|marketing) services?\b", "marketing"),
    (r"\btraining services?\b|\bworkshops?\b", "training"),
    (r"\bvehicles?\b|\bfleet (purchase|lease)\b|\bbus(es)? purchase\b", "vehicle purchase"),
    (r"\b(strategic|master) plan (update)?\b|\bfeasibility study\b", "planning study"),
    (r"\bappraisal services?\b|\breal estate services?\b", "appraisal/real estate"),
    (r"\bsecurity guard\b|\bpatrol services?\b", "security guard"),
    (r"\btowing\b|\bstreet sweeping\b", "fleet/street services"),
]


@dataclass
class Ranking:
    tier: str
    points: int
    reasons: list[str] = field(default_factory=list)
    rebar_lb: Optional[float] = None            # as published; None = not published
    structural_concrete_cy: Optional[float] = None


def _q(facts: dict, key: str) -> Optional[float]:
    v = ((facts.get("quantities") or {}).get(key) or {}).get("value")
    return v if isinstance(v, (int, float)) else None


def _hits(rules, text):
    return [label for rx, label in rules if re.search(rx, text, re.I)]


def rank(title: str, description: str, facts_by_source: dict[str, dict[str, Any]],
         today: Optional[date] = None) -> Ranking:
    today = today or date.today()
    text = f"{title}\n{description}"
    reasons: list[str] = []
    rebar = conc = bridge = None
    for src, facts in facts_by_source.items():
        rebar = rebar if rebar else _q(facts, "bar_reinforcing_steel")
        conc = conc if conc else _q(facts, "structural_concrete")
        b = (facts.get("estimates") or {}).get("bridge_capital_estimate_usd")
        bridge = bridge if bridge else (b if isinstance(b, (int, float)) else None)
    strong, weak, low = _hits(STRUCTURAL, text), _hits(WEAK, text), _hits(LOW, text)
    nonc = _hits(NON_CONSTRUCTION, text)

    if rebar and rebar > 0:
        tier, points = "confirmed", 60 + min(30, int(10 * math.log10(1 + rebar / 1000)))
        reasons.append(f"Caltrans look-ahead lists {rebar:,} lb Bar Reinforcing Steel (planning estimate, not a takeoff)")
    elif (conc and conc > 0) or (bridge and bridge > 0) or strong:
        tier, points = "likely", 40
    elif nonc and not strong:
        # A non-construction phrase names the service being bought, which
        # outweighs a building noun mentioned only as a location ("janitorial
        # services for the district office"). Structural scope still wins.
        tier, points = "excluded", 0
    elif low and not weak:
        tier, points = "low", 0
    else:
        tier, points = "unknown", 15
    if conc and conc > 0:
        reasons.append(f"look-ahead Structural Concrete {conc:,} CY")
        points += 5
    if bridge and bridge > 0:
        reasons.append(f"look-ahead Bridge Capital Estimate ${bridge:,} (Caltrans structures capital; not rebar value)")
        points += 5
    if strong:
        reasons.append("scope names " + ", ".join(strong))
        points += 5
    if weak:
        reasons.append("scope mentions " + ", ".join(weak) + " (not enough alone)")
    if nonc and tier == "excluded":
        reasons.append("not construction work: " + ", ".join(nonc))
    if low and tier in ("low", "unknown", "excluded"):
        reasons.append("non-structural scope: " + ", ".join(low))
    if rebar == 0:
        reasons.append("look-ahead lists 0 lb rebar (none estimated)")

    when = _next_date(facts_by_source)
    if when:
        days = (when[0] - today).days
        if 0 <= days <= 60:
            points += 10
            reasons.append(f"{when[1]} in {days} days ({when[0].isoformat()})")
        elif days > 60:
            reasons.append(f"{when[1]} {when[0].isoformat()}")
        else:
            points -= 20
            reasons.append(f"{when[1]} passed ({when[0].isoformat()})")
    return Ranking(tier, max(points, 0), reasons, rebar, conc)


def _next_date(facts_by_source):
    for facts in facts_by_source.values():
        if facts.get("bid_open_date"):
            return date.fromisoformat(facts["bid_open_date"]), "bids open"
    for facts in facts_by_source.values():
        if facts.get("expected_advertise_date"):
            return date.fromisoformat(facts["expected_advertise_date"]), "expected advertise"
    return None
