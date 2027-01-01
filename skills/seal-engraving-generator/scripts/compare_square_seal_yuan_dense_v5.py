"""Extracted rendering helpers from the existing seal project; no machine paths."""

from __future__ import annotations

import random

from pathlib import Path

from typing import Any

import numpy as np

from PIL import Image, ImageChops, ImageFilter

import compare_new_seal_fonts_full_matrix as common

import compare_square_seal_organic_v4 as base

import compare_gourd_oval_seal_shapes as organic

SINGLE_STROKE_GLYPHS = frozenset("一丨丶丿乙亅")

def dense_cells() -> list[tuple[float, float, float, float]]:
    """右列山海、左列入画；格口互相轻叠，让字块能够咬合。"""
    return [
        (0.505, 0.066, 0.938, 0.493),  # 山：右上
        (0.492, 0.474, 0.944, 0.944),  # 海：右下
        (0.058, 0.068, 0.512, 0.494),  # 入：左上
        (0.052, 0.474, 0.518, 0.948),  # 画／畫：左下
    ]

def proportional_target_size(
    char: str,
    source_size: tuple[int, int],
    maximum_size: tuple[int, int],
    cell_size: tuple[int, int],
) -> tuple[int, int]:
    """Fit a glyph proportionally; only shorten explicit one-stroke glyphs."""
    source_w, source_h = source_size
    maximum_w, maximum_h = maximum_size
    cell_w, cell_h = cell_size
    scale = min(
        maximum_w / max(1, source_w),
        maximum_h / max(1, source_h),
    )
    if char in SINGLE_STROKE_GLYPHS:
        if source_w >= source_h:
            scale = min(scale, cell_w * 0.68 / max(1, source_w))
        else:
            scale = min(scale, cell_h * 0.68 / max(1, source_h))
    return (
        max(1, round(source_w * scale)),
        max(1, round(source_h * scale)),
    )

def fit_dense_glyphs(
    text: str,
    font_path: Path,
    bold_filter: int,
    safe_mask: Image.Image,
    layout_seed: int,
    center_pull_px: int = 0,
    horizontal_fill_boost: float = 1.0,
) -> list[Image.Image]:
    """逐字贴近半印面边界，返回独立遮罩以便检查粘连比例。"""
    if len(text) != 4:
        raise ValueError("密排方章只接受四个字")
    width, height = base.SIZE
    angles = [-0.22, 0.28, 0.20, -0.30]
    masks: list[Image.Image] = []
    for index, (char, cell) in enumerate(zip(text, dense_cells())):
        glyph = common.tight_glyph(char, font_path, 680)
        if bold_filter >= 3:
            kernel = bold_filter if bold_filter % 2 else bold_filter + 1
            glyph = glyph.filter(ImageFilter.MaxFilter(kernel))
        rng = random.Random(layout_seed + index * 7919)
        x0, y0, x1, y1 = cell
        cell_w = round((x1 - x0) * width)
        cell_h = round((y1 - y0) * height)
        # 密排以格口为先，保留少量繁简差：下方繁字略大，上方简字略收。
        fill_ratio = 0.985 if index in (1, 3) else 0.955
        maximum_w = round(cell_w * fill_ratio * horizontal_fill_boost)
        maximum_h = round(cell_h * (0.985 if index in (1, 3) else 0.955))
        # Preserve every font glyph's native aspect ratio. The previous
        # geometry-only "extreme vertical" branch misclassified naturally
        # narrow multi-stroke glyphs such as 崇羲“水” and compressed them again.
        # Explicit one-stroke glyphs keep the old intent—avoid touching the
        # frame—but are shortened proportionally instead of being distorted.
        base_w, base_h = proportional_target_size(
            char,
            glyph.size,
            (maximum_w, maximum_h),
            (cell_w, cell_h),
        )
        angle = angles[index] + rng.uniform(-0.11, 0.11)
        # 向印边和中缝各偏一两像素，形成逼边、咬合，而不是任意抖动。
        # 右列向左、左列向右即为收紧中缝；默认 0 保持 V5 不变。
        center_shift_x = [-center_pull_px, -center_pull_px, center_pull_px, center_pull_px][index]
        edge_shift_x = [2, 2, -2, -2][index] + center_shift_x
        edge_shift_y = [-1, 2, -1, 2][index]
        shift_x = edge_shift_x + rng.randint(-1, 1)
        shift_y = edge_shift_y + rng.randint(-1, 1)
        if char in SINGLE_STROKE_GLYPHS:
            # Do not pull a one-stroke glyph toward the frame or center seam.
            shift_x = 0
            shift_y = 0
        fitted: Image.Image | None = None
        position: tuple[int, int] | None = None
        for step in range(26):
            scale = 1.0 - step * 0.018
            target = glyph.resize(
                (max(1, round(base_w * scale)), max(1, round(base_h * scale))),
                Image.Resampling.LANCZOS,
            ).rotate(angle, Image.Resampling.BICUBIC, expand=True)
            px = round(x0 * width + (cell_w - target.width) / 2) + shift_x
            py = round(y0 * height + (cell_h - target.height) / 2) + shift_y
            safe_region = safe_mask.crop((px, py, px + target.width, py + target.height))
            if ImageChops.subtract(target, safe_region).getbbox() is None:
                fitted, position = target, (px, py)
                break
        if fitted is None or position is None:
            raise RuntimeError(f"字形无法排入元印式密格：{char}")
        char_mask = Image.new("L", base.SIZE, 0)
        char_mask.paste(fitted, position)
        masks.append(char_mask)
    return masks

def contact_metrics(
    masks: list[Image.Image],
    outline: Image.Image,
) -> dict[str, Any]:
    """限制字符互相吞并；相触可以，显著重叠不可以。"""
    arrays = [np.asarray(mask) >= 64 for mask in masks]
    pairs = [(0, 1), (2, 3), (0, 2), (1, 3)]
    ratios: dict[str, float] = {}
    for left, right in pairs:
        overlap = int(np.count_nonzero(arrays[left] & arrays[right]))
        denominator = max(1, min(int(np.count_nonzero(arrays[left])), int(np.count_nonzero(arrays[right]))))
        ratios[f"{left}-{right}"] = round(overlap / denominator, 5)
    combined = np.any(np.stack(arrays), axis=0)
    frame = np.asarray(outline) >= 64
    frame_contact = int(np.count_nonzero(combined & frame))
    return {
        "adjacent_overlap_ratios": ratios,
        "max_adjacent_overlap_ratio": max(ratios.values()),
        "frame_contact_pixels": frame_contact,
    }
