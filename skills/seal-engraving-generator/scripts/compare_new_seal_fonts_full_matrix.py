"""Extracted rendering helpers from the existing seal project; no machine paths."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

COLORS = [
    {
        "slug": "cinnabar",
        "label": "朱砂",
        "rgb": (166, 43, 29),
        "opacity": {"yang": 218, "yin": 184},
        "wear": 0.012,
        "border_wear": 0.34,
    },
    {
        "slug": "deep",
        "label": "暗朱",
        "rgb": (116, 34, 28),
        "opacity": {"yang": 224, "yin": 194},
        "wear": 0.016,
        "border_wear": 0.42,
    },
    {
        "slug": "aged",
        "label": "旧印泥",
        "rgb": (143, 66, 49),
        "opacity": {"yang": 178, "yin": 158},
        "wear": 0.031,
        "border_wear": 0.70,
    },
]

def tight_glyph(char: str, font_path: Path, size: int) -> Image.Image:
    font = ImageFont.truetype(str(font_path), size)
    bbox = font.getbbox(char)
    pad = max(6, round(size * 0.08))
    glyph = Image.new(
        "L",
        (max(1, bbox[2] - bbox[0]) + pad * 2, max(1, bbox[3] - bbox[1]) + pad * 2),
        0,
    )
    ImageDraw.Draw(glyph).text(
        (pad - bbox[0], pad - bbox[1]), char, font=font, fill=255
    )
    ink = glyph.getbbox()
    if ink is None:
        raise ValueError(f"字体 {font_path} 无法渲染字符：{char}")
    return glyph.crop(ink)
