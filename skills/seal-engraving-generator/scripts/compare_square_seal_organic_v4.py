"""Extracted rendering helpers from the existing seal project; no machine paths."""

from __future__ import annotations

import hashlib

import math

import random

from functools import lru_cache

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

SIZE = (680, 680)

SHAPE_SEED = 2026071801

def edge_wave(s: float, amplitude: float, phase: float) -> float:
    """端点为零、边中缓慢鼓缩的低频曲线。"""
    return amplitude * math.sin(math.pi * s) * (
        0.34 + 0.66 * math.sin(2.0 * math.pi * s + phase)
    )

@lru_cache(maxsize=8)
def square_fill_mask(
    size: tuple[int, int] = SIZE,
    shape_seed: int = SHAPE_SEED,
) -> Image.Image:
    """四边独立起伏、四角半径不同的不规则方印面。"""
    width, height = size
    scale = 4
    rng = random.Random(shape_seed)
    left, top = width * 0.055, height * 0.055
    right, bottom = width * 0.945, height * 0.945
    # 顺时针：左上、右上、右下、左下。刻意让四角不等半径。
    radii = [
        width * rng.uniform(0.078, 0.098),
        width * rng.uniform(0.052, 0.071),
        width * rng.uniform(0.088, 0.112),
        width * rng.uniform(0.064, 0.087),
    ]
    amplitudes = [rng.uniform(3.2, 6.5) for _ in range(4)]
    phases = [rng.uniform(0, math.tau) for _ in range(4)]
    points: list[tuple[int, int]] = []

    def add(x: float, y: float) -> None:
        points.append((round(x * scale), round(y * scale)))

    samples_edge = 54
    samples_corner = 24
    rtl, rtr, rbr, rbl = radii

    # 上边：左到右。
    for index in range(samples_edge + 1):
        s = index / samples_edge
        x = left + rtl + (right - rtr - left - rtl) * s
        add(x, top - edge_wave(s, amplitudes[0], phases[0]))
    # 右上角。
    for index in range(1, samples_corner + 1):
        theta = -math.pi / 2 + (math.pi / 2) * index / samples_corner
        add(right - rtr + rtr * math.cos(theta), top + rtr + rtr * math.sin(theta))
    # 右边：上到下。
    for index in range(1, samples_edge + 1):
        s = index / samples_edge
        y = top + rtr + (bottom - rbr - top - rtr) * s
        add(right + edge_wave(s, amplitudes[1], phases[1]), y)
    # 右下角。
    for index in range(1, samples_corner + 1):
        theta = (math.pi / 2) * index / samples_corner
        add(right - rbr + rbr * math.cos(theta), bottom - rbr + rbr * math.sin(theta))
    # 下边：右到左。
    for index in range(1, samples_edge + 1):
        s = index / samples_edge
        x = right - rbr - (right - rbr - left - rbl) * s
        add(x, bottom + edge_wave(s, amplitudes[2], phases[2]))
    # 左下角。
    for index in range(1, samples_corner + 1):
        theta = math.pi / 2 + (math.pi / 2) * index / samples_corner
        add(left + rbl + rbl * math.cos(theta), bottom - rbl + rbl * math.sin(theta))
    # 左边：下到上。
    for index in range(1, samples_edge + 1):
        s = index / samples_edge
        y = bottom - rbl - (bottom - rbl - top - rtl) * s
        add(left - edge_wave(s, amplitudes[3], phases[3]), y)
    # 左上角。
    for index in range(1, samples_corner + 1):
        theta = math.pi + (math.pi / 2) * index / samples_corner
        add(left + rtl + rtl * math.cos(theta), top + rtl + rtl * math.sin(theta))

    high = Image.new("L", (width * scale, height * scale), 0)
    ImageDraw.Draw(high).polygon(points, fill=255)
    return high.resize(size, Image.Resampling.LANCZOS)

@lru_cache(maxsize=48)
def eroded_square_mask(pixels: int, size: tuple[int, int] = SIZE) -> Image.Image:
    result = square_fill_mask(size).copy()
    for _ in range(max(1, int(pixels))):
        result = result.filter(ImageFilter.MinFilter(3))
    return result

def stable_layout_seed(text: str, font_path: Path) -> int:
    key = f"square|{text}|{font_path.name}".encode("utf-8")
    return int(hashlib.sha256(key).hexdigest()[:8], 16)
