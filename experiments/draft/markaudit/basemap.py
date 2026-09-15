"""Dump a traced base with its detected dots + a 0.1 fraction grid, so anchor
specs can be written against the ink rather than guessed.
    python3 -m experiments.draft.markaudit.basemap g2sectionC-Cdrawing.png [inset]
"""
import os, sys
from PIL import Image, ImageDraw, ImageFont
from web import diagram_gen as dg
from .audit import OUT

def main(fname, inset=0.0):
    img = dg._plan_base_img(fname, inset)
    dots = dg._bar_dots(fname, inset)
    im = Image.fromarray(img).convert("RGB")
    W, H = im.size
    d = ImageDraw.Draw(im)
    try: font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 14)
    except Exception: font = ImageFont.load_default()
    for i in range(1, 10):
        x = W * i / 10; y = H * (1 - i / 10)
        d.line([(x, 0), (x, H)], fill=(120, 180, 255), width=1)
        d.line([(0, y), (W, y)], fill=(120, 180, 255), width=1)
        d.text((x + 2, 2), f"x{i/10:.1f}", fill=(0, 80, 200), font=font)
        d.text((2, y + 2), f"y{i/10:.1f}", fill=(0, 80, 200), font=font)
    for k, (fx, fy) in enumerate(sorted(dots, key=lambda p: (-round(p[1], 2), p[0]))):
        x, y = fx * (W - 1), (1 - fy) * (H - 1)
        d.ellipse([x - 6, y - 6, x + 6, y + 6], outline=(220, 0, 0), width=2)
        d.text((x + 7, y - 16), f"{k}", fill=(220, 0, 0), font=font)
        print(f"{k:3d}  ({fx:.3f}, {fy:.3f})")
    os.makedirs(OUT, exist_ok=True)
    out = os.path.join(OUT, "base_" + fname.replace("'", "").replace(" ", "_"))
    im.save(out)
    print(out, im.size, len(dots), "dots")

if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 0.0)
