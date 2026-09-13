"""Parametric G4/G6 section and top-slab plan sheets."""
from __future__ import annotations

from vistadetail.engine.schema import fmt_inches

from . import style as S
from .svg import Canvas, View


def _row(bars, mark): return next(b for b in bars if b.rule_mark == mark)


def render_section(g, bars) -> str:
    t, w, h, slab = g.wall_in, g.exterior_width, g.height_in, 8.0
    top = slab + h + slab
    v, c = View(0, 0, w, top), Canvas(View(0, 0, w, top))
    v = c.v
    c.sheet_frame(f"G INLET · TYPE {g.inlet_type} · SECTION C-C",
                  f"CALTRANS D72B · L1 = {fmt_inches(g.length_in)} · H = {fmt_inches(h)}",
                  f"SCALE  {v.scale_label}")
    prof=[(0,0),(w,0),(w,top),(w-t,top),(w-t,slab),(t,slab),(t,top),(0,top)]
    c.polyline("concrete", [v.p(*p) for p in prof], "conc", eid="concrete-outline", close=True)
    # Physical representatives: verticals and horizontal-dot courses in each wall.
    for mark, x in (("V1", t/2), ("V2", w-t/2)):
        r=_row(bars,mark); c.polyline("rebar", [v.p(x,3),v.p(x,top-3)], "rebar", eid=f"bar-{mark}", title=f"{mark} {r.qty}~{r.size} x {fmt_inches(r.length_in)}")
        c.leader(v.p(x, slab+h*.55), 54 if x<w/2 else 243, 86 if x<w/2 else 104, f"{mark}  {r.qty}~{r.size}", side="left" if x<w/2 else "right", eid=f"leader-{mark}")
    for mark, x, y in (("W1",t/2,106),("W2",w-t/2,128)):
        r=_row(bars,mark)
        for z in (slab+12, slab+h*.5, slab+h-12): c.bar_dot(*v.p(x,z), eid=f"bar-{mark}-{z}", title=f"{mark} {r.qty}~{r.size}")
        c.leader(v.p(x,slab+h*.5),54 if x<w/2 else 243,y,f"{mark}  {r.qty}~{r.size}",side="left" if x<w/2 else "right",eid=f"leader-{mark}")
    for mark,z in (("BM1",3),("A1",top-3)):
        r=_row(bars,mark); c.polyline("rebar",[v.p(t+3,z),v.p(w-t-3,z)],"rebar",eid=f"bar-{mark}",title=f"{mark} {r.qty}~{r.size}")
    c.dim_h(v,0,t,0,v.bottom+S.DIM_OFF_1,f"T = {fmt_inches(t)}")
    c.dim_h(v,t,w-t,0,v.bottom+S.DIM_OFF_1,fmt_inches(g.width_in))
    c.dim_h(v,0,w,0,v.bottom+S.DIM_OFF_2,fmt_inches(w),eid="dim-W")
    c.dim_v(v,slab,slab+h,w,v.right+S.DIM_OFF_1,f"H = {fmt_inches(h)}",side="right",eid="dim-H")
    return c.to_svg()


def render_plan(g, bars) -> str:
    l,w,t=g.exterior_length,g.exterior_width,g.wall_in
    v=View(0,0,l,w); c=Canvas(v)
    c.sheet_frame(f"G INLET · TYPE {g.inlet_type} · TOP SLAB PLAN",f"CALTRANS D72C · L1 = {fmt_inches(g.length_in)} · W = 2'-11 3/4\"",f"SCALE  {v.scale_label}")
    c.polyline("concrete",[v.p(x,y) for x,y in ((0,0),(l,0),(l,w),(0,w))],"conc",eid="top-slab",close=True)
    for mark, horizontal in (("A1",False),("B1",True),("HP",False)):
        r=_row(bars,mark)
        if horizontal:
            for y in (t+3,w/2,w-t-3): c.polyline("rebar",[v.p(t+3,y),v.p(l-t-3,y)],"rebar",eid=f"bar-{mark}-{y}",title=f"{mark} {r.qty}~{r.size}")
            anchor=v.p(l/2,w/2)
        else:
            for x in (t+3,l/2,l-t-3): c.polyline("rebar",[v.p(x,t+3),v.p(x,w-t-3)],"rebar",eid=f"bar-{mark}-{x}",title=f"{mark} {r.qty}~{r.size}")
            anchor=v.p(l/2,w/2)
        c.leader(anchor,54 if mark=="A1" else 243,75 if mark=="A1" else (102 if mark=="B1" else 130),f"{mark}  {r.qty}~{r.size}",side="left" if mark=="A1" else "right",eid=f"leader-{mark}")
    c.dim_h(v,0,l,0,v.bottom+S.DIM_OFF_1,f"L1 = {fmt_inches(g.length_in)}",eid="dim-L1")
    c.dim_v(v,0,w,l,v.right+S.DIM_OFF_1,fmt_inches(w),side="right",eid="dim-W")
    return c.to_svg()
