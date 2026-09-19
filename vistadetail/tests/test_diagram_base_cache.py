"""Static sheet reuse must preserve pixels, notice asset edits, and stay bounded."""
import os
import numpy as np
import pytest
from PIL import Image
from web import diagram_gen as d


@pytest.fixture(autouse=True)
def clear_cache():
    d._cached_plan_base_img.cache_clear()
    yield
    d._cached_plan_base_img.cache_clear()


def sheet(path, width=100):
    pixels = np.full((120, width, 3), 255, dtype=np.uint8)
    pixels[20:90, 20:70] = 0
    Image.fromarray(pixels).save(path)


def test_reuses_identical_pixels_without_reopening_image(tmp_path, monkeypatch):
    path = tmp_path / 'sheet.png'
    sheet(path)
    original = Image.open
    opened = []
    def track(*args, **kwargs):
        opened.append(args[0])
        return original(*args, **kwargs)
    monkeypatch.setattr(Image, 'open', track)
    first = d._plan_base_img(str(path))
    second = d._plan_base_img(str(path))
    assert len(opened) == 1
    assert first is second
    stamp = path.stat()
    uncached = d._cached_plan_base_img.__wrapped__(str(path), 0, stamp.st_mtime_ns, stamp.st_size)
    np.testing.assert_array_equal(first, uncached)
    with pytest.raises(ValueError):
        first[0, 0] = 0


def test_asset_replacement_and_crop_options_invalidate(tmp_path):
    path = tmp_path / 'sheet.png'
    sheet(path)
    first = d._plan_base_img(str(path))
    assert d._plan_base_img(str(path), inset=.1) is not first
    stamp = path.stat()
    pixels = np.full((120, 100, 3), 255, dtype=np.uint8)
    pixels[15:100, 10:80] = [30, 30, 30]
    Image.fromarray(pixels).save(path)
    os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns + 1_000_000_000))
    second = d._plan_base_img(str(path))
    assert second is not first
    assert not np.array_equal(first, second)


def test_missing_asset_can_appear_and_old_entries_are_evicted(tmp_path):
    missing = tmp_path / 'later.png'
    assert d._plan_base_img(str(missing)) is None
    sheet(missing)
    assert d._plan_base_img(str(missing)) is not None
    first_path = tmp_path / '0.png'
    arrays = []
    for n in range(5):
        path = tmp_path / f'{n}.png'
        sheet(path)
        arrays.append(d._plan_base_img(str(path)))
    assert d._cached_plan_base_img.cache_info().currsize == 4
    assert d._plan_base_img(str(first_path)) is not arrays[0]
