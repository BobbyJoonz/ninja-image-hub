"""Text overlay must stay readable on light artwork, not just on dark backgrounds.

Live defect (2026-12-18 job ``4df70721``): a white poster with Persian literals rendered
"completed" and the overlay ran, but the fixed white ink was invisible on the white
background — the final image differed from the raw model image by at most 2/255 per
channel (a compression-only difference), so the "guaranteed" text could not be read.
Local fixed white text on dark backgrounds still works (the existing dark test).
"""
import io

from PIL import Image, ImageChops

from hub import text_overlay


def _png(colour, size=(900, 500)):
    image = Image.new("RGB", size, colour)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _changed_pixels(raw, composed):
    a = Image.open(io.BytesIO(raw)).convert("RGB")
    b = Image.open(io.BytesIO(composed)).convert("RGB")
    diff = ImageChops.difference(a, b)
    hist = diff.convert("L").histogram()
    return sum(hist[41:]), diff


def test_light_background_gets_visible_dark_text():
    raw = _png((250, 250, 250))
    composed = text_overlay.render(raw, ["خبر فوری ۱۵", "۰۲۱-۱۲۳۴۵۶۷۸"])
    assert composed != raw
    changed, _diff = _changed_pixels(raw, composed)
    # The old fixed-white ink changed zero visible pixels on a white poster.
    assert changed > 500, f"overlay text invisible on light image ({changed} changed pixels)"
    # Compare a glyph pixel: background near 250, darkest text pixels below 80.
    composed_img = Image.open(io.BytesIO(composed)).convert("L")
    assert composed_img.getextrema()[0] < 80
    assert composed_img.getextrema()[1] > 240


def test_dark_background_still_gets_white_text():
    raw = _png((12, 24, 48))
    composed = text_overlay.render(raw, ["EXACT-42"])
    changed, _ = _changed_pixels(raw, composed)
    assert changed > 100
    composed_img = Image.open(io.BytesIO(composed)).convert("L")
    assert composed_img.getextrema()[1] > 230  # white ink still used on dark artwork


def test_band_contrast_is_decided_per_band_not_globally():
    # Top half dark, bottom half light: two literals land in different bands.
    image = Image.new("RGB", (900, 500), (250, 250, 250))
    for y in range(0, 250):
        for x in range(900):
            image.putpixel((x, y), (15, 15, 15))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    raw = buffer.getvalue()
    composed = text_overlay.render(raw, ["TOP DARK", "BOTTOM LIGHT"])
    assert composed != raw
    # Both bands changed visibly: white-on-dark in the top band and dark-on-light below.
    changed, _ = _changed_pixels(raw, composed)
    assert changed > 300
    out = Image.open(io.BytesIO(composed)).convert("L")
    # Top band contains bright glyph pixels; bottom band contains dark glyph pixels.
    top_hist = out.crop((0, 0, 900, 250)).histogram()
    bottom_hist = out.crop((0, 250, 900, 500)).histogram()
    assert any(top_hist[201:])
    assert any(bottom_hist[:80])


def test_deterministic_on_light_background():
    raw = _png((255, 255, 255))
    first = text_overlay.render(raw, ["تست ۱۲۳"])
    second = text_overlay.render(raw, ["تست ۱۲۳"])
    assert first == second
