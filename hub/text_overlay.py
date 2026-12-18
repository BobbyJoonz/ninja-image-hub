"""Guaranteed text: render literal strings onto the generated image with a real font.

When ``text_overlay`` is enabled for a job, the model is asked for an image with NO
text (clean reserved space); the Hub then draws the exact requested strings using the
bundled OFL Vazirmatn font and Arabic shaping. This is the only path that can *guarantee*
character-perfect text — model-generated glyphs can never be guaranteed.
"""
import io
import pathlib
import re

from PIL import Image, ImageDraw, ImageFont, ImageStat

import arabic_reshaper
from bidi.algorithm import get_display

FONT_PATH = pathlib.Path(__file__).resolve().parent.parent / "assets" / "fonts" / "Vazirmatn-Variable.ttf"
FONT_SIZE = 48
MAX_LITERALS = 8
MAX_LITERAL_CHARS = 200

_QUOTED = re.compile(r"[«\"'“]([^«»\"'“\”\n]{2,200})[»\"'”]")
_LABEL = re.compile(r"(?:^|\n)\s*(headline|badge|footer|title|text|label|heading|کد|عنوان|متن|پانویس|برچسب)\s*[:：]\s*([^\n]{2,200})", re.IGNORECASE)
_STRIP = "«»\"'“”„"


def shaped(text: str) -> str:
    """Shape Persian/Arabic + apply bidi so RTL renders correctly in Pillow."""
    return get_display(arabic_reshaper.reshape(text))


def extract_literals(prompt: str) -> list[str]:
    """Pull explicit text the operator asked for out of the prompt.

    Quoted spans («...», "..." or '...') and simple ``Label: value`` lines are treated as
    literal strings that must appear verbatim. Text the model invents is not covered.
    """
    found: list[str] = []
    for match in _QUOTED.finditer(prompt or ""):
        value = match.group(1).strip().strip(_STRIP)
        if value and value not in found and len(value) <= MAX_LITERAL_CHARS:
            found.append(value)
    for match in _LABEL.finditer(prompt or ""):
        value = match.group(2).strip().strip(_STRIP)
        if value and value not in found and len(value) <= MAX_LITERAL_CHARS:
            found.append(value)
    return found[:MAX_LITERALS]


def no_text_guidance(prompt: str, literals: list[str]) -> str:
    """Append an instruction that stops ChatGPT from drawing the text itself."""
    if not literals:
        return prompt
    listing = "\n".join(f"- {item}" for item in literals)
    return (
        (prompt or "").strip()
        + "\n\nCRITICAL LAYOUT CONSTRAINT: Generate the artwork with absolutely NO text, "
        "letters, numbers, logos or watermarks anywhere. Leave clean, simple empty "
        "areas (plain dark background) where text will be placed afterwards by the "
        "design system. The following strings will be typeset separately:\n"
        + listing
        + "\nDo NOT attempt to render them. Do not add any substitute characters."
    )


def _auto_boxes(count: int, width: int, height: int) -> list[tuple[int, int, int, int]]:
    """Simple, predictable layout bands, top to bottom."""
    margin = int(width * 0.06)
    band = int(height / max(1, count))
    return [
        (margin, int(i * band + band * 0.15), width - margin, int((i + 1) * band - band * 0.10))
        for i in range(count)
    ]


