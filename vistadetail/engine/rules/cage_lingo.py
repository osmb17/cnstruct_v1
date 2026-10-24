"""Read a circular-cage callout written the way a pier note or Dane writes it.

One box, any order, and the form fills itself:

    24" Diameter Concrete Pier, 5' Emb., (6) #5 Vertical Bars,
    #3 Rings @ 12" O.C., (3) #3 Rings @ 3" O.C. Top

    3#3 rings in top 6 inches, then after #3 rings at 12oc w/10 #5 vert bars

    36in shaft 20ft deep, 12-#8 verticals, #4 spiral @ 6" pitch, 2 rack braces

Each recognised phrase is blanked out of a working copy so it cannot be
misread by the next matcher -- in particular so the "#5" on the verticals
never becomes the ring size. Whatever is left that talks about rings, ties or
a spacing goes to the ring-schedule reader in cage_rules.

Returns the field values it understood, plus what it could not place, so the
app can say "understood: ..." and the user can see what still needs typing.

Customer descriptions (2026-10-24)
----------------------------------
Real customer lines are looser than plan notes:

    width cage 1-6'' verticals 8 #5 @6' tall, #3 rings with 4 in the top 12'',
    and then after rings on 12''oc

A normalising pass runs first (feet-inch shorthand 1-6 / 2'-6" / 5_6 / 3-6',
"on center", "there after", "#3 rings with 4 in the top 12", run-on "and #5
rings ...") so the matchers below see one spelling. Nothing here calculates:
the result is still form fields plus the terse ring schedule the engine
already reads (cage_rules.parse_ring_schedule), so a parsed callout and the
same values typed by hand produce the same barlist.

What the reader will NOT do, by design:

* Treat a CAGE size as the HOLE size. The engine's inputs are the hole
  (ring OD = hole - 2 x cover, verts = depth - clearances). "2 foot wide
  cage, 5' tall" is offered back as a confirmation with both readings
  instead of being filled.
* Invent a ring size, a spacing, a clearance or a cover that was not said.
  Required fields the callout is silent on are listed under "missing".
* Place rings the engine cannot place. Zones read from the top down; a
  bottom zone, or "N rings evenly spaced in the middle", is returned as a
  structured ring plan with a confirmation item and the Ring Schedule field
  is left alone.
"""

from __future__ import annotations

import re

from vistadetail.engine.rules.cage_rules import (
    RingScheduleError, parse_ring_lingo,
)
from vistadetail.engine.schema import fmt_inches

_NUM = r"(\d+(?:\.\d+)?)"
_IN  = r"(?:\"|''|in\b|inch(?:es)?\b)"
_FT  = r"(?:'|ft\b|feet\b|foot\b)"
_RING = r"(?:rings?|ties?|hoops?)"

# ── diameter ──────────────────────────────────────────────────────────────
_DIA_RES = [
    # 24" dia / 24in diameter / 24" round / 24" pier / 24" shaft / 24" hole
    re.compile(rf"{_NUM}\s*{_IN}?\s*(?:dia(?:meter)?|round|ø|pier|shaft|hole|caisson|wide)\b", re.I),
    # 3ft dia / 3' hole / 3 ft wide
    re.compile(rf"{_NUM}\s*{_FT}\s*(?:dia(?:meter)?|round|hole|shaft|wide)\b", re.I),
    # dia 24 / diameter: 24" / dia = 2'
    re.compile(rf"\b(?:dia(?:meter)?)\s*[:=]?\s*{_NUM}\s*({_IN}|{_FT})?", re.I),
    # width 18" / cage width 2'-6" / hole width: 30in (a unit is required)
    re.compile(rf"\bwidth\s*(?:of\s+)?(?:the\s+)?(?:cage|hole)?\s*[:=]?\s*{_NUM}\s*({_IN}|{_FT})", re.I),
]
# ── depth / embedment ────────────────────────────────────────────────────
_DEPTH_RES = [
    # 5' emb / 10ft deep / 6' long / 20 ft tall
    re.compile(rf"{_NUM}\s*{_FT}\s*(?:emb\w*|deep|depth|tall|long|high|cage)\b", re.I),
    # 60" deep
    re.compile(rf"{_NUM}\s*{_IN}\s*(?:emb\w*|deep|depth|tall|long)\b", re.I),
    # depth 10' / emb: 5 / 5 embedment
    re.compile(rf"\b(?:depth|deep|emb\w*|embedment)\s*[:=]?\s*{_NUM}\s*({_IN}|{_FT})?", re.I),
    # 24" dia x 10'  (the x after a diameter)
    re.compile(rf"\bx\s*{_NUM}\s*{_FT}", re.I),
    # height 5' / tall: 66" (a unit is required)
    re.compile(rf"\b(?:height|tall)\s*(?:of\s+)?(?:the\s+)?(?:cage|hole)?\s*[:=]?\s*{_NUM}\s*({_IN}|{_FT})", re.I),
]
# Depth words that can only mean the hole; the others (tall, long, high,
# height, cage) describe the cage just as easily when the subject is a cage.
_HOLE_DEPTH_WORDS = re.compile(r"emb|deep|depth|\bx\b", re.I)
# A callout whose subject is the hole/pier, not the cage.
_HOLE_SUBJECT = re.compile(
    r"\b(?:hole|pier|shaft|caisson|drilled|footing|excavation|emb\w*)\b", re.I)
