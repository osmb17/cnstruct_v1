"""Final check on the SHIPPED sheets: is there ink under every leader tip?
Reads out/markaudit/report.json (written by audit.py) and the plain PNGs."""
import json, os, io
import numpy as np
from PIL import Image
from .audit import OUT

def ink_under(png_path, x, y, r=3):
    a = np.asarray(Image.open(png_path).convert("L")); H, W = a.shape
    px, py = int(round(x * (W - 1))), int(round(y * (H - 1)))
    patch = a[max(0, py - r):py + r + 1, max(0, px - r):px + r + 1]
    return bool((patch < 140).any())

def main():
    r = json.load(open(os.path.join(OUT, "report.json")))
    bad = 0; n = 0
    for case, data in r.items():
        for v in data["views"]:
            for t in v["tags"]:
                z = v["zones"][t["zone"]]; n += 1
                ok = ink_under(os.path.join(OUT, v["plain"]), z["x"], z["y"])
                if not ok:
                    bad += 1
                    print(f"NO INK  {case} | {v['name']} | {t['mark'] or t['rule_mark']} -> {t['zone']} ({z['x']:.3f},{z['y']:.3f})")
    print(f"{n} leader tips checked, {bad} off the ink")

if __name__ == "__main__":
    main()
