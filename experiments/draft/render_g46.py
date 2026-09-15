"""Generate G4/G6 review sheets and refresh the central index."""
from __future__ import annotations
from pathlib import Path
from experiments.draft.render_g1 import bars_for, inputs
from experiments.draft.draft.g46_inlet import build
from experiments.draft.draft import render_g46
OUT=Path(__file__).resolve().parent/'out'
CASES={'small':{'x_dim_ft':3,'y_dim_ft':2},'typical':{'x_dim_ft':4,'y_dim_ft':6.5},'large':{'x_dim_ft':9,'y_dim_ft':10}}
def main():
 for typ in ('G4','G6'):
  dest=OUT/typ.lower();dest.mkdir(exist_ok=True)
  for name,over in CASES.items():
   raw=inputs({'inlet_type':typ,**over});bars=bars_for(raw);g=build(typ,raw,bars)
   (dest/f'{typ.lower()}_section_{name}.svg').write_text(render_g46.render_section(g,bars))
   (dest/f'{typ.lower()}_plan_{name}.svg').write_text(render_g46.render_plan(g,bars))
   from experiments.draft.draft.review_sheet import schedule
   (dest/f'schedule_{name}.html').write_text(schedule(bars))
 from experiments.draft import render_index;render_index.main()
if __name__=='__main__':main()