_CAGE_SUBJECT = re.compile(r"\bcage\b", re.I)
# ── verticals ───────────────────────────────────────────────────────────
_VERT_RES = [
    # (6) #5 vertical bars / 10 #5 vert bars / 12-#8 verticals / 6 #5 verts
    re.compile(r"\(?(\d+)\)?\s*-?\s*#\s*(\d+)\s*(?:vert\w*|long\w*|bars?\s+vert\w*)", re.I),
    # #5 x 6 verts / #5 verts x 6
    re.compile(r"#\s*(\d+)\s*(?:vert\w*|long\w*)?\s*[x×]\s*(\d+)\s*(?:vert\w*|long\w*)?", re.I),
    # 6 verts #5
    re.compile(r"\(?(\d+)\)?\s*(?:vert\w*|long\w*)\s*(?:bars?)?\s*#\s*(\d+)", re.I),
    # verticals 8 #5 / verts: (8) #5
    re.compile(r"\bvert\w*\s*(?:bars?)?\s*[:=]?\s*\(?(\d+)\)?\s*-?\s*#\s*(\d+)", re.I),
]
# ── braces / spiral / cover ─────────────────────────────────────────────
_BRACE_RE  = re.compile(r"(\d+)\s*(?:rack\s*)?braces?\b", re.I)
_SPIRAL_RE = re.compile(
    rf"#\s*(\d+)\s*spiral\s*(?:@|at)?\s*{_NUM}?\s*{_IN}?\s*(?:pitch)?", re.I)
_SPIRAL2_RE = re.compile(
    rf"spiral\s*(?:@|at)?\s*{_NUM}\s*{_IN}?\s*(?:pitch)?", re.I)
# "2 1/2\" CLR" / "2-1/2\" clear": a whole number and a fraction.
_FRAC = r"(\d+(?:\.\d+)?(?:[\s-]+\d+/\d+)?|\d+/\d+)"
_COVER_RE  = re.compile(rf"(?<![\d/]){_FRAC}\s*{_IN}?\s*(?:clr|clear(?:ance)?|cover)\b", re.I)

# ── ring structures the engine's top-down zones cannot place ────────────
_TOP_BOTTOM_RE = re.compile(
    rf"(?<!extra )(\d+)\s*(?:#\s*(\d+)\s*)?{_RING}\s*(?:on|at|@)?\s*(?:the\s+)?"
    rf"(?:top\s*(?:and|&|/)\s*(?:the\s+)?bot(?:tom)?|both\s+ends|each\s+end)", re.I)
_EVEN_RE = re.compile(
    rf"(\d+)\s*(?:#\s*(\d+)\s*)?{_RING}\s*(?:evenly|equally)\s*spaced", re.I)
_BOTTOM_ZONE_RE = re.compile(
    rf"(\d+)\s*(?:#\s*(\d+)\s*)?{_RING}\s*(?:in|within|at|for|on)\s+(?:the\s+)?"
    rf"(?:bottom|last)\s+([\d.]+)\s*({_IN}|{_FT})?", re.I)
_TOP_ZONE_RE = re.compile(
    rf"(\d+)\s*(?:#\s*(\d+)\s*)?{_RING}\s*(?:in|within|at|for|on)\s+(?:the\s+)?"
    rf"(?:top|first)\s+([\d.]+)\s*({_IN}|{_FT})?", re.I)


