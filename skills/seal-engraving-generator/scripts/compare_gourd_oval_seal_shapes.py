"""Extracted rendering helpers from the existing seal project; no machine paths."""

from __future__ import annotations

import math

import random

from typing import Any

import numpy as np

from PIL import Image, ImageChops, ImageDraw, ImageFilter

def estimate_stroke_width(mask: Image.Image) -> float:
    """以二值字形面积/边界估算实际渲染笔画宽度。"""
    binary = mask.point(lambda value: 255 if value >= 128 else 0)
    eroded = binary.filter(ImageFilter.MinFilter(3))
    edge = ImageChops.subtract(binary, eroded)
    area = int(np.count_nonzero(np.asarray(binary)))
    perimeter = int(np.count_nonzero(np.asarray(edge)))
    return 2.0 * area / max(1, perimeter)

def correlated_noise(
    size: tuple[int, int],
    nrng: np.random.Generator,
    cell_px: int,
    blur_px: float = 0.0,
) -> np.ndarray:
    """生成 0..1 的低频随机场，避免独立像素形成撒盐噪声。"""
    width, height = size
    grid_w = max(3, math.ceil(width / cell_px) + 2)
    grid_h = max(3, math.ceil(height / cell_px) + 2)
    grid = Image.fromarray(nrng.integers(0, 256, (grid_h, grid_w), dtype=np.uint8))
    field = grid.resize(size, Image.Resampling.BICUBIC)
    if blur_px > 0:
        field = field.filter(ImageFilter.GaussianBlur(blur_px))
    return np.asarray(field, dtype=np.float32) / 255.0

def roughen_glyph_edges(
    glyphs: Image.Image,
    safe_mask: Image.Image,
    seed: int,
    strength: float,
) -> Image.Image:
    """只扰动字形轮廓的一两像素，保留骨架，模拟冲刀光毛两面。"""
    base = np.asarray(glyphs, dtype=np.float32)
    eroded = np.asarray(glyphs.filter(ImageFilter.MinFilter(3)), dtype=np.float32)
    dilated = np.asarray(glyphs.filter(ImageFilter.MaxFilter(3)), dtype=np.float32)
    inner_edge = np.clip(base - eroded, 0, 255)
    outer_edge = np.clip(dilated - base, 0, 255)
    nrng = np.random.default_rng(seed)
    inward = correlated_noise(glyphs.size, nrng, 9, 1.2)
    outward = correlated_noise(glyphs.size, nrng, 12, 1.5)
    # 右下侧稍毛、左上侧稍光，方向性很弱，避免成为明显特效。
    height, width = base.shape
    yy, xx = np.mgrid[0:height, 0:width]
    directional = 0.72 + 0.28 * (0.58 * xx / width + 0.42 * yy / height)
    cut = inner_edge * np.clip((inward - 0.43) / 0.42, 0, 1) * directional * strength
    burr = outer_edge * np.clip((outward - 0.57) / 0.34, 0, 1) * (strength * 0.58)
    result = np.clip(base - cut + burr, 0, 255).astype(np.uint8)
    return ImageChops.multiply(Image.fromarray(result), safe_mask)

def apply_ink_texture(
    alpha: Image.Image,
    color: dict[str, Any],
    mode: str,
    rng: random.Random,
) -> Image.Image:
    values = np.asarray(alpha, dtype=np.float32)
    nrng = np.random.default_rng(rng.randrange(0, 2**32))
    height, width = values.shape
    binary = alpha.point(lambda value: 255 if value >= 24 else 0)

    # 压力场：中心略实、边缘略虚，并叠加低频蘸泥不均。
    yy, xx = np.mgrid[0:height, 0:width]
    pressure_cx = width * rng.uniform(0.43, 0.57)
    pressure_cy = height * rng.uniform(0.43, 0.57)
    radial = ((xx - pressure_cx) / (width * 0.66)) ** 2 + ((yy - pressure_cy) / (height * 0.66)) ** 2
    pressure = np.clip(0.78 + 0.22 * np.exp(-1.65 * radial), 0.74, 1.0)
    pressure *= 0.90 + 0.10 * correlated_noise(alpha.size, nrng, 72, 8)
    values *= pressure

    texture_level = {"cinnabar": 0.82, "deep": 1.00, "aged": 1.42}.get(
        str(color["slug"]), 1.0
    )

    # 低频片状缺印：阈值化连续随机场，形状天然不规则，不再画圆斑。
    blob_field = correlated_noise(alpha.size, nrng, 34, 2.2)
    ink_pixels = values > 6
    if np.any(ink_pixels):
        target_fraction = min(0.11, 0.030 * texture_level)
        threshold = float(np.quantile(blob_field[ink_pixels], 1.0 - target_fraction))
        blob_loss = np.clip((blob_field - threshold) / max(0.06, 1.0 - threshold), 0, 1)
        values *= 1.0 - blob_loss * min(0.88, 0.61 * texture_level)

    # 边缘距离场的近似：笔画、印框、白文孔洞的边缘优先崩蚀，内部保持较完整。
    edge_radius = 3 if mode == "yin" else 2
    eroded = binary.copy()
    for _ in range(edge_radius):
        eroded = eroded.filter(ImageFilter.MinFilter(3))
    edge_band = np.asarray(ImageChops.subtract(binary, eroded), dtype=np.float32) / 255.0
    edge_field = correlated_noise(alpha.size, nrng, 8, 0.8)
    edge_threshold = 0.58 if color["slug"] == "aged" else 0.66
    edge_loss = np.clip((edge_field - edge_threshold) / (1.0 - edge_threshold), 0, 1)
    edge_strength = min(0.84, 0.58 * texture_level) * (0.68 if mode == "yang" else 1.0)
    values *= 1.0 - edge_band * edge_loss * edge_strength

    # 细砂眼也按边缘加权，避免在粗笔画腹部均匀穿孔。
    fine_random = nrng.random(values.shape)
    probability = float(color["wear"]) * (0.32 + 1.72 * edge_band)
    fine_loss = fine_random < probability
    values[fine_loss] *= nrng.uniform(0.04, 0.46, int(np.count_nonzero(fine_loss)))

    # 少量方向性纤维拉痕，最终只会显示在原有印迹之内。
    fiber_mask = Image.new("L", alpha.size, 255)
    fiber_draw = ImageDraw.Draw(fiber_mask)
    for _ in range(round(42 * texture_level)):
        x0 = rng.randrange(width)
        y0 = rng.randrange(height)
        length = rng.randint(7, 25)
        slope = rng.uniform(-0.20, 0.20)
        fiber_draw.line(
            (x0, y0, x0 + length, y0 + round(length * slope)),
            fill=rng.randint(155, 225),
            width=1,
        )
    values *= np.asarray(fiber_mask, dtype=np.float32) / 255.0

    opacity = int(color["opacity"][mode])
    values = np.uint8(np.clip(values / 255.0 * opacity, 0, 255))
    result = Image.new("RGBA", alpha.size, (*color["rgb"], 0))
    result.putalpha(Image.fromarray(values))
    return result
