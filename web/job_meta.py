"""Job metadata as it is printed on the exports.

Unit (2026-10-23) is typed free-hand next to Project and Job #, and lands in
the PDF header and shop-sheet subtitles, the XLSX header, the plain XML <job>
element and the aSa release <Structure>. Every one of those wants a single
readable line, so the same cleaning is applied in every writer:

* control characters (CR, LF, TAB, the rest of C0/C1, DEL) and the Unicode
  line / paragraph separators become a space -- a pasted "Unit 3<newline>Bldg A"
  reads "Unit 3 Bldg A" instead of breaking a header line or an XML field;
* runs of whitespace collapse to one space; the ends are trimmed;
* the text is NFC-normalised, so a composed and a decomposed accent print the
  same.

Everything readable is kept as typed: letters (accented too), digits,
spaces and punctuation such as - / # . , ( ) & : ' ". Nothing is truncated --
no length limit has been agreed for aSa's Structure field. Filenames are a
separate, stricter rule (api.main._filename_part).
"""
from __future__ import annotations

import re
import unicodedata

_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f  ]")
_SPACES = re.compile(r"\s+")


def clean_unit(text) -> str:
    """One printable line of Unit text (see module docstring)."""
    if text is None:
        return ""
    s = unicodedata.normalize("NFC", str(text))
    s = _CONTROL.sub(" ", s)
    return _SPACES.sub(" ", s).strip()


def export_job_info(job_info: dict | None) -> dict:
    """A copy of *job_info* with Unit cleaned for printing. Other keys are
    passed through untouched; an absent Unit stays absent."""
    ji = dict(job_info or {})
    if "Unit" in ji:
        ji["Unit"] = clean_unit(ji["Unit"])
    return ji
