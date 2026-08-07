"""
Tests for the vision tag reader (api/tag_vision.py).

No network: these cover the input guards and the output coercion, which are the
parts that must hold regardless of what the model returns. The guards matter
because this route accepts a caller-supplied image and spends the owner's
Anthropic credits on it.
"""
from __future__ import annotations

import base64

import pytest

from api.tag_vision import (
    MAX_IMAGE_BYTES,
    SCHEMA,
    TagVisionError,
    normalise,
    split_data_uri,
)

_PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"x" * 64).decode()


class TestImageGuards:
    def test_accepts_the_four_supported_types(self):
        for mt in ("image/png", "image/jpeg", "image/webp", "image/gif"):
            got, payload = split_data_uri(f"data:{mt};base64,{_PNG}")
            assert got == mt
            assert payload == _PNG

    def test_media_type_is_case_insensitive(self):
        assert split_data_uri(f"data:IMAGE/PNG;base64,{_PNG}")[0] == "image/png"

    def test_extra_data_uri_params_are_tolerated(self):
        assert split_data_uri(f"data:image/jpeg;charset=utf-8;base64,{_PNG}")[0] == "image/jpeg"

    def test_remote_url_is_refused(self):
        """A URL would make the server fetch an arbitrary host on the caller's
        behalf. Only inline images are ever accepted."""
        for url in ("https://evil.example/x.png", "http://169.254.169.254/latest/meta-data"):
            with pytest.raises(TagVisionError, match="not a URL"):
                split_data_uri(url)

    @pytest.mark.parametrize("uri,match", [
        (f"data:image/svg+xml;base64,{_PNG}", "Unsupported image type"),
        (f"data:application/pdf;base64,{_PNG}", "Unsupported image type"),
        ("data:image/png;base64,!!!", "could not be decoded"),
        ("data:image/png;base64,", "empty"),
        ("", "not a URL"),
    ])
    def test_bad_input_is_refused(self, uri, match):
        with pytest.raises(TagVisionError, match=match):
            split_data_uri(uri)

    def test_oversized_image_is_refused_before_any_model_call(self):
        big = base64.b64encode(b"x" * (MAX_IMAGE_BYTES + 1)).decode()
        with pytest.raises(TagVisionError, match="limit is"):
            split_data_uri(f"data:image/png;base64,{big}")

    def test_image_at_the_limit_is_accepted(self):
        at = base64.b64encode(b"x" * MAX_IMAGE_BYTES).decode()
        assert split_data_uri(f"data:image/png;base64,{at}")[0] == "image/png"


class TestNormalise:
    """The schema constrains the SHAPE of the model's answer, not its meaning.
    These are the semantic guards that sit behind it."""

    def test_bare_size_gains_its_hash(self):
        assert normalise({"size": "5"})["size"] == "#5"

    def test_size_outside_the_real_range_is_dropped(self):
        """#2 and #14 are not bars this shop cuts; a wrong size must never reach
        the optimizer, and blank forces the operator to look."""
        for bad in ("#2", "#14", "#0", "55"):
            assert normalise({"size": bad})["size"] == ""

    @pytest.mark.parametrize("size", ["#3", "#5", "#11"])
    def test_valid_sizes_survive(self, size):
        assert normalise({"size": size})["size"] == size

    def test_qty_keeps_only_digits(self):
        assert normalise({"qty": "144 pcs"})["qty"] == "144"
        assert normalise({"qty": "1 4 4"})["qty"] == "144"
        assert normalise({"qty": "none"})["qty"] == ""

    def test_whitespace_is_stripped(self):
        assert normalise({"length": "  12-4 "})["length"] == "12-4"

    def test_missing_and_non_string_fields_become_empty(self):
        out = normalise({"size": None, "length": 12, "qty": [], "mark": {}})
        assert out["size"] == out["length"] == out["qty"] == out["mark"] == ""

    def test_mark_and_note_are_bounded(self):
        out = normalise({"mark": "M" * 50, "note": "n" * 500})
        assert len(out["mark"]) == 12
        assert len(out["note"]) == 200

    def test_uncertain_survives_a_malformed_value(self):
        assert normalise({"uncertain": None})["uncertain"] == []
        assert normalise({"uncertain": "qty"})["uncertain"] == []
        assert normalise({"uncertain": ["qty", 7]})["uncertain"] == ["qty"]

    def test_every_key_is_always_present(self):
        """The tag table reads these unconditionally."""
        out = normalise({})
        assert set(out) == {"size", "length", "qty", "mark", "uncertain", "note"}

    def test_usage_is_reported_when_available(self):
        class R:
            usage = type("U", (), {"input_tokens": 1800, "output_tokens": 60})()
        out = normalise({}, R())
        assert out["usage"] == {"input_tokens": 1800, "output_tokens": 60}


class TestSchema:
    """output_config.format only guarantees the shape if the schema is strict."""

    def test_schema_is_closed_and_fully_required(self):
        assert SCHEMA["additionalProperties"] is False
        assert set(SCHEMA["required"]) == set(SCHEMA["properties"])

    def test_uncertain_is_constrained_to_real_field_names(self):
        assert set(SCHEMA["properties"]["uncertain"]["items"]["enum"]) == {
            "size", "length", "qty", "mark",
        }


pytest.importorskip("fastapi", reason="API deps not installed")

from api.main import ReadTagRequest, read_tag_photo  # noqa: E402


class TestReadTagRoute:
    def test_empty_image_is_422(self):
        with pytest.raises(Exception) as exc:
            read_tag_photo(ReadTagRequest(image="   "))
        assert getattr(exc.value, "status_code", None) == 422

    @pytest.mark.parametrize("image", [
        "https://evil.example/tag.png",
        f"data:image/svg+xml;base64,{_PNG}",
        "data:image/png;base64,@@@",
    ])
    def test_bad_image_is_a_client_error_not_a_500(self, image):
        with pytest.raises(Exception) as exc:
            read_tag_photo(ReadTagRequest(image=image))
        assert getattr(exc.value, "status_code", None) == 400

    def test_route_is_pro_gated(self):
        """It spends the owner's credits, so it must never be reachable free."""
        from api.auth import _PRO_PREFIXES
        assert any("/api/cut-plan/read-tag".startswith(p) for p in _PRO_PREFIXES)