def _frac_value(tok: str) -> float:
    """'2 1/2' / '2-1/2' / '1/2' / '3' -> inches."""
    parts = re.split(r"[\s-]+", tok.strip())
    total = 0.0
    for p in parts:
        if "/" in p:
            n, d = p.split("/")
            total += float(n) / float(d)
        elif p:
            total += float(p)
    return total

_RINGISH = re.compile(r"rings?|ties?|hoops?|@|\boc\b|o\.c\.", re.I)


def _blank(text: str, m: re.Match) -> str:
    return text[:m.start()] + " " * (m.end() - m.start()) + text[m.end():]


def _first(res, text):
    for r in res:
        m = r.search(text)
        if m:
            return m
    return None


# ---------------------------------------------------------------------------
# Normalising pass
# ---------------------------------------------------------------------------

def _normalize(raw: str) -> tuple[str, list[str], list[dict]]:
    """One spelling for the matchers.

    Returns (text, notes on what was read, "extra rings in the top" phrases).
    """
    notes: list[str] = []
    extras_top: list[dict] = []
    s = raw

    # Typographic quotes. Two single ticks are an inch mark.
    s = re.sub(r"[’‘′`´]", "'", s)
    s = re.sub(r"[”“″]", '"', s)
    s = s.replace("''", '"')

    # A few misspellings seen in real descriptions (the vert\w* matchers
    # already take "verticle", "verts", "vertical").
    s = re.sub(r"\b(?:veritcal|verical|vetical|vrtical)s?\b", "verticals", s, flags=re.I)
    s = re.sub(r"\b(?:rign|rnig|ringz)s?\b", "rings", s, flags=re.I)

    # O.C. / o/c / on center -> oc ; "remaining" -> "rest"
    s = re.sub(r"\bo\s*[./]\s*c\b\.?", "oc", s, flags=re.I)
    s = re.sub(r"\bon\s+cent(?:er|re)s?\b", "oc", s, flags=re.I)
    s = re.sub(r"\bremaining\b", "rest", s, flags=re.I)
    # there after / thereafter / then after / after that -> then
    s = re.sub(r"\b(?:there\s*after|then\s*after|after\s*that|afterwards?)\b",
               "then", s, flags=re.I)

    # Feet-inch shorthand: 1-6" / 2'-6" / 5_6" / 3-6' / 2' 6" -> inches.
    def _ftin(m: re.Match) -> str:
        ft, inch = float(m.group(1)), float(m.group(2))
        if inch >= 12:
            return m.group(0)
        tot = ft * 12 + inch
        src = m.group(0).strip()
        if not re.fullmatch(r"\d+'-\d+(?:\.\d+)?\"", src):   # 2'-6" needs no note
            notes.append(f'read "{src}" as {fmt_inches(tot)}')
        return f' {tot:g}" '
    s = re.sub(
        r"(?<![\d#./@-])(\d{1,3})\s*'?\s*[-_]\s*(\d{1,2}(?:\.\d+)?)(?![\d/])\s*"
        r"(?:\"|'|in(?:ch(?:es)?)?\b)?", _ftin, s)
    s = re.sub(
        r"(?<![\d#./@-])(\d{1,3})\s*(?:'|ft\b|feet\b|foot\b)\s*(\d{1,2}(?:\.\d+)?)"
        r"(?![\d/])\s*(?:\"|in(?:ch(?:es)?)?\b)", _ftin, s, flags=re.I)

    # "@6' tall" is a height, not a spacing.
    s = re.sub(r"@\s*(?=\d+(?:\.\d+)?\s*(?:'|ft\b|feet\b|foot\b|\")\s*(?:tall|high|deep|long)\b)",
               " ", s, flags=re.I)

    # Spacings: "with 6oc", "on 12\"oc", "at 12 inches oc", "@ 12\" oc" -> "@12 oc".
    s = re.sub(r"(?:@|\bat\b|\bwith\b|\bon\b|\bevery\b)?\s*(?<![\d./])(\d+(?:\.\d+)?)\s*"
               r"(?:\"|in\b|inch(?:es)?\b)?\s*oc\b", r" @\1 oc", s, flags=re.I)

    # "2 #5 rings and the top 2 inches" -- "and" typed for "in".
    def _and_the(m: re.Match) -> str:
        notes.append(f'read "{m.group(0).strip()}" as "{m.group(1)} in the {m.group(2)}"')
        return f"{m.group(1)} in the {m.group(2)}"
    s = re.sub(rf"({_RING})\s+and\s+the\s+(top|bottom)\b", _and_the, s, flags=re.I)

    # "#3 rings with 4 in the top 12" / "#4 rings 3 in top 5" -> "4 #3 rings in the top 12"
    s = re.sub(
        rf"#\s*(\d+)\s*({_RING})\s*(?:,?\s*(?:with|w/)\s*)?(\d+)\s*(?:{_RING}\s*)?"
        rf"(?=(?:in|within|at|for|on)\s+(?:the\s+)?(?:top|first|bottom|last)\b)",
        r"\3 #\1 \2 ", s, flags=re.I)

    # "2 extra rings in the top 2 inches": the word "extra" matters. The
    # rings are either the tight top zone itself, or additional to the
    # regular spacing -- the engine cannot tell which, so the phrase is read
    # as a top zone here (so the schedule can be offered) and recorded so the
    # caller holds it for confirmation instead of filling it.
    def _extra_top(m: re.Match) -> str:
        tail = re.match(r"\s*(?:in|within|at|for)\s+(?:the\s+)?(?:top|first)\s+[\d.]+\s*"
                        r"(?:\"|inch(?:es)?\b|in\b|'|ft\b|feet\b|foot\b)?", m.string[m.end():], re.I)
        phrase = (m.group(0) + (tail.group(0) if tail else "")).strip()
        extras_top.append({"count": int(m.group(1)), "text": re.sub(r"\s+", " ", phrase)})
        return f"{m.group(1)} {m.group(2) or ''}{m.group(3)} "
    s = re.sub(
        rf"(\d+)\s*extra\s*(#\s*\d+\s*)?({_RING})\s*"
        rf"(?=(?:in|within|at|for)\s+(?:the\s+)?(?:top|first)\b)", _extra_top, s, flags=re.I)

    # Run-on zones: "... and #5 rings @12", "... with 2 rings in the top"
    s = re.sub(
        rf"\s+(?:and|with|w/|plus)\s+(?=(?:\d+\s*)?(?:#\s*\d+\s*)?{_RING}\b|"
        rf"rest\b|bal(?:ance)?\b)", ", ", s, flags=re.I)

    return s, notes, extras_top


