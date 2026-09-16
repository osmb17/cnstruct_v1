"""Export the batch PDFs and a stacked PNG of their marked sheets for review.
    python3 -m experiments.draft.markaudit.render_pdfs "GO Inlet" "G2 Inlet" ...
"""
import io, contextlib, os, sys, fitz
from PIL import Image
from .audit import CASES, OUT, run_case
from web.pdf_gen import make_pdf
from vistadetail.engine.templates import TEMPLATE_REGISTRY

def export(names, both=False, dpi=90):
    out = os.path.join(OUT, "pdf"); os.makedirs(out, exist_ok=True)
    ims = []
    for name in names:
        cases = CASES[name] if both else CASES[name][:1]
        for tag, extra in cases:
            t, raw, bars, _g = run_case(name, extra)
            with contextlib.redirect_stdout(io.StringIO()):
                pdf = make_pdf(bars, name, {"Project": "approval queue"}, raw, TEMPLATE_REGISTRY[name])
            p = os.path.join(out, f"{name.replace(' ', '_')}_{tag}.pdf"); open(p, "wb").write(pdf)
            for pg in fitz.open(p):
                if pg.rect.width > pg.rect.height and "MK " in pg.get_text():
                    fn = os.path.join(out, f"sheet_{name.replace(' ', '_')}_{tag}_{pg.number}.png")
                    pg.get_pixmap(dpi=dpi).save(fn); ims.append(fn)
    return ims

if __name__ == "__main__":
    names = sys.argv[1:] or list(CASES)
    fns = export(names)
    ims = [Image.open(f) for f in fns]
    s = Image.new("RGB", (max(i.width for i in ims), sum(i.height for i in ims)), "white"); y = 0
    for i in ims: s.paste(i, (0, y)); y += i.height
    s.save(os.path.join(OUT, "pdf", "check.png")); print(os.path.join(OUT, "pdf", "check.png"), len(ims))
