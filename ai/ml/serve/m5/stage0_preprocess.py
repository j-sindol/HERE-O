"""Stage 0 floorplan normalization for geometry polygonization.

The geometry splitter is highly sensitive to noisy drawings. This module keeps
the image coordinate system unchanged, but creates a cleaner structural-wall
image where thin annotation/furniture strokes are removed.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw


@dataclass(frozen=True)
class FloorplanPreprocessConfig:
    dark_threshold: int = 190
    min_structural_radius_px: float = 1.15
    restore_dilate_px: int = 5
    structural_close_px: int = 5
    min_component_area_px: int = 30
    symbol_max_area_px: int = 1000
    symbol_max_bbox_px: int = 52
    thin_noise_max_length_px: int = 120
    wall_only_output: bool = True
    wall_line_length_px: int = 70
    wall_long_line_keep_side_px: int = 180
    wall_keep_component_area_px: int = 3500
    wall_keep_component_side_px: int = 120
    wall_keep_component_aspect: float = 3.0
    wall_keep_component_max_short_side_px: int = 48
    wall_keep_boundary_margin_px: int = 8
    core_close_px: int = 31
    core_dilate_px: int = 9
    core_margin_px: int = 12
    core_min_width_ratio: float = 0.25
    core_min_height_ratio: float = 0.18


DEFAULT_CONFIG = FloorplanPreprocessConfig()


def _read_rgb(image_path: Path) -> np.ndarray:
    return np.array(Image.open(image_path).convert("RGB"))


def _odd(size: int) -> int:
    size = max(1, int(size))
    return size if size % 2 == 1 else size + 1


def _remove_small_components(mask: np.ndarray, min_area: int) -> np.ndarray:
    if min_area <= 1:
        return mask

    n_labels, labels, stats, _ = cv2.connectedComponentsWithStats(
        mask.astype(np.uint8),
        connectivity=8,
    )
    out = np.zeros_like(mask, dtype=np.uint8)
    for idx in range(1, n_labels):
        area = int(stats[idx, cv2.CC_STAT_AREA])
        if area >= min_area:
            out[labels == idx] = 1
    return out


def _remove_symbol_like_components(
    mask: np.ndarray,
    cfg: FloorplanPreprocessConfig,
) -> np.ndarray:
    """Drop compact symbols/text while keeping long wall and partition strokes."""
    n_labels, labels, stats, _ = cv2.connectedComponentsWithStats(
        mask.astype(np.uint8),
        connectivity=8,
    )
    out = mask.copy().astype(np.uint8)
    for idx in range(1, n_labels):
        x, y, w, h, area = [int(v) for v in stats[idx]]
        compact_bbox = w <= cfg.symbol_max_bbox_px and h <= cfg.symbol_max_bbox_px
        compact_area = area <= cfg.symbol_max_area_px
        if compact_bbox and compact_area:
            out[labels == idx] = 0
            continue

        # Narrow short marks are usually furniture ticks, arrows, or text fragments.
        short_side = min(w, h)
        long_side = max(w, h)
        if short_side <= 2 and long_side <= cfg.thin_noise_max_length_px and compact_area:
            out[labels == idx] = 0

        # Keep variables used by debuggers from being optimized away in tracebacks.
        _ = x, y
    return out


def _touches_core_boundary(
    x: int,
    y: int,
    w: int,
    h: int,
    core_bbox: list[int] | None,
    cfg: FloorplanPreprocessConfig,
) -> bool:
    if core_bbox is None:
        return False
    x1, y1, x2, y2 = core_bbox
    margin = int(cfg.wall_keep_boundary_margin_px)
    return (
        x <= x1 + margin
        or y <= y1 + margin
        or x + w >= x2 - margin
        or y + h >= y2 - margin
    )


def _is_wall_like_interior_component(
    w: int,
    h: int,
    area: int,
    *,
    min_long_side: int,
    cfg: FloorplanPreprocessConfig,
) -> bool:
    short_side = max(1, min(w, h))
    long_side = max(w, h)
    aspect = long_side / short_side
    line_like = (
        long_side >= min_long_side
        and short_side <= cfg.wall_keep_component_max_short_side_px
        and aspect >= cfg.wall_keep_component_aspect
    )
    large_line_like = (
        area >= cfg.wall_keep_component_area_px
        and short_side <= cfg.wall_keep_component_max_short_side_px
        and aspect >= cfg.wall_keep_component_aspect
    )
    return line_like or large_line_like


def _filter_long_line_components(
    long_lines: np.ndarray,
    core_bbox: list[int] | None,
    cfg: FloorplanPreprocessConfig,
) -> np.ndarray:
    n_labels, labels, stats, _ = cv2.connectedComponentsWithStats(
        long_lines.astype(np.uint8),
        connectivity=8,
    )
    out = np.zeros_like(long_lines, dtype=np.uint8)
    for idx in range(1, n_labels):
        x, y, w, h, area = [int(v) for v in stats[idx]]
        if _touches_core_boundary(x, y, w, h, core_bbox, cfg):
            out[labels == idx] = 1
            continue
        if _is_wall_like_interior_component(
            w,
            h,
            area,
            min_long_side=cfg.wall_long_line_keep_side_px,
            cfg=cfg,
        ):
            out[labels == idx] = 1
    return out


def _long_wall_mask(
    dark: np.ndarray,
    structural: np.ndarray,
    core_bbox: list[int] | None,
    cfg: FloorplanPreprocessConfig,
) -> np.ndarray:
    line_len = max(3, int(cfg.wall_line_length_px))
    h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (line_len, 1))
    v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, line_len))
    horizontal = cv2.morphologyEx(dark, cv2.MORPH_OPEN, h_kernel)
    vertical = cv2.morphologyEx(dark, cv2.MORPH_OPEN, v_kernel)
    long_lines = np.maximum(horizontal, vertical)
    long_lines = _filter_long_line_components(long_lines, core_bbox, cfg)

    thick_keep = np.zeros_like(dark, dtype=np.uint8)
    shape_keep = np.zeros_like(dark, dtype=np.uint8)
    n_labels, labels, stats, _ = cv2.connectedComponentsWithStats(
        dark.astype(np.uint8),
        connectivity=8,
    )
    for idx in range(1, n_labels):
        x, y, w, h, area = [int(v) for v in stats[idx]]
        touches_core_boundary = _touches_core_boundary(x, y, w, h, core_bbox, cfg)
        wall_like = _is_wall_like_interior_component(
            w,
            h,
            area,
            min_long_side=cfg.wall_keep_component_side_px * 2,
            cfg=cfg,
        )
        if touches_core_boundary or wall_like:
            shape_keep[labels == idx] = 1

    n_labels, labels, stats, _ = cv2.connectedComponentsWithStats(
        structural.astype(np.uint8),
        connectivity=8,
    )
    for idx in range(1, n_labels):
        x, y, w, h, area = [int(v) for v in stats[idx]]
        touches_core_boundary = _touches_core_boundary(x, y, w, h, core_bbox, cfg)
        wall_like = _is_wall_like_interior_component(
            w,
            h,
            area,
            min_long_side=cfg.wall_keep_component_side_px,
            cfg=cfg,
        )
        if touches_core_boundary or wall_like:
            thick_keep[labels == idx] = 1

    wall = np.maximum(np.maximum(long_lines, thick_keep), shape_keep)
    close_k = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    wall = cv2.morphologyEx(wall.astype(np.uint8), cv2.MORPH_CLOSE, close_k)
    return wall.astype(np.uint8)


def _core_bbox_from_structural(
    structural_mask: np.ndarray,
    cfg: FloorplanPreprocessConfig,
) -> list[int] | None:
    h, w = structural_mask.shape[:2]
    close_k = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (_odd(cfg.core_close_px), _odd(cfg.core_close_px)),
    )
    seed = cv2.morphologyEx(structural_mask.astype(np.uint8), cv2.MORPH_CLOSE, close_k)
    dilate_k = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (_odd(cfg.core_dilate_px), _odd(cfg.core_dilate_px)),
    )
    seed = cv2.dilate(seed, dilate_k, iterations=1)

    contours, _ = cv2.findContours(seed * 255, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    min_w = w * cfg.core_min_width_ratio
    min_h = h * cfg.core_min_height_ratio
    best = None
    best_score = 0.0
    for contour in contours:
        x, y, bw, bh = cv2.boundingRect(contour)
        area = cv2.contourArea(contour)
        if bw < min_w or bh < min_h:
            continue
        score = area * (bw / max(1, w)) * (bh / max(1, h))
        if score > best_score:
            best_score = score
            best = [x, y, x + bw - 1, y + bh - 1]

    if best is None:
        return None

    margin = int(cfg.core_margin_px)
    return [
        max(0, best[0] - margin),
        max(0, best[1] - margin),
        min(w - 1, best[2] + margin),
        min(h - 1, best[3] + margin),
    ]


def _structural_mask(
    image_rgb: np.ndarray,
    cfg: FloorplanPreprocessConfig,
) -> tuple[np.ndarray, np.ndarray, list[int] | None]:
    gray = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2GRAY)
    dark = (gray < cfg.dark_threshold).astype(np.uint8)

    # 1px furniture, text, leader lines, and dimension lines usually disappear
    # under distance filtering. Thick walls leave a seed that can be restored.
    dist = cv2.distanceTransform(dark, cv2.DIST_L2, 3)
    seed = (dist >= float(cfg.min_structural_radius_px)).astype(np.uint8)

    restore_k = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (_odd(cfg.restore_dilate_px), _odd(cfg.restore_dilate_px)),
    )
    structural = cv2.dilate(seed, restore_k, iterations=1)
    structural = ((structural > 0) & (dark > 0)).astype(np.uint8)

    close_k = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (_odd(cfg.structural_close_px), _odd(cfg.structural_close_px)),
    )
    structural = cv2.morphologyEx(structural, cv2.MORPH_CLOSE, close_k)
    structural = _remove_small_components(structural, cfg.min_component_area_px)

    core_bbox = _core_bbox_from_structural(structural, cfg)
    line_core_bbox = _core_bbox_from_long_lines(dark, cfg)
    sparse_structural_seed = structural.sum() < max(1, dark.sum()) * 0.10
    top_edge_core = core_bbox is not None and core_bbox[1] <= cfg.core_margin_px
    if (
        core_bbox is None
        or sparse_structural_seed
        or (top_edge_core and line_core_bbox is not None and line_core_bbox[1] > core_bbox[1])
    ):
        core_bbox = line_core_bbox or core_bbox
    clean_dark = dark.copy()
    if core_bbox is not None:
        x1, y1, x2, y2 = core_bbox
        core = np.zeros_like(structural, dtype=np.uint8)
        core[y1 : y2 + 1, x1 : x2 + 1] = 1
        structural = (structural & core).astype(np.uint8)
        clean_dark = (clean_dark & core).astype(np.uint8)

    clean_dark = np.maximum(clean_dark, structural).astype(np.uint8)
    clean_dark = _remove_symbol_like_components(clean_dark, cfg)
    if cfg.wall_only_output:
        clean_dark = _long_wall_mask(clean_dark, structural, core_bbox, cfg)

    return dark, clean_dark, core_bbox


def _core_bbox_from_long_lines(
    dark: np.ndarray,
    cfg: FloorplanPreprocessConfig,
) -> list[int] | None:
    line_len = max(3, int(cfg.wall_line_length_px))
    h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (line_len, 1))
    v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, line_len))
    horizontal = cv2.morphologyEx(dark, cv2.MORPH_OPEN, h_kernel)
    vertical = cv2.morphologyEx(dark, cv2.MORPH_OPEN, v_kernel)
    return _core_bbox_from_structural(np.maximum(horizontal, vertical), cfg)


def preprocess_floorplan_image(
    image_path: Path,
    out_path: Path,
    cfg: FloorplanPreprocessConfig = DEFAULT_CONFIG,
    debug_dir: Path | None = None,
) -> dict:
    """Create a normalized wall-only image with the same size as the source."""
    image_rgb = _read_rgb(image_path)
    h, w = image_rgb.shape[:2]
    dark, structural, core_bbox = _structural_mask(image_rgb, cfg)

    normalized = np.full_like(image_rgb, 255)
    normalized[structural > 0] = [0, 0, 0]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(normalized).save(out_path)

    removed = ((dark > 0) & (structural == 0)).astype(np.uint8)
    result = {
        "stage": "stage0_structural_preprocess",
        "source_image": str(image_path),
        "normalized_image": str(out_path),
        "image_size": [w, h],
        "config": asdict(cfg),
        "core_bbox": core_bbox,
        "dark_pixels": int(dark.sum()),
        "structural_pixels": int(structural.sum()),
        "removed_dark_pixels": int(removed.sum()),
    }

    if debug_dir is not None:
        save_preprocess_debug(debug_dir, image_rgb, dark, structural, removed, core_bbox, result)

    return result


def save_preprocess_debug(
    debug_dir: Path,
    image_rgb: np.ndarray,
    dark: np.ndarray,
    structural: np.ndarray,
    removed: np.ndarray,
    core_bbox: list[int] | None,
    metadata: dict,
) -> None:
    debug_dir.mkdir(parents=True, exist_ok=True)

    original = Image.fromarray(image_rgb)
    if core_bbox is not None:
        original = original.copy()
        draw = ImageDraw.Draw(original)
        draw.rectangle(core_bbox, outline=(255, 0, 0), width=3)
    original.save(debug_dir / "01_original_core_bbox.png")

    Image.fromarray((dark * 255).astype(np.uint8)).save(debug_dir / "02_dark_mask.png")
    Image.fromarray((structural * 255).astype(np.uint8)).save(
        debug_dir / "03_structural_mask.png"
    )
    Image.fromarray((removed * 255).astype(np.uint8)).save(
        debug_dir / "04_removed_dark_pixels.png"
    )

    normalized = np.full_like(image_rgb, 255)
    normalized[structural > 0] = [0, 0, 0]
    Image.fromarray(normalized).save(debug_dir / "05_normalized_structural.png")

    (debug_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