_ZONE_START = re.compile(
    rf"\d+\s*(?:#\s*\d+\s*)?{_RING}\b|#\s*\d+|{_RING}\b|\brest\b|\bbal(?:ance)?\b", re.I)


def _clean_clause(c: str) -> str:
    c = c.strip()
    # Words left over from blanked dimensions ("pier   3 #4 hoops in top 6")
    # would hide the zone's leading count; start the clause at the zone.
    m = _ZONE_START.search(c)
    if m and m.start() > 0 and not re.search(r"[\d@]", c[:m.start()]):
        c = c[m.start():]
    while True:
        n = re.sub(r"^(?:and|with|w/|plus|&|by)\b\s*", "", c, flags=re.I)
        if n == c:
            return c.strip(" .;")
        c = n


# ---------------------------------------------------------------------------
# Main entry
# ---------------------------------------------------------------------------

# Engine inputs a usable circular cage needs; the callout's job is to fill them.
_REQUIRED = [
    ("hole_diameter_ft", "Hole Diameter"),
    ("cage_depth_ft", "Hole Depth"),
    ("vert_count", "Number of Vertical Bars"),
    ("vert_bar_size", "Vertical Bar Size"),
    ("ring_bar_size", "Ring / Spiral Bar Size"),
    ("ring_schedule", "Ring Schedule"),
]

_DEFAULTS = {"cover_in": 3.0, "top_clear_in": 3.0, "bot_clear_in": 3.0}


def _current(current: dict | None, name: str) -> float:
    try:
        return float((current or {}).get(name, _DEFAULTS[name]))
    except (TypeError, ValueError):
        return _DEFAULTS[name]


