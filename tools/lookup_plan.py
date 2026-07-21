#!/usr/bin/env python3
"""Look up and render sheets from the Caltrans 2025 Standard Plans book.

The full book (638 pages, ~144 MB) is not in this repo. It lives at
BOOK_PATH below, and it is a real vector PDF with an intact text layer, so
every sheet is greppable without OCR.

    ./tools/lookup_plan.py D72B              # where is it, what is it
    ./tools/lookup_plan.py G1 G2 --search    # which sheets mention these
    ./tools/lookup_plan.py D72B --render     # PNG of the sheet
    ./tools/lookup_plan.py D72B --text       # text layer of the sheet

Rebuild the index after dropping in a new edition:

    ./tools/lookup_plan.py --reindex
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

EDITION = "2025"
BOOK_PATH = Path(
    "/Users/osmb/VistaSteel/VistaProgram/data/standards/caltrans/2025"
    "/caltransstandardplans2025.pdf"
)
INDEX_PATH = Path(__file__).with_name("caltrans2025_plan_index.json")

# Printed sheet number -> PDF page. Holds for 441 of 459 cross-checkable plans;
# only used as a fallback when a plan's title block could not be read directly.
SHEET_TO_PAGE_OFFSET = 23


def load_index() -> dict:
    if not INDEX_PATH.exists():
        sys.exit(f"missing {INDEX_PATH}; run --reindex to build it")
    return json.loads(INDEX_PATH.read_text())["plans"]


def open_book():
    try:
        import fitz  # PyMuPDF
    except ImportError:
        sys.exit("PyMuPDF not installed: python3 -m pip install pymupdf")
    if not BOOK_PATH.exists():
        sys.exit(f"standard plans book not found at {BOOK_PATH}")
    return fitz.open(BOOK_PATH)


def cmd_lookup(codes: list[str], plans: dict) -> int:
    missing = 0
    for raw in codes:
        code = raw.upper()
        entry = plans.get(code)
        if entry is None:
            near = [c for c in plans if c.startswith(code)][:8]
            print(f"{code}: not in index" + (f" (did you mean {', '.join(near)}?)" if near else ""))
            missing = 1
            continue
        flag = "" if entry["verified"] else "  [page inferred from TOC, unverified]"
        sheet = f" sheet {entry['sheet']}" if entry["sheet"] else ""
        print(f"{code}: PDF page {entry['page']}{sheet}{flag}")
        if entry["title"]:
            print(f"    {entry['title']}")
    return missing


def cmd_search(terms: list[str], plans: dict) -> int:
    """Full-text scan of the book for sheets mentioning every term."""
    doc = open_book()
    wanted = [t.upper() for t in terms]
    page_to_plan = {e["page"]: c for c, e in plans.items()}
    hits = 0
    for i in range(doc.page_count):
        text = doc[i].get_text().upper()
        flat = re.sub(r"[ \t]+", "", text)
        if all(t in text or t in flat for t in wanted):
            code = page_to_plan.get(i + 1, "?")
            title = plans.get(code, {}).get("title", "")
            print(f"  p{i + 1:<4} {code:8s} {title}")
            hits += 1
    if not hits:
        print(f"no sheet mentions all of: {', '.join(terms)}")
    return 0


def resolve_page(code: str, plans: dict) -> int:
    entry = plans.get(code.upper())
    if entry is None:
        sys.exit(f"{code}: not in index")
    return entry["page"]


def cmd_render(codes: list[str], plans: dict, dpi: int, outdir: Path) -> int:
    doc = open_book()
    outdir.mkdir(parents=True, exist_ok=True)
    for raw in codes:
        code = raw.upper()
        page = resolve_page(code, plans)
        dest = outdir / f"{code}_p{page}.png"
        doc[page - 1].get_pixmap(dpi=dpi).save(dest)
        print(f"{code} -> {dest}")
    return 0


def cmd_text(codes: list[str], plans: dict) -> int:
    doc = open_book()
    for raw in codes:
        code = raw.upper()
        page = resolve_page(code, plans)
        print(f"===== {code}  (PDF page {page}) =====")
        print(doc[page - 1].get_text())
    return 0


def cmd_reindex() -> int:
    """Rebuild the index from the book: TOC for titles, title blocks for pages."""
    doc = open_book()
    pages = [doc[i].get_text() for i in range(doc.page_count)]

    # Table of contents lines look like:  TITLE ..... D93A ..... 252
    # The trailing page number is optional: on some rows the page-number column
    # is extracted as a separate text run, leaving the line ending at the dots.
    # The title and code are still there, and the page comes off the title block
    # anyway, so those rows are worth keeping.
    # The leader before the code can be as short as two dots when the title is
    # long enough to crowd the column (".. D82"); the leader after it stays long.
    toc_line = re.compile(
        r"^(.*?)\.{2,}\s*([A-Z][A-Z0-9\-]*[A-Z0-9])\s*\.{3,}\s*(\d{1,3})?\s*$"
    )
    toc: dict[str, tuple[str, int | None]] = {}
    for text in pages[:20]:
        prev = ""
        for line in text.splitlines():
            s = line.strip()
            m = toc_line.match(s)
            if m:
                title = m.group(1).strip()
                if title.startswith(".") or len(title) < 6:
                    title = f"{prev} {title}".strip()
                sheet = int(m.group(3)) if m.group(3) else None
                toc[m.group(2)] = (re.sub(r"[\s\xa0]+", " ", title).strip(" ."), sheet)
            prev = s if (s and "...." not in s) else ""

    # Each sheet stamps its own code, e.g. "2025 STA ND A RD PLA N D72B".
    # The intra-word spacing is an artifact of the PDF, so strip it first.
    #
    # The edition year in the pattern is load-bearing: drawings cross-reference
    # each other as "See Standard Plan D73G for tables", with no year. Without
    # the year those references match first and a sheet gets filed under its
    # neighbour's code (D73G landed on D73F's page). Codes are also length-capped
    # so a stripped run of body text cannot masquerade as one.
    block = re.compile(rf"{EDITION}STANDARDPLAN\s*([A-Z][A-Z0-9\-]{{1,7}}[A-Z0-9])\s*\n")
    truth: dict[str, int] = {}
    for i, text in enumerate(pages):
        m = block.search(re.sub(r"[ \t]+", "", text))
        if m:
            truth.setdefault(m.group(1), i + 1)

    plans, unlocatable = {}, []
    for code in sorted(set(toc) | set(truth)):
        title, sheet = toc.get(code, ("", None))
        page = truth.get(code)
        if page is None and sheet is None:
            # Listed in the contents but its sheet was never found and the row
            # carried no page number: nothing to point at.
            unlocatable.append(code)
            continue
        plans[code] = {
            "page": page if page is not None else sheet + SHEET_TO_PAGE_OFFSET,
            "sheet": sheet,
            "title": title,
            "verified": page is not None,
        }

    INDEX_PATH.write_text(
        json.dumps(
            {
                "_meta": {
                    "source_pdf": str(BOOK_PATH),
                    "edition": EDITION,
                    "total_pages": doc.page_count,
                    "page": "1-based PDF page index (what you pass to a renderer)",
                    "sheet": "printed sheet number; page-23 for nearly every plan",
                    "title": "from the book table of contents; empty when unparseable",
                    "verified": "true = code was read directly off that page title block",
                },
                "plans": plans,
            },
            indent=1,
            sort_keys=True,
        )
    )
    verified = sum(1 for p in plans.values() if p["verified"])
    titled = sum(1 for p in plans.values() if p["title"])
    print(f"wrote {INDEX_PATH}: {len(plans)} plans, {verified} page-verified, {titled} titled")
    if unlocatable:
        print(f"  skipped {len(unlocatable)} with no findable page: {', '.join(unlocatable)}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("codes", nargs="*", help="plan codes (D72B) or, with --search, keywords")
    ap.add_argument("--search", action="store_true", help="full-text scan for sheets mentioning all terms")
    ap.add_argument("--render", action="store_true", help="render each sheet to PNG")
    ap.add_argument("--text", action="store_true", help="dump each sheet's text layer")
    ap.add_argument("--dpi", type=int, default=150, help="render DPI (150 reads dimension tables fine)")
    ap.add_argument("--outdir", type=Path, default=Path("/tmp/caltrans_sheets"))
    ap.add_argument("--reindex", action="store_true", help="rebuild the index from the book")
    args = ap.parse_args()

    if args.reindex:
        return cmd_reindex()
    if not args.codes:
        ap.print_help()
        return 1

    plans = load_index()
    if args.search:
        return cmd_search(args.codes, plans)
    if args.render:
        return cmd_render(args.codes, plans, args.dpi, args.outdir)
    if args.text:
        return cmd_text(args.codes, plans)
    return cmd_lookup(args.codes, plans)


if __name__ == "__main__":
    sys.exit(main())
