"""Zoom on every tagged anchor of a view: python3 -m ...zoom "<case>" <view idx> [box]"""
import json, os, sys
from PIL import Image
from .audit import OUT
def main(case, idx, box=90):
    r = json.load(open(os.path.join(OUT, "report.json")))[case]
    v = r["views"][int(idx)]
    im = Image.open(os.path.join(OUT, v["debug"])); W, H = im.size
    tiles = []
    for t in v["tags"]:
        z = v["zones"][t["zone"]]; x, y = z["x"] * W, z["y"] * H
        tile = im.crop((int(x - box), int(y - box), int(x + box), int(y + box))).resize((box * 3, box * 3))
        tiles.append((t["mark"] or t["rule_mark"], t["zone"], tile))
    cols = 4; rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * box * 3, rows * (box * 3 + 18)), "white")
    from PIL import ImageDraw
    d = ImageDraw.Draw(sheet)
    for i, (m, zn, tile) in enumerate(tiles):
        X, Y = (i % cols) * box * 3, (i // cols) * (box * 3 + 18)
        sheet.paste(tile, (X, Y + 18)); d.text((X + 4, Y + 2), f"{m} -> {zn}", fill=(0, 0, 0))
    out = os.path.join(OUT, f"zoom_{case}_{idx}.png".replace(" ", "_"))
    sheet.save(out); print(out, len(tiles))
if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 90)