def parse_cage_lingo(text: str, current: dict | None = None) -> dict:
    """Read a callout. Returns:

    fields              engine input values it verified (only the ones found):
                        hole_diameter_ft, cage_depth_ft, vert_count,
                        vert_bar_size, ring_bar_size, ring_schedule,
                        brace_count, transverse_type, ring_spacing_in, cover_in
    understood          receipt lines, one per thing read
    unparsed            text left over that nothing used
    needs_confirmation  [{id, fields, message, options:[{label, fields}]}] --
                        things that were read but not filled because more
                        than one reading is possible
    missing             [{field, label, message}] -- required inputs the
                        callout is silent on (the form keeps its value)
    notes               how loose wording was read ("1-6" as 1'-6")
    ring_plan           structured ring schedule (top / middle / bottom zones)

    ``current`` carries the form's cover and clearances so the "these are
    cage dimensions" option can be offered as an exact hole size.
    """
    raw = (text or "").strip()
    fields: dict = {}
    understood: list[str] = []
    confirm: list[dict] = []
    work, notes, extras_top = _normalize(raw)

    hole_subject = bool(_HOLE_SUBJECT.search(work))
    cage_subject = bool(_CAGE_SUBJECT.search(work)) and not hole_subject
    cage_dims: dict = {}            # dims stated for the cage, not the hole

    # Diameter. Inches unless a foot unit is present.
    m = _first(_DIA_RES, work)
    if m:
        val = float(m.group(1))
        unit = (m.group(2) if m.re in (_DIA_RES[2], _DIA_RES[3])
                and m.lastindex and m.lastindex >= 2 else m.group(0))
        in_feet = bool(re.search(_FT, unit or "", re.I)) and not re.search(_IN, unit or "", re.I)
        dia_ft = val if in_feet else val / 12.0
        if cage_subject:
            cage_dims["width_ft"] = round(dia_ft, 4)
            understood.append(f"cage width {fmt_inches(dia_ft * 12)} (confirm below)")
        else:
            fields["hole_diameter_ft"] = round(dia_ft, 4)
            understood.append(f"{val:g}{'ft' if in_feet else chr(34)} diameter")
        work = _blank(work, m)

    # Depth. Feet unless an inch unit is present.
    m = _first(_DEPTH_RES, work)
    if m:
        val = float(m.group(1))
        seg = m.group(0)
        in_inches = bool(re.search(_IN, seg, re.I)) and not re.search(_FT, seg, re.I)
        depth_ft = val / 12.0 if in_inches else val
        if cage_subject and not _HOLE_DEPTH_WORDS.search(seg):
            cage_dims["height_ft"] = round(depth_ft, 4)
            understood.append(f"cage height {fmt_inches(depth_ft * 12)} (confirm below)")
        else:
            fields["cage_depth_ft"] = round(depth_ft, 4)
            understood.append(f"{depth_ft:g}ft deep")
        work = _blank(work, m)

    if cage_dims:
        confirm.append(_cage_dims_item(cage_dims, current))

    # Verticals: count + size.
    m = _first(_VERT_RES, work)
    if m:
        if m.re is _VERT_RES[1]:
            size, count = int(m.group(1)), int(m.group(2))
        else:
            count, size = int(m.group(1)), int(m.group(2))
        fields["vert_count"] = count
        fields["vert_bar_size"] = f"#{size}"
        understood.append(f"{count} #{size} verts")
        work = _blank(work, m)

    # Rack braces.
    m = _BRACE_RE.search(work)
    if m:
        fields["brace_count"] = int(m.group(1))
        understood.append(f"{m.group(1)} braces")
        work = _blank(work, m)

    # Spiral: size and pitch.
    m = _SPIRAL_RE.search(work) or _SPIRAL2_RE.search(work)
    if m:
        fields["transverse_type"] = "Spiral"
        if m.re is _SPIRAL_RE:
            fields["ring_bar_size"] = f"#{int(m.group(1))}"
            pitch = m.group(2)
        else:
            pitch = m.group(1)
        if pitch:
            fields["ring_spacing_in"] = float(pitch)
        understood.append(f"spiral" + (f" @{float(pitch):g}\" pitch" if pitch else ""))
        work = _blank(work, m)

    # Cover.
    m = _COVER_RE.search(work)
    if m:
        cover = _frac_value(m.group(1))
        fields["cover_in"] = cover
        understood.append(f"{cover:g}\" cover")
        work = _blank(work, m)

    # Whatever is left that talks about rings goes to the ring reader.
    ring_plan = None
    ring_text = ""
    rest = re.sub(r"\s+", " ", work).strip(" ,;.")
    if rest and _RINGISH.search(rest) and "transverse_type" not in fields:
        # Blanking leaves empty clauses and stray words ("Concrete Pier",
        # "Bars Equally Spaced"); only clauses that actually talk about rings
        # or a spacing go on to the ring reader.
        clauses = [_clean_clause(c) for c in rest.split(",")]
        clauses = [c for c in clauses if c and _RINGISH.search(c)]
        cleaned = ", ".join(clauses)
        # "(3) #3 rings" -> "3 #3 rings"; the ring reader wants a bare count.
        # "(3)-#3 hoops" -> "3 #3 hoops" as well.
        cleaned = re.sub(r"\((\d+)\)\s*-?\s*", r"\1 ", cleaned)
        cleaned = re.sub(r"\bo\.c\.", "oc", cleaned, flags=re.I)
        ring_text = cleaned

        special = _special_ring_plan(cleaned)
        if special is not None:
            ring_plan = special
            if special["bar_size"]:
                fields["ring_bar_size"] = special["bar_size"]
            understood.append(_describe_plan(special))
            confirm.append({
                "id": "ring_schedule",
                "fields": ["ring_schedule"],
                "message": (
                    f"Ring schedule read as {_describe_plan(special, short=True)}. "
                    "The engine places ring zones from the top down at a stated "
                    "spacing, so it cannot place "
                    + " or ".join(special["unplaceable"])
                    + "."
                    + (" \"Rings on top and bottom\" was read as that many at EACH "
                       "end (the house reading of \"2 extra rings top and bottom\") "
                       "-- confirm it is not one at each end."
                       if special.get("top_and_bottom") else "")
                    + " Ring Schedule was left as it was: type a schedule the "
                    "engine can place (e.g. \"2@3, bal@12\") or confirm the ring "
                    "layout with Dane."),
                "options": [],
            })
            rest = ""
        elif cleaned:
            try:
                spec = parse_ring_lingo(cleaned)
                fields["ring_schedule"] = _terse(spec.zones, spec.extras_each_end)
                if spec.size:
                    fields["ring_bar_size"] = spec.size
                ring_plan = _plan_from_spec(spec, cleaned)
                understood.append(_describe(spec, ring_plan))
                rest = ""
                if extras_top and ring_plan["top"] is not None:
                    _hold_extra_top(extras_top[0], ring_plan, fields, confirm)
                if _TOP_ZONE_RE.search(cleaned) and ring_plan["top"] is None:
                    # Safety net: a "N rings in the top X" phrase that did not
                    # become a zone must not vanish into a uniform schedule.
                    fields.pop("ring_schedule", None)
                    confirm.append({
                        "id": "ring_schedule", "fields": ["ring_schedule"],
                        "message": f"A top ring zone was mentioned in \"{cleaned}\" but "
                                   "could not be placed. Ring Schedule was left as it was.",
                        "options": [],
                    })
            except RingScheduleError as e:
                understood.append(f"rings: could not read ({e})")
                confirm.append({
                    "id": "ring_schedule", "fields": ["ring_schedule"],
                    "message": f"Could not read the ring schedule \"{cleaned}\" ({e}). "
                               "Ring Schedule was left as it was.",
                    "options": [],
                })

    # Notes worth showing: a balance zone that also says "top".
    if ring_text:
        for c in ring_text.split(","):
            if (re.search(r"\btop\b", c, re.I) and "@" in c
                    and not re.match(r"\s*\d", c) and not re.search(r"\b(?:in|within|for|at)\s+(?:the\s+)?top\b", c, re.I)
                    and not re.search(r"@[^,]*\btop\b", c, re.I)):
                notes.append(f'read "{c.strip()}" as the rest of the cage at that spacing')

    missing = _missing(fields, confirm, ring_text)
    return {"fields": fields, "understood": understood, "unparsed": rest,
            "needs_confirmation": confirm, "missing": missing, "notes": notes,
            "ring_plan": ring_plan}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _cage_dims_item(cage_dims: dict, current: dict | None) -> dict:
    """Two readings of a cage size; neither is applied until picked."""
    w, h = cage_dims.get("width_ft"), cage_dims.get("height_ft")
    cover = _current(current, "cover_in")
    top, bot = _current(current, "top_clear_in"), _current(current, "bot_clear_in")
    said = " x ".join(x for x in (
        f"{fmt_inches(w * 12)} wide" if w is not None else "",
        f"{fmt_inches(h * 12)} tall" if h is not None else "") if x)

    as_hole: dict = {}
    as_cage: dict = {}
    hole_bits, cage_bits = [], []
    if w is not None:
        as_hole["hole_diameter_ft"] = w
        hole_bits.append(f"hole {fmt_inches(w * 12)} dia")
        hole_ft = round(w + 2 * cover / 12.0, 4)
        as_cage["hole_diameter_ft"] = hole_ft
        cage_bits.append(f"hole {fmt_inches(hole_ft * 12)} dia "
                         f"(cage {fmt_inches(w * 12)} + 2 x {cover:g}\" cover)")
    if h is not None:
        as_hole["cage_depth_ft"] = h
        hole_bits.append(f"{fmt_inches(h * 12)} deep")
        depth_ft = round(h + (top + bot) / 12.0, 4)
        as_cage["cage_depth_ft"] = depth_ft
        cage_bits.append(f"{fmt_inches(depth_ft * 12)} deep "
                         f"(cage {fmt_inches(h * 12)} + {top:g}\" top + {bot:g}\" bottom clearance)")
    return {
        "id": "cage_dims",
        "fields": list(as_hole),
        "message": (f"The callout gives the CAGE size ({said}). The engine needs "
                    "the HOLE size, so these were not filled. Which is it?"),
        "options": [
            {"label": "Treat as hole size: " + ", ".join(hole_bits), "fields": as_hole},
            {"label": "Treat as cage size: " + ", ".join(cage_bits), "fields": as_cage},
        ],
    }


