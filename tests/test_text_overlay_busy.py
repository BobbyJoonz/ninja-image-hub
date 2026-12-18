"""Text overlay on busy/patterned artwork: dark subject under the glyph rectangle and
high-contrast patterns must stay readable (stroke fallback).

Follow-up to the v0.22.5 adaptive-ink fix: ink is chosen from the exact rectangle the
glyphs cover, and a busy rectangle (high luminance spread) gets a 2 px opposite-colour
outline. Existing flat light/dark tests live in tests/test_text_overlay_contrast.py.
"""
import io

import numpy as np
from PIL import Image, ImageChops

from hub import text_overlay


def _png(image):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _diff_pixels(raw, composed, box=None):
    a = Image.open(io.BytesIO(raw)).convert("RGB")
    b = Image.open(io.BytesIO(composed)).convert("RGB")
    diff = ImageChops.difference(a, b)
    if box:
        diff = diff.crop(box)
    hist = diff.convert("L").histogram()
    return sum(hist[41:])


def test_dark_subject_inside_light_band_still_gets_readable_ink():
    # White poster with a dark rectangle exactly where the first literal is centered.
    image = Image.new("RGB", (900, 500), (252, 252, 252))
    for y in range(140, 330):
        for x in range(220, 680):
            image.putpixel((x, y), (18, 18, 18))
    raw = _png(image)
    composed = text_overlay.render(raw, ["DARK CENTER"])
    assert composed != raw
    # Glyph pixels land inside the dark rectangle; white ink (or stroke) must be visible
    # there. Count visible changes over the whole image (the rectangle covers the glyphs).
    changed = _diff_pixels(raw, composed)
    assert changed > 200
    out = Image.open(io.BytesIO(composed)).convert("L")
    region = out.crop((220, 140, 680, 330))
    # Bright ink pixels appear in the dark region.
    bright = np.asarray(region) > 200
    assert int(bright.sum()) > 50
    # Outside the dark rectangle nothing was painted (background stays white).
    outside = out.crop((0, 0, 900, 120))
    assert np.asarray(outside).min() > 240


def test_busy_striped_background_gets_stroke_and_remains_visible():
    # Alternating dark/light stripes: luminance mean near mid, high stddev -> stroke.
    image = Image.new("RGB", (900, 500), (245, 245, 245))
    for x in range(0, 900, 16):
        for y in range(0, 500):
            for dx in range(8):
                if x + dx < 900:
                    image.putpixel((x + dx, y), (12, 12, 12))
    raw = _png(image)
    composed = text_overlay.render(raw, ["STRIPED TEXT"])
    assert composed != raw
    changed = _diff_pixels(raw, composed)
    assert changed > 300
    # Deterministic even with stroke.
    assert composed == text_overlay.render(raw, ["STRIPED TEXT"])


def test_busy_outline_improves_contrast_over_no_stroke_layout():
    # Direct check of the helper contract: busy rect -> stroke, flat rect -> none.
    flat_light = Image.new("RGB", (300, 120), (250, 250, 250))
    fill, stroke = text_overlay._text_ink(flat_light, (0, 0, 300, 120))
    assert fill == (17, 17, 17, 255) and stroke is None
    flat_dark = Image.new("RGB", (300, 120), (10, 10, 10))
    fill, stroke = text_overlay._text_ink(flat_dark, (0, 0, 300, 120))
    assert fill == (255, 255, 255, 255) and stroke is None
    busy = Image.new("RGB", (300, 120), (250, 250, 250))
    for x in range(0, 300, 20):
        for y in range(120):
            for dx in range(10):
                if x + dx < 300:
                    busy.putpixel((x + dx, y), (10, 10, 10))
    _fill, stroke = text_overlay._text_ink(busy, (0, 0, 300, 120))
    assert stroke is not None and stroke[1] == 2
