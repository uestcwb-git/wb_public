"""Extracted rendering helpers from the existing seal project; no machine paths."""

from __future__ import annotations

from typing import Any

import numpy as np

from PIL import Image

def to_binary(mask: Image.Image | np.ndarray, threshold: int = 96) -> np.ndarray:
    """转换为前景255、背景0的 uint8 二值图。"""
    values = np.asarray(mask)
    return np.where(values >= threshold, 255, 0).astype(np.uint8)

def _morph_rect(
    mask: np.ndarray,
    kernel_size: tuple[int, int],
    operation: str,
) -> np.ndarray:
    """仅依赖 numpy 的矩形形态学，kernel_size 使用 (宽, 高)。"""
    foreground = to_binary(mask, 128) > 0
    kernel_w, kernel_h = kernel_size
    kernel_w = max(1, int(kernel_w) | 1)
    kernel_h = max(1, int(kernel_h) | 1)
    pad_x, pad_y = kernel_w // 2, kernel_h // 2
    constant = operation == "erode"
    padded = np.pad(
        foreground,
        ((pad_y, pad_y), (pad_x, pad_x)),
        mode="constant",
        constant_values=constant,
    )
    windows = np.lib.stride_tricks.sliding_window_view(
        padded,
        (kernel_h, kernel_w),
    )
    if operation == "dilate":
        result = windows.max(axis=(-2, -1))
    elif operation == "erode":
        result = windows.min(axis=(-2, -1))
    else:
        raise ValueError(f"未知形态学操作：{operation}")
    return np.where(result, 255, 0).astype(np.uint8)

def _close3(mask: np.ndarray) -> np.ndarray:
    return _morph_rect(_morph_rect(mask, (3, 3), "dilate"), (3, 3), "erode")

def _connected_components(binary: np.ndarray) -> list[np.ndarray]:
    """返回 8 邻域连通部件的扁平像素索引；QA 前已紧裁，规模较小。"""
    foreground = to_binary(binary, 128) > 0
    height, width = foreground.shape
    visited = np.zeros_like(foreground, dtype=bool)
    components: list[np.ndarray] = []
    for y, x in np.argwhere(foreground):
        if visited[y, x]:
            continue
        visited[y, x] = True
        stack = [(int(y), int(x))]
        pixels: list[int] = []
        while stack:
            cy, cx = stack.pop()
            pixels.append(cy * width + cx)
            for ny in range(max(0, cy - 1), min(height, cy + 2)):
                for nx in range(max(0, cx - 1), min(width, cx + 2)):
                    if foreground[ny, nx] and not visited[ny, nx]:
                        visited[ny, nx] = True
                        stack.append((ny, nx))
        components.append(np.asarray(pixels, dtype=np.int64))
    return components

def measure_stroke_width(mask: Image.Image | np.ndarray) -> float:
    """在测量骨架上采样距离变换，返回中位完整笔画宽度。"""
    binary = to_binary(mask, 128)
    if not np.any(binary):
        return 0.0
    # 逐层腐蚀得到离背景的 Chebyshev 距离；只在局部厚度峰值采样。
    distance = np.zeros(binary.shape, dtype=np.uint16)
    current = binary.copy()
    for level in range(1, max(binary.shape) + 1):
        active = current > 0
        if not np.any(active):
            break
        distance[active] = level
        current = _morph_rect(current, (3, 3), "erode")
    padded = np.pad(distance, 1, mode="constant")
    windows = np.lib.stride_tricks.sliding_window_view(padded, (3, 3))
    local_max = windows.max(axis=(-2, -1))
    samples = distance[(distance > 0) & (distance >= local_max)]
    return float(np.median(samples) * 2.0) if samples.size else 0.0

def _resize_binary_for_qa(mask: np.ndarray, longest_side: int | None) -> np.ndarray:
    """把 mask 缩到实际使用尺寸；保持整张画布比例而非重新紧裁。"""
    binary = to_binary(mask, 128)
    if longest_side is None or max(binary.shape) <= longest_side:
        return binary
    scale = longest_side / max(binary.shape)
    width = max(1, round(binary.shape[1] * scale))
    height = max(1, round(binary.shape[0] * scale))
    resized = Image.fromarray(binary).resize((width, height), Image.Resampling.LANCZOS)
    return to_binary(resized, 64)

def _mass_span(binary: np.ndarray, axis: int) -> int:
    """返回 5%～95% 前景墨量覆盖宽度，忽略孤立抗锯齿尾巴。"""
    projection = (binary > 0).sum(axis=axis).astype(np.float64)
    total = float(projection.sum())
    if total <= 0:
        return 0
    cdf = np.cumsum(projection) / total
    low = int(np.searchsorted(cdf, 0.05))
    high = int(np.searchsorted(cdf, 0.95))
    return max(1, high - low + 1)

def _significant_components(binary: np.ndarray) -> tuple[int, list[int]]:
    """统计排除微小毛刺后的连通部件。"""
    areas = [int(component.size) for component in _connected_components(binary)]
    if not areas:
        return 0, []
    threshold = max(2, round(sum(areas) * 0.008))
    significant = [area for area in areas if area >= threshold]
    return len(significant), significant