def _hold_extra_top(extra: dict, plan: dict, fields: dict, confirm: list[dict]) -> None:
    """ "N extra rings in the top X": keep "extra" meaningful.

    Reading 1 -- the N rings ARE the tight top zone, regular spacing below:
    the engine can place this (the schedule the reader built).
    Reading 2 -- N rings ON TOP OF the regular spacing, which starts at the
    top: the engine's zones cannot express a ring added inside another
    zone's spacing, so it is explained and not offered as a button.
    Ring Schedule is not filled until the detailer picks.
    """
    sched = fields.pop("ring_schedule")
    plan["top"]["extra"] = True
    plan["pending"] = "extra_rings"
    n = extra["count"]
    top = plan["top"]
    within = f'{top["within_in"]:g}"' if "within_in" in top else "the top"
    rest = plan.get("middle") or {}
    reg = f'@{rest["spacing_in"]:g}"' if "spacing_in" in rest else "the regular spacing"
    confirm.append({
        "id": "extra_rings",
        "fields": ["ring_schedule"],
        "message": (
            f'"{extra["text"]}" -- are these {n} rings the top zone, or {n} '
            f"rings in addition to the regular rings {reg}? The engine cannot tell, "
            "so Ring Schedule was not filled. If they are additional, the engine "
            "cannot place them inside the regular spacing: type the schedule by "
            "hand or confirm with Dane."),
        "options": [{
            "label": (f"They are the top zone: {n} rings within the top {within}, "
                      f"then rings {reg} below ({sched})"),
            "fields": {"ring_schedule": sched},
        }],
    })


