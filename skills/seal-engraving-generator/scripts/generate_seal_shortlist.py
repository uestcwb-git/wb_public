"""Extracted rendering helpers from the existing seal project; no machine paths."""

from __future__ import annotations

import random

from pathlib import Path

from typing import Any

import numpy as np

from PIL import Image, ImageChops, ImageDraw, ImageFilter

import compare_square_seal_yuan_dense_v5 as v5

import seal_typography as typography

def combine_masks(
    masks: list[Image.Image],
    size: tuple[int, int] | None = None,
) -> Image.Image:
    if not masks:
        raise ValueError("至少需要一个字形遮罩")
    result = Image.new("L", size or masks[0].size, 0)
    for mask in masks:
        result = ImageChops.lighter(result, mask)
    return result

def shift_mask(mask: Image.Image, dx: int) -> Image.Image:
    shifted = Image.new("L", mask.size, 0)
    shifted.paste(mask, (dx, 0))
    return shifted

def expand_mask_x(mask: Image.Image, factor: float) -> Image.Image:
    box = mask.getbbox()
    if box is None:
        raise ValueError("空字形遮罩")
    glyph = mask.crop(box)
    width = max(1, round(glyph.width * factor))
    expanded = glyph.resize((width, glyph.height), Image.Resampling.LANCZOS)
    center_x = (box[0] + box[2]) / 2
    left = round(center_x - expanded.width / 2)
    result = Image.new("L", mask.size, 0)
    result.paste(expanded, (left, box[1]))
    return result

def set_row_seam(masks: list[Image.Image], target_gap: int) -> list[Image.Image]:
    """Set both row seams without naming or special-casing any glyph."""
    result = [mask.copy() for mask in masks]
    for right_index, left_index in ((0, 2), (1, 3)):
        right_box = result[right_index].getbbox()
        left_box = result[left_index].getbbox()
        if right_box is None or left_box is None:
            raise ValueError("空字形遮罩")
        current_gap = right_box[0] - left_box[2]
        delta = current_gap - target_gap
        left_shift = round(delta / 2)
        right_shift = -(delta - left_shift)
        result[left_index] = shift_mask(result[left_index], left_shift)
        result[right_index] = shift_mask(result[right_index], right_shift)
    return result

def width_fill_metrics(masks: list[Image.Image]) -> list[dict[str, float | int]]:
    width, _ = v5.base.SIZE
    records: list[dict[str, float | int]] = []
    for index, (mask, cell) in enumerate(zip(masks, v5.dense_cells())):
        box = mask.getbbox()
        if box is None:
            raise ValueError("空字形遮罩")
        cell_width = round((cell[2] - cell[0]) * width)
        glyph_width = box[2] - box[0]
        records.append(
            {
                "index": index,
                "cell_width_px": cell_width,
                "glyph_width_px": glyph_width,
                "width_fill": round(glyph_width / max(1, cell_width), 5),
            }
        )
    return records

def optical_factor(
    char: str,
    current_fill: float,
    target_fill: float,
    maximum: float = 1.60,
) -> float:
    if char in v5.SINGLE_STROKE_GLYPHS:
        return 1.0
    return min(maximum, max(1.0, target_fill / max(0.01, current_fill)))

def adaptive_target_fill(
    fills: list[dict[str, float | int]],
    ceiling: float,
    density_boost: float = 1.10,
) -> float:
    """Use the group's broad glyphs as its own optical reference.

    A fixed absolute target over-expands fonts whose raw glyph masks naturally
    occupy less of the nominal cells. The 75th percentile is stable for four
    glyphs and does not depend on character identity.
    """
    values = np.asarray(
        [float(item["width_fill"]) for item in fills],
        dtype=np.float64,
    )
    reference = float(np.percentile(values, 75))
    return round(min(ceiling, reference * density_boost), 5)

def review_tier(factor: float) -> str:
    if factor <= 1.20:
        return "automatic_range"
    if factor <= 1.50:
        return "visual_review_required"
    return "font_or_layout_mismatch_risk"

def candidate_factors(
    text: str,
    fills: list[dict[str, float | int]],
    target_fill: float,
    strength: float,
) -> list[float]:
    factors = []
    for char, item in zip(text, fills):
        computed = optical_factor(char, float(item["width_fill"]), target_fill)
        factors.append(
            round(min(1.60, 1.0 + (computed - 1.0) * strength), 5)
        )
    return factors