def _minimum_component_survival(before: np.ndarray, after: np.ndarray) -> float:
    """测量原字每个显著部件在处理后是否仍有邻近墨迹。"""
    total = int(np.count_nonzero(before))
    area_threshold = max(2, round(total * 0.008))
    tolerant_after = _morph_rect(after, (3, 3), "dilate").ravel() > 0
    survivals: list[float] = []
    for component in _connected_components(before):
        area = int(component.size)
        if area < area_threshold:
            continue
        survivals.append(float(np.mean(tolerant_after[component])))
    return min(survivals) if survivals else 0.0

def _structure_level_metrics(
    before: np.ndarray,
    after: np.ndarray,
    *,
    level: str,
) -> dict[str, Any]:
    union = (before > 0) | (after > 0)
    ys, xs = np.nonzero(union)
    if ys.size:
        top = max(0, int(ys.min()) - 2)
        bottom = min(before.shape[0], int(ys.max()) + 3)
        left = max(0, int(xs.min()) - 2)
        right = min(before.shape[1], int(xs.max()) + 3)
        before = before[top:bottom, left:right]
        after = after[top:bottom, left:right]
    before_pixels = int(np.count_nonzero(before))
    after_pixels = int(np.count_nonzero(after))
    before_components, _ = _significant_components(before)
    after_components, _ = _significant_components(after)
    before_x = _mass_span(before, axis=0)
    after_x = _mass_span(after, axis=0)
    before_y = _mass_span(before, axis=1)
    after_y = _mass_span(after, axis=1)
    return {
        "level": level,
        "before_pixels": before_pixels,
        "after_pixels": after_pixels,
        "ink_ratio": round(after_pixels / max(1, before_pixels), 4),
        "horizontal_mass_span_before": before_x,
        "horizontal_mass_span_after": after_x,
        "horizontal_span_ratio": round(after_x / max(1, before_x), 4),
        "vertical_mass_span_before": before_y,
        "vertical_mass_span_after": after_y,
        "vertical_span_ratio": round(after_y / max(1, before_y), 4),
        "significant_components_before": before_components,
        "significant_components_after": after_components,
        "minimum_component_survival": round(
            _minimum_component_survival(before, after), 4
        ),
    }

def structure_preservation_report(
    before: Image.Image | np.ndarray,
    after: Image.Image | np.ndarray,
    *,
    actual_size: int = 64,
    min_span_ratio: float = 0.68,
    min_component_survival: float = 0.42,
) -> dict[str, Any]:
    """检查几何处理是否造成主体坍塌、部件消失或异常断裂。

    这项 QA 只比较 mask 几何，不读取字符名称。原尺寸用于发现局部笔画
    被算法删除，actual-size 用于发现缩小后只剩一竖或一团的情况。
    """
    before_binary = to_binary(before, 128)
    after_binary = to_binary(after, 128)
    if before_binary.shape != after_binary.shape:
        raise ValueError("结构 QA 要求处理前后 mask 画布尺寸一致")

    levels = [
        _structure_level_metrics(before_binary, after_binary, level="native"),
        _structure_level_metrics(
            _resize_binary_for_qa(before_binary, actual_size),
            _resize_binary_for_qa(after_binary, actual_size),
            level="actual_size",
        ),
    ]
    failures: list[str] = []
    for metrics in levels:
        level = str(metrics["level"])
        if int(metrics["after_pixels"]) == 0:
            failures.append(f"{level}:empty_after_processing")
            continue
        if float(metrics["ink_ratio"]) < 0.45:
            failures.append(f"{level}:ink_area_collapse")
        if float(metrics["horizontal_span_ratio"]) < min_span_ratio:
            failures.append(f"{level}:horizontal_structure_collapse")
        if float(metrics["vertical_span_ratio"]) < min_span_ratio:
            failures.append(f"{level}:vertical_structure_collapse")
        if float(metrics["minimum_component_survival"]) < min_component_survival:
            failures.append(f"{level}:significant_component_lost")
        before_components = int(metrics["significant_components_before"])
        after_components = int(metrics["significant_components_after"])
        allowed_growth = max(1, round(before_components * 0.50))
        if after_components > before_components + allowed_growth:
            failures.append(f"{level}:unexpected_component_fragmentation")

    return {
        "passed": not failures,
        "failures": failures,
        "thresholds": {
            "actual_size": actual_size,
            "min_span_ratio": min_span_ratio,
            "min_component_survival": min_component_survival,
            "min_ink_ratio": 0.45,
        },
        "levels": levels,
        "geometry_only": True,
    }

def adjust_to_stroke_weight(
    mask: np.ndarray,
    target_weight: float,
    *,
    current_weight: float | None = None,
    max_radius: int = 3,
) -> tuple[np.ndarray, int]:
    """使用有限等向膨胀/腐蚀，把字形收敛到共同目标字重。"""
    current = measure_stroke_width(mask) if current_weight is None else current_weight
    radius = int(round((target_weight - current) / 2.0))
    radius = max(-max_radius, min(max_radius, radius))
    if radius:
        r = abs(radius)
        mask = _morph_rect(
            mask,
            (r * 2 + 1, r * 2 + 1),
            "dilate" if radius > 0 else "erode",
        )
    mask = _close3(mask)
    return mask, radius