def _missing(fields: dict, confirm: list[dict], ring_text: str) -> list[dict]:
    held = {f for c in confirm for f in c["fields"]}
    spiral = fields.get("transverse_type") == "Spiral"
    out = []
    for name, label in _REQUIRED:
        if name in fields or name in held:
            continue
        if spiral and name == "ring_schedule":
            if "ring_spacing_in" not in fields:
                out.append({"field": "ring_spacing_in", "label": "Spiral Pitch",
                            "message": "No spiral pitch in the callout."})
            continue
        if name == "ring_bar_size" and ring_text:
            msg = ("The rings are described but no ring bar size is given "
                   "-- pick the Ring / Spiral Bar Size.")
        else:
            msg = f"Not in the callout -- check {label}."
        out.append({"field": name, "label": label, "message": msg})
    return out


def _to_in(val: str, unit: str | None) -> float:
    v = float(val)
    return v * 12.0 if unit and re.match(_FT, unit, re.I) else v


def _special_ring_plan(text: str) -> dict | None:
    """Ring layouts with a bottom zone or evenly spaced middle rings.

    Returned as structured data only; the engine's zones cannot place them.
    """
    tb = _TOP_BOTTOM_RE.search(text)
    ev = _EVEN_RE.search(text)
    bz = _BOTTOM_ZONE_RE.search(text)
    if not (tb or ev or bz):
        return None
    sizes = {f"#{int(s)}" for s in re.findall(r"#\s*(\d+)", text)}
    plan: dict = {"bar_size": sizes.pop() if len(sizes) == 1 else None,
                  "top": None, "middle": None, "bottom": None,
                  "extra_each_end": 0, "zones": None, "engine_schedule": None,
                  "representable": False, "unplaceable": []}
    if tb:
        n = int(tb.group(1))
        plan["top"] = {"count": n}
        plan["bottom"] = {"count": n}
        plan["top_and_bottom"] = True
        plan["unplaceable"].append(f"{n} rings at the bottom")
    tz = _TOP_ZONE_RE.search(text)
    if tz and plan["top"] is None:
        plan["top"] = {"count": int(tz.group(1)), "within_in": _to_in(tz.group(3), tz.group(4))}
    if bz:
        plan["bottom"] = {"count": int(bz.group(1)), "within_in": _to_in(bz.group(3), bz.group(4))}
        plan["unplaceable"].append("a bottom ring zone")
    if ev:
        plan["middle"] = {"evenly_spaced_count": int(ev.group(1))}
        plan["unplaceable"].append(f"{ev.group(1)} ring(s) evenly spaced with no spacing given")
    else:
        sp = re.search(r"@\s*([\d.]+)", text)
        if sp:
            plan["middle"] = {"spacing_in": float(sp.group(1))}
    counts = [z["count"] for z in (plan["top"], plan["bottom"]) if z and "count" in z]
    if plan["middle"] and "evenly_spaced_count" in plan["middle"]:
        counts.append(plan["middle"]["evenly_spaced_count"])
        plan["total_rings"] = sum(counts)
    if len(sizes) > 1:
        plan["unplaceable"].append("more than one ring size")
    return plan