def _text_ink(image, rect):
    """Pick ink + optional stroke for the rectangle the glyphs will actually cover.

    Sampling the text rectangle (not just the whole layout band) handles a dark subject in
    the middle of a light band. When the rectangle's luminance varies a lot (busy artwork),
    a 2 px stroke in the opposite colour keeps the glyphs legible. Returns (fill, stroke).
    """
    left, top, right, bottom = rect
    try:
        crop = image.crop((left, top, right, bottom)).convert("L")
        if crop.size[0] <= 0 or crop.size[1] <= 0:
            return (17, 17, 17, 255), None
        stats = ImageStat.Stat(crop)
        mean = stats.mean[0]
        stddev = stats.stddev[0]
    except Exception:  # noqa: BLE001 - never fail an overlay on a stats probe
        return (17, 17, 17, 255), None
    # (17+255)/2 = 136: choose whichever ink is farther from the local mean brightness.
    if mean >= 136:
        fill, opposite = (17, 17, 17, 255), (255, 255, 255, 255)
    else:
        fill, opposite = (255, 255, 255, 255), (17, 17, 17, 255)
    # A busy rectangle (high luminance spread) gets a thin outline so glyph edges survive
    # patterned artwork; flat bands stay clean with no stroke.
    stroke = (opposite, 2) if stddev >= 35 else None
    return fill, stroke


def render(image_bytes: bytes, texts: list[str], *, max_width_ratio: float = 0.88) -> bytes:
    """Draw ``texts`` onto the image and return the composed PNG bytes.

    Text colour adapts to the artwork under each band (mean luminance of the source
    image inside the band box): dark ink on light/white backgrounds and white ink on dark
    ones. Fixed white ink was invisible on a white poster (live 2026-12-18 job
    ``4df70721``: the composed image differed from the raw model image by max 2/255 per
    channel — the "guaranteed" text could not be read, even though the job completed).

    Ink is then confirmed against the exact rectangle the glyphs cover; a busy rectangle
    (high luminance spread, e.g. illustration/photo behind the text) gains a 2 px outline
    in the opposite colour so the text stays legible without redesigning the artwork.
    """
    texts = [t for t in (texts or []) if t][:MAX_LITERALS]
    if not texts:
        return image_bytes
    image = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    width, height = image.size
    layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    boxes = _auto_boxes(len(texts), width, height)
    luminance = ImageStat.Stat(image.convert("L")).mean[0] if width and height else 255.0
    # Per-band decision: a poster can have a dark header and a light body. Fall back to
    # the whole-image mean if a crop is empty.
    for text, box in zip(texts, boxes):
        left, top, right, bottom = box
        band_mean = luminance
        try:
            crop = image.crop((max(0, left), max(0, top), min(width, right), min(height, bottom)))
            if crop.size[0] > 0 and crop.size[1] > 0:
                band_mean = ImageStat.Stat(crop.convert("L")).mean[0]
        except Exception:  # noqa: BLE001 - short band: keep the whole-image estimate
            pass
        # Adapt font size to each band; serif-free Vazirmatn stays legible.
        band_height = max(8, bottom - top)
        size = max(14, int(band_height * 0.62))
        font = ImageFont.truetype(str(FONT_PATH), size)
        label = shaped(text)
        bbox = draw.textbbox((0, 0), label, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        max_w = int((right - left) * max_width_ratio)
        if tw > max_w:
            size = max(12, int(size * max_w / tw))
            font = ImageFont.truetype(str(FONT_PATH), size)
            bbox = draw.textbbox((0, 0), label, font=font)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = left + max(0, (right - left - tw) // 2)
        y = top + max(0, (band_height - th) // 2) - bbox[1]
        ink_rect = (
            max(0, x),
            max(0, y),
            min(width, x + max(1, tw)),
            min(height, y + max(1, th)),
        )
        if ink_rect[2] > ink_rect[0] and ink_rect[3] > ink_rect[1]:
            fill, stroke = _text_ink(image, ink_rect)
        else:
            fill, stroke = ((17, 17, 17, 255) if band_mean >= 136 else (255, 255, 255, 255)), None
        if stroke is not None:
            draw.text((x, y), label, font=font, fill=fill,
                      stroke_width=stroke[1], stroke_fill=stroke[0])
        else:
            draw.text((x, y), label, font=font, fill=fill)
    composed = Image.alpha_composite(image, layer).convert("RGB")
    out = io.BytesIO()
    composed.save(out, format="PNG")
    return out.getvalue()
