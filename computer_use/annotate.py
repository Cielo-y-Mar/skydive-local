"""Screenshot annotation for grounding (coordinate rulers)."""
from __future__ import annotations

import os


def _font(size: int = 14):
    from PIL import ImageFont
    for name in ("consola.ttf", "segoeui.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts", name), size)
        except OSError:
            continue
    return ImageFont.load_default()


def with_grid(img, step: int = 100, alpha: int = 62):
    """Return a copy of ``img`` with faint coordinate grid + rulers.

    The image size is unchanged, so model coordinates remain pixel coordinates
    of the same downscaled screenshot.
    """
    from PIL import Image, ImageDraw
    base = img.convert("RGB")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    w, h = base.size
    font = _font(13)
    line = (0, 220, 255, alpha)
    text_fill = (255, 235, 90, 235)
    bg_fill = (0, 0, 0, 160)
    for x in range(0, w, step):
        draw.line([(x, 0), (x, h)], fill=line, width=1)
    for y in range(0, h, step):
        draw.line([(0, y), (w, y)], fill=line, width=1)
    for x in range(0, w, step):
        label = str(x)
        box = draw.textbbox((0, 0), label, font=font)
        tw, th = box[2] - box[0], box[3] - box[1]
        draw.rectangle([x + 2, 1, x + 6 + tw, 3 + th], fill=bg_fill)
        draw.text((x + 4, 1), label, font=font, fill=text_fill)
    for y in range(step, h, step):
        label = str(y)
        draw.rectangle([1, y + 1, 40, y + 18], fill=bg_fill)
        draw.text((3, y + 1), label, font=font, fill=text_fill)
    return Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")
