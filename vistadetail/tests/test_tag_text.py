"""The diagram callout subtitle (web/pdf_shopdrawings.short_note): the family
name plus the row's spacing as "@...oc", taken from the barlist row first.
Spacing is exposed, never invented."""
import pytest

from web.pdf_shopdrawings import short_note, spacing_of


class TestSpacingInSubtitles:
    def test_integer_spacing_from_the_bar_row(self):
        assert short_note("top slab A bars @5\" oc", "Top slab A bars @5oc") == "top slab A-bars @5oc"
        assert short_note("wall horiz short @12\" oc, 1' hook EE",
                          "Wall horiz short @12oc, 1ft hook EE") == "wall horiz short @12oc"

    def test_fractional_spacing_is_kept_exact(self):
        assert short_note("invert a-bars @5.5\" oc", "Invert a-bars @5.5\" oc") == "invert a-bars @5.5oc"
        assert short_note("vertical e-bars @7.5\" oc, inside face",
                          "Vertical e-bars @13.5\" oc") == "vertical e-bars @13.5oc"
        assert spacing_of("@5.0\" oc") == "@5oc"                 # trailing zero dropped, not "@5.oc"

    def test_missing_or_unresolved_spacing_is_omitted(self):
        assert short_note("invert i-bars, both barrels", "Invert i-bars (count table)  x2 barrels") == "invert i-bars"
        assert short_note("D2 opening hoops", "D2 opening hoops, 1 each") == "D2 opening hoops"
        # an approximate spacing ("@~7") is not a schedule value: leave it off
        assert short_note("wall spreader U-bars, 6\" tails",
                          "Wall spreader U-bars @≈7\" oc  (6\" tails)") == "wall spreader U-bars"
        for bad in ("@?", "@@", "@None", "@0oc", " oc oc"):
            assert bad not in short_note("verts, short walls", "Wall vert short walls")

    def test_existing_spacing_in_the_note_is_not_duplicated_and_the_row_wins(self):
        out = short_note("b-bars @4.5\" oc, outside face", "Wall b-bars @5\" oc")
        assert out == "b-bars @5oc"
        assert out.count("@") == 1
        assert short_note("#4 hoops @5\" oc", "#4 hoops @5oc") == "#4 hoops @5oc"