def interpolate_factors(
    computed_factors: list[float],
    strength: float,
) -> list[float]:
    return [
        round(min(1.60, 1.0 + (factor - 1.0) * strength), 5)
        for factor in computed_factors
    ]

def row_seam_gaps(masks: list[Image.Image]) -> list[int]:
    gaps = []
    for right_index, left_index in ((0, 2), (1, 3)):
        right_box = masks[right_index].getbbox()
        left_box = masks[left_index].getbbox()
        if right_box is None or left_box is None:
            raise ValueError("空字形遮罩")
        gaps.append(right_box[0] - left_box[2])
    return gaps

def layout_candidate_masks(
    base_masks: list[Image.Image],
    factors: list[float],
    frame_ratio: float,
) -> dict[str, Any]:
    expanded = [
        expand_mask_x(mask, factor)
        for mask, factor in zip(base_masks, factors)
    ]
    stroke_width = max(
        3,
        round(v5.organic.estimate_stroke_width(combine_masks(expanded))),
    )
    seam_target = stroke_width
    expanded = set_row_seam(expanded, seam_target)

    height = v5.base.SIZE[1]
    width = round(height * frame_ratio)
    border_px = max(5, min(20, stroke_width))
    fill = v5.base.square_fill_mask((width, height)).copy()
    inner = v5.base.eroded_square_mask(border_px, (width, height)).copy()
    outline = ImageChops.subtract(fill, inner)
    safe = v5.base.eroded_square_mask(max(3, border_px - 2), (width, height))

    group_box = combine_masks(expanded).getbbox()
    inner_box = inner.getbbox()
    safe_box = safe.getbbox()
    if group_box is None or inner_box is None or safe_box is None:
        raise ValueError("无法计算字组或内框范围")
    group_width = group_box[2] - group_box[0]
    group_height = group_box[3] - group_box[1]
    safe_width = safe_box[2] - safe_box[0]
    safe_height = safe_box[3] - safe_box[1]
    group_fit_scale = min(
        1.0,
        safe_width * 0.94 / max(1, group_width),
        safe_height * 0.94 / max(1, group_height),
    )
    if group_fit_scale < 0.999:
        fitted_width = max(1, round(group_width * group_fit_scale))
        fitted_height = max(1, round(group_height * group_fit_scale))
        left = round((safe_box[0] + safe_box[2] - fitted_width) / 2)
        top = round((safe_box[1] + safe_box[3] - fitted_height) / 2)
        fitted_group: list[Image.Image] = []
        for mask in expanded:
            crop = mask.crop(group_box).resize(
                (fitted_width, fitted_height),
                Image.Resampling.LANCZOS,
            )
            canvas = Image.new("L", (width, height), 0)
            canvas.paste(crop, (left, top))
            fitted_group.append(canvas)
        expanded = fitted_group
        group_box = combine_masks(expanded, (width, height)).getbbox()
        if group_box is None:
            raise ValueError("安全区适配后字组为空")
        paste_x = 0
    else:
        paste_x = round(
            ((inner_box[0] + inner_box[2]) - (group_box[0] + group_box[2])) / 2
        )
    placed: list[Image.Image] = []
    clipped_pixels = 0
    pre_safe_pixels = 0
    for mask in expanded:
        canvas = Image.new("L", (width, height), 0)
        canvas.paste(mask, (paste_x, 0))
        clipped = ImageChops.subtract(canvas, safe)
        clipped_pixels += int(np.count_nonzero(np.asarray(clipped) >= 64))
        pre_safe_pixels += int(np.count_nonzero(np.asarray(canvas) >= 64))
        placed.append(ImageChops.multiply(canvas, safe))

    contact_expanded = [
        ImageChops.multiply(mask.filter(ImageFilter.MaxFilter(3)), safe)
        for mask in placed
    ]
    contact_expanded_metrics = v5.contact_metrics(contact_expanded, outline)
    if contact_expanded_metrics["max_adjacent_overlap_ratio"] <= 0.02:
        placed = contact_expanded

    return {
        "placed": placed,
        "stroke_width": stroke_width,
        "seam_target": seam_target,
        "width": width,
        "height": height,
        "fill": fill,
        "inner": inner,
        "inner_box": inner_box,
        "outline": outline,
        "safe": safe,
        "clipped_pixels": clipped_pixels,
        "pre_safe_pixels": pre_safe_pixels,
        "group_fit_scale": round(group_fit_scale, 6),
    }