def _plan_from_spec(spec, text: str) -> dict:
    """Structured view of a schedule the engine can place."""
    zones = [list(z) for z in spec.zones]
    plan: dict = {"bar_size": spec.size, "top": None, "middle": None, "bottom": None,
                  "extra_each_end": spec.extras_each_end, "zones": zones,
                  "engine_schedule": _terse(spec.zones, spec.extras_each_end),
                  "representable": True, "unplaceable": []}
    counted = [z for z in spec.zones if z[0] is not None]
    bal = [z for z in spec.zones if z[0] is None]
    if counted and (bal or len(counted) > 1):
        count, sp = counted[0]
        tz = _TOP_ZONE_RE.search(text)
        if tz and int(tz.group(1)) == count:
            plan["top"] = {"count": count, "within_in": _to_in(tz.group(3), tz.group(4))}
        else:
            plan["top"] = {"count": count, "spacing_in": sp}
    if bal:
        plan["middle"] = {"spacing_in": bal[0][1]}
    elif len(counted) == 1 and not bal:
        plan["middle"] = {"count": counted[0][0], "spacing_in": counted[0][1]}
    return plan


def _describe_plan(plan: dict, short: bool = False) -> str:
    bits = []
    size = plan.get("bar_size")
    t, mid, b = plan.get("top"), plan.get("middle"), plan.get("bottom")
    if t:
        bits.append(f"top {t['count']}" + (f" within {t['within_in']:g}\"" if "within_in" in t else ""))
    if mid:
        if "evenly_spaced_count" in mid:
            bits.append(f"{mid['evenly_spaced_count']} evenly spaced in the middle")
        elif "spacing_in" in mid:
            bits.append(f"rest @{mid['spacing_in']:g}\"")
    if b:
        bits.append(f"bottom {b['count']}" + (f" within {b['within_in']:g}\"" if "within_in" in b else ""))
    s = ", ".join(bits)
    if plan.get("total_rings"):
        s += f" ({plan['total_rings']} rings)"
    if short:
        return s
    return (f"{size} " if size else "") + "rings " + s + " (needs confirmation)"


def _terse(zones, extras) -> str:
    """Store the schedule in the box's own short form."""
    parts = []
    for count, sp in zones:
        sp_s = f"{sp:g}"
        parts.append(f"bal@{sp_s}" if count is None else f"{count}@{sp_s}")
    s = ", ".join(parts)
    if extras:
        s = f"{extras} extra rings top and bottom, " + s
    return s


def _describe(spec, plan: dict | None = None) -> str:
    bits = []
    for i, (count, sp) in enumerate(spec.zones):
        top = (plan or {}).get("top") or {}
        if i == 0 and count is not None and "within_in" in top:
            # "3 in the top 5in" reads back as said, not as 3 @1.66667".
            bits.append(f"top {count} within {top['within_in']:g}\"")
            continue
        bits.append(f"rest @{sp:g}\"" if count is None else f"{count} @{sp:g}\"")
    s = "rings " + ", then ".join(bits)
    if spec.size:
        s = f"{spec.size} " + s
    if spec.extras_each_end:
        s += f", +{spec.extras_each_end} each end"
    return s