def actual_size_effective_aspects(
    masks: list[Image.Image],
    actual_size: int,
) -> list[float]:
    """Measure central horizontal ink mass after actual-size rasterization."""
    width, height = masks[0].size
    scale = actual_size / max(width, height)
    small_size = (
        max(1, round(width * scale)),
        max(1, round(height * scale)),
    )
    aspects: list[float] = []
    for mask in masks:
        small = np.asarray(
            mask.resize(small_size, Image.Resampling.LANCZOS),
            dtype=np.float64,
        )
        projection = small.sum(axis=0)
        if projection.sum() <= 0:
            raise ValueError("实际尺寸字形为空")
        cdf = np.cumsum(projection) / projection.sum()
        q10 = int(np.searchsorted(cdf, 0.10))
        q90 = int(np.searchsorted(cdf, 0.90))
        visible = small >= 32
        ys, _ = np.nonzero(visible)
        if ys.size == 0:
            raise ValueError("实际尺寸字形不可见")
        glyph_height = int(ys.max() - ys.min() + 1)
        mass_width = q90 - q10 + 1
        aspects.append(round(mass_width / max(1, glyph_height), 5))
    return aspects

def balance_factors_from_aspects(
    text: str,
    factors: list[float],
    aspects: list[float],
    deficit_trigger: float = 0.95,
    maximum_secondary: float = 1.15,
) -> tuple[list[float], dict[str, Any]]:
    """Balance small-size visual width without character-name exceptions."""
    median_aspect = float(np.median(np.asarray(aspects, dtype=np.float64)))
    balanced: list[float] = []
    secondary_factors: list[float] = []
    reasons: list[str] = []
    for char, factor, aspect in zip(text, factors, aspects):
        secondary = 1.0
        reason = "within_group_balance"
        if char in v5.SINGLE_STROKE_GLYPHS:
            reason = "single_stroke_protected"
        elif factor >= 1.50:
            reason = "primary_factor_at_review_limit"
        elif aspect < median_aspect * deficit_trigger:
            secondary = min(maximum_secondary, median_aspect / max(0.01, aspect))
            reason = "effective_mass_aspect_below_group_median"
        balanced.append(round(min(1.60, factor * secondary), 5))
        secondary_factors.append(round(secondary, 5))
        reasons.append(reason)
    return balanced, {
        "actual_size_effective_aspects": aspects,
        "group_median_effective_aspect": round(median_aspect, 5),
        "deficit_trigger_ratio": deficit_trigger,
        "maximum_secondary_factor": maximum_secondary,
        "secondary_factors": secondary_factors,
        "reasons": reasons,
        "applied": any(value > 1.0 for value in secondary_factors),
    }

def actual_size_balance_factors(
    text: str,
    base_masks: list[Image.Image],
    factors: list[float],
    frame_ratio: float,
    actual_size: int,
) -> tuple[list[float], dict[str, Any]]:
    layout = layout_candidate_masks(base_masks, factors, frame_ratio)
    aspects = actual_size_effective_aspects(layout["placed"], actual_size)
    balanced, record = balance_factors_from_aspects(text, factors, aspects)
    record["actual_size_px"] = actual_size
    return balanced, record

def _dilate_inside_bbox(mask: Image.Image, blend: float) -> Image.Image:
    """Add edge weight without changing the glyph's occupied rectangle."""
    bbox = mask.getbbox()
    if bbox is None:
        raise ValueError("空字形遮罩")
    clip = Image.new("L", mask.size, 0)
    ImageDraw.Draw(clip).rectangle(
        (bbox[0], bbox[1], bbox[2] - 1, bbox[3] - 1),
        fill=255,
    )
    dilated = ImageChops.multiply(
        mask.filter(ImageFilter.MaxFilter(3)),
        clip,
    )
    return Image.blend(mask, dilated, blend)

def balance_stroke_weights(
    masks: list[Image.Image],
    thin_trigger: float = 1.08,
    thicken_trigger: float = 0.90,
    thin_two_pixel_blend: float = 0.65,
    thicken_one_pixel_blend: float = 0.30,
) -> tuple[list[Image.Image], dict[str, Any]]:
    """Balance stroke weight from mask geometry, never character identity.

    The thresholds are deliberately asymmetric: a clearly heavy glyph is
    reduced, while a thin glyph is only given sub-pixel edge weight inside its
    existing bbox. This avoids widening the glyph or changing the row seam.
    """
    widths = [v5.organic.estimate_stroke_width(mask) for mask in masks]
    median_width = float(np.median(np.asarray(widths, dtype=np.float64)))
    balanced: list[Image.Image] = []
    reasons: list[str] = []
    ratios: list[float] = []
    for mask, width in zip(masks, widths):
        ratio = width / max(0.01, median_width)
        ratios.append(round(ratio, 5))
        if ratio > thin_trigger:
            one_pixel = mask.filter(ImageFilter.MinFilter(3))
            two_pixels = mask.filter(ImageFilter.MinFilter(5))
            balanced.append(
                Image.blend(one_pixel, two_pixels, thin_two_pixel_blend)
            )
            reasons.append("stroke_above_group_median")
        elif ratio < thicken_trigger:
            balanced.append(
                _dilate_inside_bbox(mask, thicken_one_pixel_blend)
            )
            reasons.append("stroke_below_group_median")
        else:
            balanced.append(mask)
            reasons.append("within_group_stroke_balance")
    return balanced, {
        "stroke_widths_px": [round(value, 5) for value in widths],
        "group_median_stroke_width_px": round(median_width, 5),
        "ratios_to_group_median": ratios,
        "thin_trigger_ratio": thin_trigger,
        "thicken_trigger_ratio": thicken_trigger,
        "thin_two_pixel_blend": thin_two_pixel_blend,
        "thicken_one_pixel_blend": thicken_one_pixel_blend,
        "reasons": reasons,
        "applied": any(reason != "within_group_stroke_balance" for reason in reasons),
        "no_character_name_special_cases": True,
        "thickening_preserves_original_bbox": True,
    }

def render_candidate(
    text: str,
    base_masks: list[Image.Image],
    factors: list[float],
    font_path: Path,
    color: dict[str, Any],
    frame_ratio: float,
    seed: int,
    actual_size: int,
) -> tuple[Image.Image, dict[str, Any]]:
    layout = layout_candidate_masks(base_masks, factors, frame_ratio)
    placed, stroke_balance = balance_stroke_weights(layout["placed"])
    structure_reports = [
        typography.structure_preservation_report(
            before,
            after,
            actual_size=actual_size,
        )
        for before, after in zip(layout["placed"], placed)
    ]
    width, height = layout["width"], layout["height"]
    fill = layout["fill"]
    inner_box = layout["inner_box"]
    outline = layout["outline"]
    safe = layout["safe"]

    glyphs = combine_masks(placed, (width, height))
    layout_seed = v5.base.stable_layout_seed(text, font_path) ^ 0x71B93D
    rough_strength = (
        0.42 if font_path.name == "JFZSKSealScript_V3.5.ttf" else 0.72
    )
    glyphs = v5.organic.roughen_glyph_edges(
        glyphs,
        safe,
        layout_seed,
        rough_strength,
    )
    glyphs = ImageChops.multiply(glyphs, fill)
    alpha = ImageChops.lighter(outline, glyphs)
    rng = random.Random(seed)
    seal = v5.organic.apply_ink_texture(alpha, color, "yang", rng)
    seal = seal.rotate(
        rng.uniform(-0.38, 0.38),
        Image.Resampling.BICUBIC,
        expand=True,
    )

    final_box = combine_masks(placed, (width, height)).getbbox()
    if final_box is None:
        raise ValueError("最终字组为空")
    contact = v5.contact_metrics(placed, outline)
    metrics = {
        "frame_size_px": [width, height],
        "frame_ratio": round(width / height, 5),
        "stroke_width_px": layout["stroke_width"],
        "target_seam_px": layout["seam_target"],
        "actual_seam_gaps_px": row_seam_gaps(placed),
        "inner_side_gaps_px": [
            final_box[0] - inner_box[0],
            inner_box[2] - final_box[2],
        ],
        "clipped_pixels_before_safe_mask": layout["clipped_pixels"],
        "clipped_ratio_before_safe_mask": round(
            layout["clipped_pixels"] / max(1, layout["pre_safe_pixels"]),
            6,
        ),
        "group_fit_scale": layout["group_fit_scale"],
        "contact_metrics": contact,
        "stroke_weight_balance": stroke_balance,
        "structure_preservation": {
            "passed": all(report["passed"] for report in structure_reports),
            "glyphs": structure_reports,
        },
    }
    return seal, metrics
