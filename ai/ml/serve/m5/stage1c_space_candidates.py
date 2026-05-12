"""M5 geometry-first space candidate extraction.

This stage does not use pth semantic classes or VLM labels. It derives
room-like space polygons from drawing geometry: building footprint,
wall/partition lines, and connected free-space components.
"""
from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ml.serve.polygon_utils import (
    contour_to_orthogonal_polygon,
    remove_collinear_points,
    remove_consecutive_duplicates,
)

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class SpaceCandidateConfig:
    line_threshold: int = 180
    min_line_length_px: int = 60
    wall_dilate_px: int = 5
    wall_close_px: int = 9
    line_bridge_px: int = 30
    filter_detached_wall_components: bool = True
    detached_wall_min_long_side_ratio: float = 0.12
    use_footprint_mask: bool = True
    footprint_threshold: int = 200
    footprint_close_px: int = 15
    footprint_dilate_px: int = 5
    footprint_boundary_px: int = 7
    footprint_min_width_ratio: float = 0.35
    footprint_min_height_ratio: float = 0.35
    augment_footprint_with_row_spans: bool = True
    clip_annotation_callouts: bool = True
    remove_annotation_leaders: bool = True
    annotation_leader_max_width_px: int = 3
    annotation_leader_min_length_px: int = 90
    annotation_leader_bottom_band_ratio: float = 0.22
    add_top_facade_barrier: bool = True
    clip_top_facade_exterior: bool = True
    top_facade_barrier_max_y_ratio: float = 0.42
    top_facade_barrier_min_width_ratio: float = 0.16
    top_facade_barrier_max_height_ratio: float = 0.16
    suppress_top_facade_band_spaces: bool = True
    top_facade_band_max_y_ratio: float = 0.32
    top_facade_band_max_height_ratio: float = 0.16
    top_facade_band_min_width_ratio: float = 0.12
    top_facade_band_min_aspect: float = 3.0
    core_wall_erode_px: int = 2
    core_wall_close_px: int = 9
    close_door_gaps: bool = True
    door_gap_min_px: int = 10
    door_gap_max_px: int = 90
    door_gap_support_px: int = 18
    door_gap_min_support_ratio: float = 0.35
    door_gap_patch_thickness_px: int = 3
    max_door_gap_candidates: int = 300
    split_spaces_on_endpoint_gaps: bool = True
    merge_corridor_fragments: bool = True
    corridor_max_height_ratio: float = 0.18
    corridor_seed_min_aspect: float = 3.0
    corridor_member_min_width_ratio: float = 0.08
    corridor_member_min_aspect: float = 2.0
    corridor_member_min_y_overlap: float = 0.45
    corridor_merge_gap_px: int = 60
    corridor_min_width_ratio: float = 0.25
    corridor_mask_close_px: int = 36
    grid: int = 4
    approx_epsilon_ratio: float = 0.004
    min_area_ratio: float = 0.003
    small_space_min_area_ratio: float = 0.0015
    small_space_min_bbox_side_px: int = 40
    small_space_wall_probe_px: int = 6
    small_space_min_wall_sides: int = 4
    small_space_side_support_ratio: float = 0.45
    suppress_furniture_enclosed_spaces: bool = True
    furniture_enclosed_max_area_ratio: float = 0.008
    furniture_enclosed_parent_min_area_ratio: float = 0.025
    furniture_enclosed_parent_area_multiple: float = 5.0
    furniture_enclosed_max_center_y_ratio: float = 0.68
    furniture_enclosed_containment_margin_px: int = 8
    max_area_ratio: float = 0.70
    min_bbox_side_px: int = 20
    border_px: int = 3


DEFAULT_CONFIG = SpaceCandidateConfig()


def _read_rgb(image_path: Path) -> np.ndarray:
    return np.array(Image.open(image_path).convert("RGB"))


def _odd_kernel(size: int) -> int:
    size = max(1, int(size))
    return size if size % 2 == 1 else size + 1


def _detect_core_bbox(
    image_rgb: np.ndarray,
    cfg: SpaceCandidateConfig = DEFAULT_CONFIG,
) -> list[int] | None:
    """Detect the main building core bbox from thicker structural strokes."""
    H, W = image_rgb.shape[:2]
    gray = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2GRAY)
    strong = (gray < cfg.footprint_threshold).astype(np.uint8)

    if cfg.core_wall_erode_px > 1:
        k = cv2.getStructuringElement(
            cv2.MORPH_RECT,
            (cfg.core_wall_erode_px, cfg.core_wall_erode_px),
        )
        strong = cv2.erode(strong, k, iterations=1)
        strong = cv2.dilate(strong, k, iterations=1)

    close_k = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (_odd_kernel(cfg.core_wall_close_px), _odd_kernel(cfg.core_wall_close_px)),
    )
    core_seed = cv2.morphologyEx(strong, cv2.MORPH_CLOSE, close_k)

    dilate_k = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (_odd_kernel(cfg.footprint_dilate_px), _odd_kernel(cfg.footprint_dilate_px)),
    )
    core_seed = cv2.dilate(core_seed, dilate_k, iterations=1)

    contours, _ = cv2.findContours(
        core_seed * 255,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE,
    )

    min_w = W * cfg.footprint_min_width_ratio
    min_h = H * cfg.footprint_min_height_ratio
    best_bbox = None
    best_area = 0.0
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        area = cv2.contourArea(contour)
        if w < min_w or h < min_h:
            continue
        if area > best_area:
            best_area = area
            best_bbox = [x, y, x + w - 1, y + h - 1]

    return best_bbox


def build_footprint_mask(
    image_rgb: np.ndarray,
    cfg: SpaceCandidateConfig = DEFAULT_CONFIG,
) -> tuple[np.ndarray, bool]:
    """Return a filled building footprint mask and whether a contour was found."""
    H, W = image_rgb.shape[:2]
    gray = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2GRAY)
    dark = (gray < cfg.footprint_threshold).astype(np.uint8)

    close_k = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (_odd_kernel(cfg.footprint_close_px), _odd_kernel(cfg.footprint_close_px)),
    )
    footprint_seed = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, close_k)

    dilate_k = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (_odd_kernel(cfg.footprint_dilate_px), _odd_kernel(cfg.footprint_dilate_px)),
    )
    footprint_seed = cv2.dilate(footprint_seed, dilate_k, iterations=1)

    contours, _ = cv2.findContours(
        footprint_seed * 255,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE,
    )

    min_w = W * cfg.footprint_min_width_ratio
    min_h = H * cfg.footprint_min_height_ratio
    best_contour = None
    best_area = 0.0
    for contour in contours:
        _x, _y, w, h = cv2.boundingRect(contour)
        area = cv2.contourArea(contour)
        if w < min_w or h < min_h:
            continue
        if area > best_area:
            best_contour = contour
            best_area = area

    mask = np.zeros((H, W), dtype=np.uint8)
    if best_contour is None:
        mask[:, :] = 1
        return mask, False

    cv2.drawContours(mask, [best_contour], -1, 1, thickness=-1)
    if cfg.augment_footprint_with_row_spans:
        mask = np.maximum(
            mask,
            _build_row_span_footprint_mask(image_rgb, footprint_seed, cfg),
        )
    if cfg.clip_annotation_callouts:
        core_bbox = _detect_core_bbox(image_rgb, cfg)
        if core_bbox is not None:
            _x1, y1, _x2, y2 = core_bbox
            mask[: max(0, y1 - 8), :] = 0
            mask[min(H, y2 + 8) :, :] = 0
    bottom_y = _detect_dominant_floor_bottom_y(image_rgb, cfg)
    if bottom_y is not None:
        mask[min(H, bottom_y + max(3, cfg.border_px + 1)) :, :] = 0
    return mask, True


def _detect_dominant_floor_bottom_y(
    image_rgb: np.ndarray,
    cfg: SpaceCandidateConfig,
) -> int | None:
    """Find a full-width lower floor boundary and ignore title/callout boxes below it."""
    H, W = image_rgb.shape[:2]
    gray = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2GRAY)
    dark = (gray < cfg.footprint_threshold).astype(np.uint8)
    horizontal_kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (max(3, int(cfg.min_line_length_px)), 1),
    )
    horizontal = cv2.morphologyEx(dark, cv2.MORPH_OPEN, horizontal_kernel)
    row_counts = horizontal.sum(axis=1)
    min_y = int(H * 0.55)
    min_support = W * 0.55
    candidates = [
        int(y)
        for y in range(min_y, H)
        if row_counts[y] >= min_support
    ]
    if not candidates:
        return None
    return max(candidates)


def _build_row_span_footprint_mask(
    image_rgb: np.ndarray,
    footprint_seed: np.ndarray,
    cfg: SpaceCandidateConfig,
) -> np.ndarray:
    """Augment open/curved floor footprints using horizontal structural spans.

    Some CAD exports make the outer stroke a single contour that follows interior
    partitions instead of enclosing every lecture room. Filling row spans inside
    the detected core keeps those rooms in the footprint without relying on a
    fixed 8F-specific crop.
    """
    H, W = footprint_seed.shape[:2]
    core_bbox = _detect_core_bbox(image_rgb, cfg)
    if core_bbox is None:
        x1, y1, x2, y2 = 0, 0, W - 1, H - 1
    else:
        x1, y1, x2, y2 = core_bbox

    span_mask = np.zeros((H, W), dtype=np.uint8)
    x_start = max(0, x1 - 5)
    x_end = min(W, x2 + 6)
    y_start = max(0, y1 - 8)
    y_end = min(H, y2 + 9)
    min_span = max(int(W * cfg.footprint_min_width_ratio), 100)
    min_dark = max(8, int(W * 0.003))

    for y in range(y_start, y_end):
        xs = np.flatnonzero(footprint_seed[y, x_start:x_end]) + x_start
        if xs.size < min_dark:
            continue
        left = int(xs[0])
        right = int(xs[-1])
        if right - left + 1 < min_span:
            continue
        span_mask[y, left : right + 1] = 1

    if span_mask.any():
        vertical_close = cv2.getStructuringElement(
            cv2.MORPH_RECT,
            (1, max(3, _odd_kernel(cfg.footprint_close_px * 3))),
        )
        horizontal_close = cv2.getStructuringElement(
            cv2.MORPH_RECT,
            (max(3, _odd_kernel(cfg.footprint_close_px)), 1),
        )
        span_mask = cv2.morphologyEx(span_mask, cv2.MORPH_CLOSE, vertical_close)
        span_mask = cv2.morphologyEx(span_mask, cv2.MORPH_CLOSE, horizontal_close)
        span_mask[:y_start, :] = 0
        span_mask[y_end:, :] = 0

    return span_mask.astype(np.uint8)


def _remove_annotation_leaders(
    image_rgb: np.ndarray,
    cfg: SpaceCandidateConfig,
    horizontal: np.ndarray,
    vertical: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    core_bbox = _detect_core_bbox(image_rgb, cfg)
    if core_bbox is None:
        return horizontal, vertical

    _x1, y1, _x2, y2 = core_bbox
    bottom_y = _detect_dominant_floor_bottom_y(image_rgb, cfg)
    lower_leader_start_y = None
    lower_leader_end_y = None
    if bottom_y is not None:
        H = image_rgb.shape[0]
        lower_leader_start_y = bottom_y - int(H * cfg.annotation_leader_bottom_band_ratio)
        lower_leader_end_y = bottom_y - int(H * 0.04)

    vertical_out = vertical.copy()
    n_labels, labels, stats, _centroids = cv2.connectedComponentsWithStats(
        vertical,
        connectivity=8,
    )
    for idx in range(1, n_labels):
        x, y, w, h, _area = [int(v) for v in stats[idx]]
        y_end = y + h - 1
        thin = w <= cfg.annotation_leader_max_width_px
        long = h >= cfg.annotation_leader_min_length_px
        exits_core = y_end > y2 + 8 or y < y1 - 8
        crosses_bottom_annotation_band = (
            lower_leader_start_y is not None
            and lower_leader_end_y is not None
            and y <= lower_leader_start_y
            and y_end >= lower_leader_end_y
        )
        if thin and long and (exits_core or crosses_bottom_annotation_band):
            vertical_out[labels == idx] = 0

    horizontal_out = horizontal.copy()
    n_labels, labels, stats, _centroids = cv2.connectedComponentsWithStats(
        horizontal,
        connectivity=8,
    )
    for idx in range(1, n_labels):
        _x, y, w, h, _area = [int(v) for v in stats[idx]]
        y_end = y + h - 1
        outside_core = y > y2 + 8 or y_end < y1 - 8
        if w >= 80 and outside_core:
            horizontal_out[labels == idx] = 0

    return horizontal_out, vertical_out


def _support_ratio(arr: np.ndarray, start: int, end: int) -> float:
    start = max(0, start)
    end = min(len(arr), end)
    if end <= start:
        return 0.0
    return float(arr[start:end].sum()) / float(end - start)


def _mark_axis_gaps(
    lines: np.ndarray,
    cfg: SpaceCandidateConfig,
    *,
    horizontal: bool,
    patch_mask: np.ndarray,
) -> None:
    """Mark door-like openings bounded by collinear wall support."""
    major_count, minor_count = (
        lines.shape if horizontal else (lines.shape[1], lines.shape[0])
    )
    support = max(1, int(cfg.door_gap_support_px))
    min_gap = max(1, int(cfg.door_gap_min_px))
    max_gap = max(min_gap, int(cfg.door_gap_max_px))

    for major in range(major_count):
        arr = lines[major, :] if horizontal else lines[:, major]
        arr = (arr > 0).astype(np.uint8)
        idx = 0
        while idx < minor_count:
            if arr[idx]:
                idx += 1
                continue

            start = idx
            while idx < minor_count and not arr[idx]:
                idx += 1
            end = idx - 1
            gap_len = end - start + 1
            if gap_len < min_gap or gap_len > max_gap:
                continue

            left = _support_ratio(arr, start - support, start)
            right = _support_ratio(arr, end + 1, end + 1 + support)
            if (
                left < cfg.door_gap_min_support_ratio
                or right < cfg.door_gap_min_support_ratio
            ):
                continue

            if horizontal:
                patch_mask[major, start : end + 1] = 1
            else:
                patch_mask[start : end + 1, major] = 1


def _line_runs(arr: np.ndarray) -> list[tuple[int, int]]:
    runs: list[tuple[int, int]] = []
    idx = 0
    count = len(arr)
    while idx < count:
        if not arr[idx]:
            idx += 1
            continue
        start = idx
        while idx < count and arr[idx]:
            idx += 1
        runs.append((start, idx - 1))
    return runs


def _perpendicular_support_ratio(
    lines: np.ndarray,
    *,
    x: int,
    y: int,
    support: int,
    horizontal_support: bool,
) -> float:
    H, W = lines.shape[:2]
    x = int(x)
    y = int(y)
    if x < 0 or x >= W or y < 0 or y >= H:
        return 0.0
    support = max(1, int(support))
    if horizontal_support:
        start = max(0, x - support)
        end = min(W, x + support + 1)
        if end <= start:
            return 0.0
        return float((lines[y, start:end] > 0).sum()) / float(end - start)
    start = max(0, y - support)
    end = min(H, y + support + 1)
    if end <= start:
        return 0.0
    return float((lines[start:end, x] > 0).sum()) / float(end - start)


def _mark_endpoint_to_perpendicular_gaps(
    horizontal_lines: np.ndarray,
    vertical_lines: np.ndarray,
    cfg: SpaceCandidateConfig,
    patch_mask: np.ndarray,
) -> None:
    """Close door openings where a wall endpoint meets a perpendicular wall.

    CAD floorplans often draw a doorway as a horizontal wall ending near a
    vertical jamb instead of two collinear wall segments. Treat that as a closed
    separator for polygonization; semantic door handling can reopen it later.
    """
    H, W = horizontal_lines.shape[:2]
    support = max(1, int(cfg.door_gap_support_px))
    min_gap = max(1, int(cfg.door_gap_min_px))
    max_gap = max(min_gap, int(cfg.door_gap_max_px))
    min_ratio = float(cfg.door_gap_min_support_ratio)

    horizontal = horizontal_lines > 0

    for y in range(H):
        for start, end in _line_runs(horizontal[y, :]):
            if end - start + 1 < support:
                continue
            for x in range(end + min_gap, min(W, end + max_gap + 1)):
                if (
                    _perpendicular_support_ratio(
                        vertical_lines,
                        x=x,
                        y=y,
                        support=support,
                        horizontal_support=False,
                    )
                    >= min_ratio
                ):
                    patch_mask[y, end + 1 : x + 1] = 1
                    break
            for x in range(start - min_gap, max(-1, start - max_gap - 1), -1):
                if x < 0:
                    break
                if (
                    _perpendicular_support_ratio(
                        vertical_lines,
                        x=x,
                        y=y,
                        support=support,
                        horizontal_support=False,
                    )
                    >= min_ratio
                ):
                    patch_mask[y, x:start] = 1
                    break


def _filter_door_gap_patch(
    patch_mask: np.ndarray,
    cfg: SpaceCandidateConfig,
) -> tuple[np.ndarray, list[dict]]:
    n_labels, _labels, stats, centroids = cv2.connectedComponentsWithStats(
        patch_mask.astype(np.uint8),
        connectivity=8,
    )
    filtered = np.zeros_like(patch_mask, dtype=np.uint8)
    candidates = []
    for idx in range(1, n_labels):
        x, y, w, h, area = [int(v) for v in stats[idx]]
        if area <= 0:
            continue
        orientation = "horizontal" if w >= h else "vertical"
        length = w if orientation == "horizontal" else h
        if length < cfg.door_gap_min_px:
            continue
        if length > cfg.door_gap_max_px + cfg.door_gap_patch_thickness_px * 2:
            continue
        cx, cy = centroids[idx]
        candidates.append({
            "bbox": [x, y, x + w - 1, y + h - 1],
            "orientation": orientation,
            "length": int(length),
            "centroid": [int(round(cx)), int(round(cy))],
            "source": "collinear_wall_gap",
        })
        filtered[_labels == idx] = 1

    candidates.sort(key=lambda g: (g["bbox"][1], g["bbox"][0], g["length"]))
    if len(candidates) > cfg.max_door_gap_candidates:
        kept = candidates[: cfg.max_door_gap_candidates]
        kept_boxes = {tuple(g["bbox"]) for g in kept}
        clipped = np.zeros_like(filtered)
        for idx in range(1, n_labels):
            x, y, w, h, area = [int(v) for v in stats[idx]]
            if area <= 0:
                continue
            bbox = (x, y, x + w - 1, y + h - 1)
            if bbox in kept_boxes:
                clipped[_labels == idx] = 1
        return clipped, kept
    return filtered, candidates


def _close_door_like_gaps(
    lines: np.ndarray,
    horizontal_lines: np.ndarray,
    vertical_lines: np.ndarray,
    cfg: SpaceCandidateConfig,
    footprint_mask: np.ndarray | None,
) -> tuple[np.ndarray, dict]:
    if not cfg.close_door_gaps:
        return lines, {"door_gap_candidates": [], "door_gap_candidate_count": 0}

    patch_mask = np.zeros_like(lines, dtype=np.uint8)
    _mark_axis_gaps(horizontal_lines, cfg, horizontal=True, patch_mask=patch_mask)
    _mark_axis_gaps(vertical_lines, cfg, horizontal=False, patch_mask=patch_mask)

    if footprint_mask is not None:
        patch_mask = (patch_mask & (footprint_mask > 0)).astype(np.uint8)

    if cfg.door_gap_patch_thickness_px > 1:
        k = cv2.getStructuringElement(
            cv2.MORPH_RECT,
            (
                _odd_kernel(cfg.door_gap_patch_thickness_px),
                _odd_kernel(cfg.door_gap_patch_thickness_px),
            ),
        )
        patch_mask = cv2.dilate(patch_mask, k, iterations=1)

    patch_mask, candidates = _filter_door_gap_patch(patch_mask, cfg)
    closed = np.maximum(lines, patch_mask)
    return closed.astype(np.uint8), {
        "door_gap_candidates": candidates,
        "door_gap_candidate_count": int(len(candidates)),
    }


def _build_top_facade_barrier_mask(
    image_rgb: np.ndarray,
    cfg: SpaceCandidateConfig,
    footprint_mask: np.ndarray | None,
) -> np.ndarray:
    """Add diagonal/curved top facade strokes as separators.

    The main wall extractor is axis-oriented. Curved facade/window-wall strokes
    near the top of a plan can otherwise be treated as open space and leak
    exterior bands into lecture rooms.
    """
    if not cfg.add_top_facade_barrier:
        return np.zeros(image_rgb.shape[:2], dtype=np.uint8)

    H, W = image_rgb.shape[:2]
    core_bbox = _detect_core_bbox(image_rgb, cfg)
    if core_bbox is None:
        y_start = 0
        y_limit = int(H * cfg.top_facade_barrier_max_y_ratio)
    else:
        _x1, y1, _x2, y2 = core_bbox
        core_h = max(1, y2 - y1 + 1)
        y_start = max(0, y1 - cfg.footprint_boundary_px)
        y_limit = min(H, y1 + int(core_h * cfg.top_facade_barrier_max_y_ratio))

    if y_limit <= y_start:
        return np.zeros((H, W), dtype=np.uint8)

    gray = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2GRAY)
    band = np.zeros((H, W), dtype=np.uint8)
    band[y_start:y_limit, :] = (gray[y_start:y_limit, :] < cfg.line_threshold).astype(np.uint8)
    if footprint_mask is not None:
        band = (band & (footprint_mask > 0)).astype(np.uint8)

    close_w = max(3, int(cfg.line_bridge_px))
    close_h = max(3, int(max(1, cfg.line_bridge_px // 3)))
    band = cv2.morphologyEx(
        band,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_RECT, (close_w, close_h)),
    )

    min_width = int(W * cfg.top_facade_barrier_min_width_ratio)
    max_height = int(H * cfg.top_facade_barrier_max_height_ratio)
    n_labels, labels, stats, _centroids = cv2.connectedComponentsWithStats(
        band,
        connectivity=8,
    )
    barrier = np.zeros((H, W), dtype=np.uint8)
    for idx in range(1, n_labels):
        x, y, w, h, area = [int(v) for v in stats[idx]]
        if area <= 0:
            continue
        if w >= min_width and h <= max_height and y < y_limit:
            barrier[labels == idx] = 1

    if np.any(barrier):
        dilate = max(1, int(cfg.wall_dilate_px))
        barrier = cv2.dilate(
            barrier,
            cv2.getStructuringElement(
                cv2.MORPH_RECT,
                (_odd_kernel(dilate), _odd_kernel(dilate)),
            ),
            iterations=1,
        )
    return barrier.astype(np.uint8)


def _clip_footprint_above_top_facade(
    image_rgb: np.ndarray,
    footprint_mask: np.ndarray,
    cfg: SpaceCandidateConfig,
) -> tuple[np.ndarray, dict]:
    if not cfg.clip_top_facade_exterior:
        return footprint_mask, {"top_facade_clipped_columns": 0}

    H, W = footprint_mask.shape[:2]
    core_bbox = _detect_core_bbox(image_rgb, cfg)
    if core_bbox is None:
        y_start = 0
        y_limit = int(H * cfg.top_facade_barrier_max_y_ratio)
    else:
        _x1, y1, _x2, y2 = core_bbox
        core_h = max(1, y2 - y1 + 1)
        y_start = max(0, y1 - cfg.footprint_boundary_px)
        y_limit = min(H, y1 + int(core_h * cfg.top_facade_barrier_max_y_ratio))
    if y_limit <= y_start:
        return footprint_mask, {"top_facade_clipped_columns": 0}

    gray = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2GRAY)
    dark = ((gray < cfg.line_threshold) & (footprint_mask > 0)).astype(np.uint8)
    boundary = np.full(W, -1, dtype=np.int32)
    for x in range(W):
        ys = np.flatnonzero(dark[y_start:y_limit, x])
        if ys.size:
            boundary[x] = int(y_start + ys[0])

    valid = np.flatnonzero(boundary >= 0)
    if valid.size < max(10, int(W * 0.05)):
        return footprint_mask, {"top_facade_clipped_columns": 0}

    interpolated = boundary.astype(np.float32)
    missing = np.flatnonzero(boundary < 0)
    if missing.size:
        interpolated[missing] = np.interp(missing, valid, boundary[valid])

    max_gap = max(8, int(cfg.line_bridge_px * 2))
    active = np.zeros(W, dtype=bool)
    for x in range(W):
        if boundary[x] >= 0:
            active[x] = True
            continue
        left = valid[valid < x]
        right = valid[valid > x]
        if left.size and right.size and int(right[0] - left[-1]) <= max_gap:
            active[x] = True

    clipped = footprint_mask.copy()
    pad = max(1, int(cfg.wall_dilate_px))
    clipped_columns = 0
    min_run_width = max(10, int(W * cfg.top_facade_barrier_min_width_ratio))
    x = 0
    while x < W:
        if not active[x]:
            x += 1
            continue
        start = x
        while x < W and active[x]:
            x += 1
        end = x - 1
        if end - start + 1 < min_run_width:
            continue
        for col in range(start, end + 1):
            y = int(round(interpolated[col]))
            if y <= 0 or y >= H:
                continue
            clipped[: min(H, y + pad + 1), col] = 0
            clipped_columns += 1

    return clipped.astype(np.uint8), {
        "top_facade_clipped_columns": int(clipped_columns),
    }


def build_wall_line_mask_with_metadata(
    image_rgb: np.ndarray,
    cfg: SpaceCandidateConfig = DEFAULT_CONFIG,
    footprint_mask: np.ndarray | None = None,
) -> tuple[np.ndarray, dict]:
    """Extract wall mask and metadata for virtual door-gap closures."""
    gray = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2GRAY)
    dark = (gray < cfg.line_threshold).astype(np.uint8)

    h_kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (max(3, cfg.min_line_length_px), 1),
    )
    v_kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (1, max(3, cfg.min_line_length_px)),
    )
    horizontal = cv2.morphologyEx(dark, cv2.MORPH_OPEN, h_kernel)
    vertical = cv2.morphologyEx(dark, cv2.MORPH_OPEN, v_kernel)
    if cfg.remove_annotation_leaders:
        horizontal, vertical = _remove_annotation_leaders(
            image_rgb,
            cfg,
            horizontal,
            vertical,
        )
    if cfg.filter_detached_wall_components and footprint_mask is not None:
        filter_y_limit = _detached_wall_filter_y_limit(image_rgb, cfg)
        horizontal = _filter_detached_wall_components(
            horizontal,
            footprint_mask,
            cfg,
            filter_y_limit=filter_y_limit,
        )
        vertical = _filter_detached_wall_components(
            vertical,
            footprint_mask,
            cfg,
            filter_y_limit=filter_y_limit,
        )
    lines = np.maximum(horizontal, vertical)

    if footprint_mask is not None:
        boundary_k = cv2.getStructuringElement(
            cv2.MORPH_RECT,
            (
                _odd_kernel(cfg.footprint_boundary_px),
                _odd_kernel(cfg.footprint_boundary_px),
            ),
        )
        eroded = cv2.erode(footprint_mask.astype(np.uint8), boundary_k, iterations=1)
        footprint_boundary = (footprint_mask.astype(np.uint8) - eroded) > 0
        lines = np.maximum(lines, footprint_boundary.astype(np.uint8))

    if cfg.line_bridge_px > 1:
        h_bridge = cv2.getStructuringElement(
            cv2.MORPH_RECT,
            (max(1, int(cfg.line_bridge_px)), 1),
        )
        v_bridge = cv2.getStructuringElement(
            cv2.MORPH_RECT,
            (1, max(1, int(cfg.line_bridge_px))),
        )
        horizontal = cv2.morphologyEx(horizontal, cv2.MORPH_CLOSE, h_bridge)
        vertical = cv2.morphologyEx(vertical, cv2.MORPH_CLOSE, v_bridge)
        lines = cv2.morphologyEx(lines, cv2.MORPH_CLOSE, h_bridge)
        lines = cv2.morphologyEx(lines, cv2.MORPH_CLOSE, v_bridge)

    lines = np.maximum(
        lines,
        _build_top_facade_barrier_mask(image_rgb, cfg, footprint_mask),
    )

    lines, gap_meta = _close_door_like_gaps(
        lines,
        horizontal,
        vertical,
        cfg,
        footprint_mask,
    )

    close_k = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (_odd_kernel(cfg.wall_close_px), _odd_kernel(cfg.wall_close_px)),
    )
    lines = cv2.morphologyEx(lines, cv2.MORPH_CLOSE, close_k)

    dilate_k = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (_odd_kernel(cfg.wall_dilate_px), _odd_kernel(cfg.wall_dilate_px)),
    )
    wall_mask = cv2.dilate(lines, dilate_k, iterations=1)
    if cfg.filter_detached_wall_components and footprint_mask is not None:
        wall_mask = _filter_detached_wall_components(
            wall_mask,
            footprint_mask,
            cfg,
            filter_y_limit=_detached_wall_filter_y_limit(image_rgb, cfg),
        )
    return (wall_mask > 0).astype(np.uint8), gap_meta


def _detached_wall_filter_y_limit(
    image_rgb: np.ndarray,
    cfg: SpaceCandidateConfig,
) -> int | None:
    bottom_y = _detect_dominant_floor_bottom_y(image_rgb, cfg)
    if bottom_y is None:
        return None
    H = image_rgb.shape[0]
    return max(0, bottom_y - int(H * 0.20))


def _filter_detached_wall_components(
    wall_mask: np.ndarray,
    footprint_mask: np.ndarray,
    cfg: SpaceCandidateConfig,
    *,
    filter_y_limit: int | None = None,
) -> np.ndarray:
    """Drop isolated furniture-like line clusters from the wall mask."""
    H, W = wall_mask.shape[:2]
    boundary_k = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (
            _odd_kernel(max(1, cfg.footprint_boundary_px)),
            _odd_kernel(max(1, cfg.footprint_boundary_px)),
        ),
    )
    eroded = cv2.erode(footprint_mask.astype(np.uint8), boundary_k, iterations=1)
    footprint_boundary = (footprint_mask.astype(np.uint8) - eroded) > 0
    boundary_probe = cv2.dilate(
        footprint_boundary.astype(np.uint8),
        boundary_k,
        iterations=1,
    )

    min_long_side = int(max(W, H) * cfg.detached_wall_min_long_side_ratio)
    n_labels, labels, stats, _centroids = cv2.connectedComponentsWithStats(
        wall_mask.astype(np.uint8),
        connectivity=8,
    )
    filtered = np.zeros_like(wall_mask, dtype=np.uint8)
    for idx in range(1, n_labels):
        x, y, w, h, area = [int(v) for v in stats[idx]]
        if area <= 0:
            continue
        if filter_y_limit is not None and y + h / 2.0 > filter_y_limit:
            filtered[labels == idx] = 1
            continue
        component = labels == idx
        touches_boundary = bool(np.any(boundary_probe[component] > 0))
        long_side = max(w, h)
        if touches_boundary or long_side >= min_long_side:
            filtered[component] = 1
    return filtered


def build_wall_line_mask(
    image_rgb: np.ndarray,
    cfg: SpaceCandidateConfig = DEFAULT_CONFIG,
    footprint_mask: np.ndarray | None = None,
) -> np.ndarray:
    """Extract long wall/partition lines as a binary mask."""
    wall_mask, _meta = build_wall_line_mask_with_metadata(
        image_rgb,
        cfg,
        footprint_mask,
    )
    return wall_mask


def _build_endpoint_gap_patch_mask(
    image_rgb: np.ndarray,
    cfg: SpaceCandidateConfig,
    footprint_mask: np.ndarray | None,
) -> tuple[np.ndarray, list[dict]]:
    """Build local separator patches for endpoint-to-perpendicular door gaps."""
    gray = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2GRAY)
    dark = (gray < cfg.line_threshold).astype(np.uint8)

    h_kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (max(3, cfg.min_line_length_px), 1),
    )
    v_kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (1, max(3, cfg.min_line_length_px)),
    )
    horizontal = cv2.morphologyEx(dark, cv2.MORPH_OPEN, h_kernel)
    vertical = cv2.morphologyEx(dark, cv2.MORPH_OPEN, v_kernel)
    if cfg.remove_annotation_leaders:
        horizontal, vertical = _remove_annotation_leaders(
            image_rgb,
            cfg,
            horizontal,
            vertical,
        )
    if cfg.filter_detached_wall_components and footprint_mask is not None:
        filter_y_limit = _detached_wall_filter_y_limit(image_rgb, cfg)
        horizontal = _filter_detached_wall_components(
            horizontal,
            footprint_mask,
            cfg,
            filter_y_limit=filter_y_limit,
        )
        vertical = _filter_detached_wall_components(
            vertical,
            footprint_mask,
            cfg,
            filter_y_limit=filter_y_limit,
        )

    if cfg.line_bridge_px > 1:
        h_bridge = cv2.getStructuringElement(
            cv2.MORPH_RECT,
            (max(1, int(cfg.line_bridge_px)), 1),
        )
        v_bridge = cv2.getStructuringElement(
            cv2.MORPH_RECT,
            (1, max(1, int(cfg.line_bridge_px))),
        )
        horizontal = cv2.morphologyEx(horizontal, cv2.MORPH_CLOSE, h_bridge)
        vertical = cv2.morphologyEx(vertical, cv2.MORPH_CLOSE, v_bridge)

    patch_mask = np.zeros_like(horizontal, dtype=np.uint8)
    _mark_endpoint_to_perpendicular_gaps(
        horizontal,
        vertical,
        cfg,
        patch_mask,
    )
    if footprint_mask is not None:
        patch_mask = (patch_mask & (footprint_mask > 0)).astype(np.uint8)
    if cfg.door_gap_patch_thickness_px > 1:
        k = cv2.getStructuringElement(
            cv2.MORPH_RECT,
            (
                _odd_kernel(cfg.door_gap_patch_thickness_px),
                _odd_kernel(cfg.door_gap_patch_thickness_px),
            ),
        )
        patch_mask = cv2.dilate(patch_mask, k, iterations=1)

    patch_mask, candidates = _filter_door_gap_patch(patch_mask, cfg)
    for candidate in candidates:
        candidate["source"] = "endpoint_to_perpendicular_gap"
    return patch_mask.astype(np.uint8), candidates


def _component_mask_stats(
    component_mask: np.ndarray,
) -> tuple[int, int, int, int, int, float, float] | None:
    ys, xs = np.nonzero(component_mask)
    if xs.size == 0:
        return None
    x1 = int(xs.min())
    x2 = int(xs.max())
    y1 = int(ys.min())
    y2 = int(ys.max())
    area = int(xs.size)
    return x1, y1, x2 - x1 + 1, y2 - y1 + 1, area, float(xs.mean()), float(ys.mean())


def _split_component_by_endpoint_gaps(
    component_mask: np.ndarray,
    endpoint_gap_mask: np.ndarray,
    min_area: int,
    min_side_px: int,
) -> list[np.ndarray]:
    if endpoint_gap_mask.size == 0 or not np.any(endpoint_gap_mask & component_mask):
        return [component_mask]

    cut_mask = (component_mask & (endpoint_gap_mask == 0)).astype(np.uint8)
    n_labels, labels, stats, _centroids = cv2.connectedComponentsWithStats(
        cut_mask,
        connectivity=4,
    )
    parts = []
    covered_area = 0
    for idx in range(1, n_labels):
        x, y, w, h, area = [int(v) for v in stats[idx]]
        if area < min_area:
            continue
        if w < min_side_px or h < min_side_px:
            continue
        part = labels == idx
        parts.append(part)
        covered_area += area

    original_area = int(component_mask.sum())
    if len(parts) < 2 or covered_area < original_area * 0.80:
        return [component_mask]
    return parts


def _orientation(p: list[int], q: list[int], r: list[int]) -> int:
    val = (q[1] - p[1]) * (r[0] - q[0]) - (q[0] - p[0]) * (r[1] - q[1])
    if val == 0:
        return 0
    return 1 if val > 0 else 2


def _segments_intersect(
    p1: list[int],
    p2: list[int],
    p3: list[int],
    p4: list[int],
) -> bool:
    o1 = _orientation(p1, p2, p3)
    o2 = _orientation(p1, p2, p4)
    o3 = _orientation(p3, p4, p1)
    o4 = _orientation(p3, p4, p2)
    return o1 != o2 and o3 != o4


def _has_self_intersection(points: list[list[int]]) -> bool:
    if len(points) < 4:
        return False
    for i in range(len(points)):
        a1 = points[i]
        a2 = points[(i + 1) % len(points)]
        for j in range(i + 2, len(points)):
            if i == 0 and j == len(points) - 1:
                continue
            b1 = points[j]
            b2 = points[(j + 1) % len(points)]
            if _segments_intersect(a1, a2, b1, b2):
                return True
    return False


def _insert_manhattan_corners(
    points: list[list[int]],
    prefer_next_x: bool,
) -> list[list[int]]:
    out: list[list[int]] = []
    for idx, point in enumerate(points):
        current = [int(point[0]), int(point[1])]
        next_point = points[(idx + 1) % len(points)]
        out.append(current)
        if current[0] != next_point[0] and current[1] != next_point[1]:
            if prefer_next_x:
                out.append([int(next_point[0]), int(current[1])])
            else:
                out.append([int(current[0]), int(next_point[1])])

    out = remove_consecutive_duplicates(out)
    out = remove_collinear_points(out)
    return out


def _orthogonalize_closed_edges(points: list[list[int]]) -> list[list[int]]:
    """Insert Manhattan corners so every edge, including the closing edge, is axis-aligned."""
    if len(points) < 3:
        return points

    primary = _insert_manhattan_corners(points, prefer_next_x=True)
    if len(primary) >= 3 and not _has_self_intersection(primary):
        return primary

    secondary = _insert_manhattan_corners(points, prefer_next_x=False)
    if len(secondary) >= 3 and not _has_self_intersection(secondary):
        return secondary

    return primary if len(primary) >= 3 else points


def _component_to_polygon(
    component_mask: np.ndarray,
    cfg: SpaceCandidateConfig,
) -> list[list[int]]:
    contours, _ = cv2.findContours(
        component_mask.astype(np.uint8) * 255,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_NONE,
    )
    if not contours:
        return []

    contour = max(contours, key=cv2.contourArea)
    perimeter = cv2.arcLength(contour, True)
    epsilon = max(1.0, perimeter * cfg.approx_epsilon_ratio)
    approx = cv2.approxPolyDP(contour, epsilon, True)
    polygon = contour_to_orthogonal_polygon(approx, grid=cfg.grid)
    polygon = _orthogonalize_closed_edges(polygon)
    polygon = remove_consecutive_duplicates(polygon)
    polygon = remove_collinear_points(polygon)
    if len(polygon) >= 3 and not _has_self_intersection(polygon):
        return polygon

    simple = [[int(point[0][0]), int(point[0][1])] for point in approx]
    simple = remove_consecutive_duplicates(simple)
    simple = remove_collinear_points(simple)
    if len(simple) >= 3 and not _has_self_intersection(simple):
        return simple

    x, y, w, h = cv2.boundingRect(contour)
    if w <= 1 or h <= 1:
        return []
    return [
        [int(x), int(y)],
        [int(x + w - 1), int(y)],
        [int(x + w - 1), int(y + h - 1)],
        [int(x), int(y + h - 1)],
    ]


def _mask_to_outline_polygon(
    mask: np.ndarray,
    cfg: SpaceCandidateConfig,
) -> list[list[int]]:
    """Convert the filled building footprint into an orthogonal outline."""
    contours, _ = cv2.findContours(
        mask.astype(np.uint8) * 255,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_NONE,
    )
    if not contours:
        return []

    contour = max(contours, key=cv2.contourArea)
    perimeter = cv2.arcLength(contour, True)
    epsilon = max(1.0, perimeter * cfg.approx_epsilon_ratio)
    approx = cv2.approxPolyDP(contour, epsilon, True)
    outline = contour_to_orthogonal_polygon(approx, grid=cfg.grid)
    outline = _orthogonalize_closed_edges(outline)
    outline = remove_consecutive_duplicates(outline)
    outline = remove_collinear_points(outline)
    if len(outline) >= 3 and not _has_self_intersection(outline):
        return outline

    x, y, w, h = cv2.boundingRect(contour)
    if w <= 1 or h <= 1:
        return []
    return [
        [int(x), int(y)],
        [int(x + w - 1), int(y)],
        [int(x + w - 1), int(y + h - 1)],
        [int(x), int(y + h - 1)],
    ]


def _bbox_size(bbox: list[int]) -> tuple[int, int]:
    return bbox[2] - bbox[0] + 1, bbox[3] - bbox[1] + 1


def _bbox_x_gap(a: list[int], b: list[int]) -> int:
    if a[2] < b[0]:
        return b[0] - a[2] - 1
    if b[2] < a[0]:
        return a[0] - b[2] - 1
    return 0


def _bbox_center_xy(bbox: list[int]) -> tuple[float, float]:
    return ((float(bbox[0]) + float(bbox[2])) / 2.0, (float(bbox[1]) + float(bbox[3])) / 2.0)


def _bbox_contains(
    outer: list[int],
    inner: list[int],
    margin_px: int = 0,
) -> bool:
    margin = max(0, int(margin_px))
    return (
        inner[0] >= outer[0] - margin
        and inner[1] >= outer[1] - margin
        and inner[2] <= outer[2] + margin
        and inner[3] <= outer[3] + margin
    )


def _bbox_y_overlap_ratio(a: list[int], b: list[int]) -> float:
    overlap = max(0, min(a[3], b[3]) - max(a[1], b[1]) + 1)
    _wa, ha = _bbox_size(a)
    _wb, hb = _bbox_size(b)
    return overlap / max(1, min(ha, hb))


def _wall_side_support(
    wall_mask: np.ndarray,
    bbox: list[int],
    side: str,
    probe_px: int,
) -> float:
    H, W = wall_mask.shape[:2]
    x1, y1, x2, y2 = bbox
    probe = max(1, int(probe_px))

    if side == "top":
        band = wall_mask[max(0, y1 - probe) : min(H, y1 + probe + 1), max(0, x1) : min(W, x2 + 1)]
        if band.size == 0:
            return 0.0
        return float(np.any(band > 0, axis=0).sum()) / max(1, x2 - x1 + 1)
    if side == "bottom":
        band = wall_mask[max(0, y2 - probe) : min(H, y2 + probe + 1), max(0, x1) : min(W, x2 + 1)]
        if band.size == 0:
            return 0.0
        return float(np.any(band > 0, axis=0).sum()) / max(1, x2 - x1 + 1)
    if side == "left":
        band = wall_mask[max(0, y1) : min(H, y2 + 1), max(0, x1 - probe) : min(W, x1 + probe + 1)]
        if band.size == 0:
            return 0.0
        return float(np.any(band > 0, axis=1).sum()) / max(1, y2 - y1 + 1)
    if side == "right":
        band = wall_mask[max(0, y1) : min(H, y2 + 1), max(0, x2 - probe) : min(W, x2 + probe + 1)]
        if band.size == 0:
            return 0.0
        return float(np.any(band > 0, axis=1).sum()) / max(1, y2 - y1 + 1)
    return 0.0


def _wall_enclosure(
    wall_mask: np.ndarray,
    bbox: list[int],
    cfg: SpaceCandidateConfig,
) -> dict:
    ratios = {
        side: _wall_side_support(
            wall_mask,
            bbox,
            side,
            cfg.small_space_wall_probe_px,
        )
        for side in ("top", "bottom", "left", "right")
    }
    supported_sides = sum(
        1 for ratio in ratios.values() if ratio >= cfg.small_space_side_support_ratio
    )
    return {
        "supported_sides": int(supported_sides),
        "side_support": {side: round(float(ratio), 3) for side, ratio in ratios.items()},
    }


def _is_corridor_seed(zone: dict, image_size: tuple[int, int], cfg: SpaceCandidateConfig) -> bool:
    W, H = image_size
    w, h = _bbox_size(zone["bbox"])
    aspect = w / max(1, h)
    return (
        h <= H * cfg.corridor_max_height_ratio
        and w >= W * cfg.corridor_member_min_width_ratio
        and aspect >= cfg.corridor_seed_min_aspect
    )


def _can_link_corridor_fragments(
    a: dict,
    b: dict,
    image_size: tuple[int, int],
    cfg: SpaceCandidateConfig,
) -> bool:
    W, H = image_size
    aw, ah = _bbox_size(a["bbox"])
    bw, bh = _bbox_size(b["bbox"])
    a_aspect = aw / max(1, ah)
    b_aspect = bw / max(1, bh)
    if min(a_aspect, b_aspect) < cfg.corridor_member_min_aspect:
        return False
    if max(ah, bh) > H * cfg.corridor_max_height_ratio:
        return False
    if min(aw, bw) < W * cfg.corridor_member_min_width_ratio:
        return False
    if _bbox_x_gap(a["bbox"], b["bbox"]) > cfg.corridor_merge_gap_px:
        return False
    if _bbox_y_overlap_ratio(a["bbox"], b["bbox"]) < cfg.corridor_member_min_y_overlap:
        return False
    x1 = min(a["bbox"][0], b["bbox"][0])
    y1 = min(a["bbox"][1], b["bbox"][1])
    x2 = max(a["bbox"][2], b["bbox"][2])
    y2 = max(a["bbox"][3], b["bbox"][3])
    return (x2 - x1 + 1) / max(1, y2 - y1 + 1) >= 2.2


def _find_corridor_groups(
    candidates: list[dict],
    image_size: tuple[int, int],
    cfg: SpaceCandidateConfig,
) -> list[list[int]]:
    if not cfg.merge_corridor_fragments:
        return []

    W, H = image_size
    members = set()
    for idx, zone in enumerate(candidates):
        if zone.get("small_enclosed_space"):
            continue
        w, h = _bbox_size(zone["bbox"])
        aspect = w / max(1, h)
        if (
            h <= H * cfg.corridor_max_height_ratio
            and w >= W * cfg.corridor_member_min_width_ratio
            and aspect >= cfg.corridor_member_min_aspect
        ):
            members.add(idx)

    if not members:
        return []

    adjacency = {idx: set() for idx in range(len(candidates))}
    for i in range(len(candidates)):
        if i not in members:
            continue
        for j in range(i + 1, len(candidates)):
            if j not in members:
                continue
            if _can_link_corridor_fragments(candidates[i], candidates[j], image_size, cfg):
                adjacency[i].add(j)
                adjacency[j].add(i)

    groups = []
    seen: set[int] = set()
    for seed in sorted(members):
        if seed in seen:
            continue
        stack = [seed]
        group = []
        seen.add(seed)
        while stack:
            idx = stack.pop()
            group.append(idx)
            for nxt in adjacency[idx]:
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        if len(group) < 2:
            continue

        x1 = min(candidates[idx]["bbox"][0] for idx in group)
        y1 = min(candidates[idx]["bbox"][1] for idx in group)
        x2 = max(candidates[idx]["bbox"][2] for idx in group)
        y2 = max(candidates[idx]["bbox"][3] for idx in group)
        if (x2 - x1 + 1) < W * cfg.corridor_min_width_ratio:
            continue
        if (x2 - x1 + 1) / max(1, y2 - y1 + 1) < cfg.corridor_seed_min_aspect:
            continue
        if not any(_is_corridor_seed(candidates[idx], image_size, cfg) for idx in group):
            # Multiple short fragments can still be a corridor if together they form a long band.
            if len(group) < 3:
                continue
        groups.append(sorted(group))

    # Avoid overlapping groups by keeping the widest group first.
    groups.sort(
        key=lambda g: max(candidates[i]["bbox"][2] for i in g)
        - min(candidates[i]["bbox"][0] for i in g),
        reverse=True,
    )
    accepted = []
    used: set[int] = set()
    for group in groups:
        if any(idx in used for idx in group):
            continue
        accepted.append(group)
        used.update(group)
    return accepted


def _merge_corridor_group(
    group: list[dict],
    image_size: tuple[int, int],
    cfg: SpaceCandidateConfig,
) -> dict | None:
    W, H = image_size
    mask = np.zeros((H, W), dtype=np.uint8)
    for zone in group:
        pts = np.array(zone.get("polygon") or [], dtype=np.int32)
        if len(pts) >= 3:
            cv2.fillPoly(mask, [pts], 1)

    if cfg.corridor_mask_close_px > 1:
        k = cv2.getStructuringElement(
            cv2.MORPH_RECT,
            (max(1, int(cfg.corridor_mask_close_px)), 3),
        )
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)

    polygon = _component_to_polygon(mask > 0, cfg)
    if len(polygon) < 3:
        return None

    ys, xs = np.where(mask > 0)
    if len(xs) == 0:
        return None
    area = int(mask.sum())
    return {
        "id": "corridor_merged",
        "label": "unknown",
        "bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
        "polygon": polygon,
        "area": area,
        "centroid": [int(round(xs.mean())), int(round(ys.mean()))],
        "source": "geometry_corridor_fragment_merge",
        "confidence": 0.72,
        "merged_from": [z["id"] for z in group],
    }


def _merge_corridor_fragments(
    candidates: list[dict],
    image_size: tuple[int, int],
    cfg: SpaceCandidateConfig,
) -> tuple[list[dict], list[dict]]:
    groups = _find_corridor_groups(candidates, image_size, cfg)
    if not groups:
        return candidates, []

    merged = []
    consumed: set[int] = set()
    merge_meta = []
    for group_indices in groups:
        group = [candidates[idx] for idx in group_indices]
        merged_zone = _merge_corridor_group(group, image_size, cfg)
        if merged_zone is None:
            continue
        consumed.update(group_indices)
        merged.append(merged_zone)
        merge_meta.append({
            "merged_from": merged_zone["merged_from"],
            "bbox": merged_zone["bbox"],
            "area": merged_zone["area"],
        })

    if not consumed:
        return candidates, []
    kept = [zone for idx, zone in enumerate(candidates) if idx not in consumed]
    return kept + merged, merge_meta


def _suppress_furniture_enclosed_spaces(
    candidates: list[dict],
    image_size: tuple[int, int],
    cfg: SpaceCandidateConfig,
) -> tuple[list[dict], list[dict]]:
    if not cfg.suppress_furniture_enclosed_spaces:
        return candidates, []

    W, H = image_size
    image_area = max(1, W * H)
    max_area = image_area * cfg.furniture_enclosed_max_area_ratio
    parent_min_area = image_area * cfg.furniture_enclosed_parent_min_area_ratio
    max_center_y = H * cfg.furniture_enclosed_max_center_y_ratio
    margin = cfg.furniture_enclosed_containment_margin_px

    parents = [
        zone
        for zone in candidates
        if not zone.get("small_enclosed_space")
        and zone.get("source") == "geometry_free_space_component"
        and float(zone.get("area", 0)) >= parent_min_area
    ]
    if not parents:
        return candidates, []

    kept = []
    suppressed = []
    for zone in candidates:
        if not zone.get("small_enclosed_space"):
            kept.append(zone)
            continue

        area = float(zone.get("area", 0))
        _cx, cy = _bbox_center_xy(zone["bbox"])
        if area > max_area or cy > max_center_y:
            kept.append(zone)
            continue

        parent = next(
            (
                item
                for item in parents
                if float(item.get("area", 0))
                >= area * cfg.furniture_enclosed_parent_area_multiple
                and _bbox_contains(item["bbox"], zone["bbox"], margin)
            ),
            None,
        )
        if parent is None:
            kept.append(zone)
            continue

        suppressed.append({
            "component": zone.get("component"),
            "id": zone.get("id"),
            "reason": "suppressed_furniture_enclosed_space",
            "bbox": zone.get("bbox"),
            "area": int(zone.get("area", 0)),
            "parent_id": parent.get("id"),
            "parent_bbox": parent.get("bbox"),
        })

    return kept, suppressed


def _is_top_facade_band_space(
    bbox: list[int],
    image_size: tuple[int, int],
    cfg: SpaceCandidateConfig,
) -> bool:
    if not cfg.suppress_top_facade_band_spaces:
        return False
    W, H = image_size
    w, h = _bbox_size(bbox)
    if h <= 0:
        return False
    aspect = w / max(1, h)
    return (
        bbox[1] <= H * cfg.top_facade_band_max_y_ratio
        and h <= H * cfg.top_facade_band_max_height_ratio
        and w >= W * cfg.top_facade_band_min_width_ratio
        and aspect >= cfg.top_facade_band_min_aspect
    )


def extract_space_candidates(
    image_path: Path,
    cfg: SpaceCandidateConfig = DEFAULT_CONFIG,
) -> dict:
    """Extract clean, unlabeled space polygons from floorplan geometry."""
    image_rgb = _read_rgb(image_path)
    H, W = image_rgb.shape[:2]
    image_area = H * W
    min_area = max(100, int(image_area * cfg.min_area_ratio))
    small_space_min_area = max(50, int(image_area * cfg.small_space_min_area_ratio))
    max_area = int(image_area * cfg.max_area_ratio)

    if cfg.use_footprint_mask:
        footprint_mask, footprint_found = build_footprint_mask(image_rgb, cfg)
    else:
        footprint_mask = np.ones((H, W), dtype=np.uint8)
        footprint_found = False
    footprint_mask, top_facade_clip_meta = _clip_footprint_above_top_facade(
        image_rgb,
        footprint_mask,
        cfg,
    )

    wall_mask, wall_meta = build_wall_line_mask_with_metadata(
        image_rgb,
        cfg,
        footprint_mask if cfg.use_footprint_mask else None,
    )
    if not cfg.use_footprint_mask:
        wall_mask[: cfg.border_px, :] = 1
        wall_mask[-cfg.border_px :, :] = 1
        wall_mask[:, : cfg.border_px] = 1
        wall_mask[:, -cfg.border_px :] = 1

    free_mask = ((footprint_mask > 0) & (wall_mask == 0)).astype(np.uint8)
    n_labels, labels, stats, _centroids = cv2.connectedComponentsWithStats(
        free_mask,
        connectivity=4,
    )

    endpoint_gap_mask = np.zeros_like(free_mask, dtype=np.uint8)
    endpoint_gap_candidates: list[dict] = []
    if cfg.split_spaces_on_endpoint_gaps:
        endpoint_gap_mask, endpoint_gap_candidates = _build_endpoint_gap_patch_mask(
            image_rgb,
            cfg,
            footprint_mask if cfg.use_footprint_mask else None,
        )

    candidates = []
    rejected = []

    def append_component_candidate(
        component_index: int,
        component_mask: np.ndarray,
        *,
        split_index: int | None = None,
    ) -> None:
        component_stats = _component_mask_stats(component_mask)
        if component_stats is None:
            return
        x, y, w, h, area, cx, cy = component_stats
        bbox = [x, y, x + w - 1, y + h - 1]
        enclosure = _wall_enclosure(wall_mask, bbox, cfg)
        small_enclosed = False
        touches_border = (
            x <= cfg.border_px
            or y <= cfg.border_px
            or x + w >= W - cfg.border_px
            or y + h >= H - cfg.border_px
        )
        if touches_border and not cfg.use_footprint_mask:
            rejected.append({
                "component": component_index,
                "split_index": split_index,
                "reason": "touches_border",
                "area": area,
            })
            return
        if _is_top_facade_band_space(bbox, (W, H), cfg):
            rejected.append({
                "component": component_index,
                "split_index": split_index,
                "reason": "top_facade_band_space",
                "area": area,
                "bbox": bbox,
                "wall_enclosure": enclosure,
            })
            return
        if area < min_area:
            if area < small_space_min_area:
                rejected.append({
                    "component": component_index,
                    "split_index": split_index,
                    "reason": "area_too_small",
                    "area": area,
                    "bbox": bbox,
                    "wall_enclosure": enclosure,
                })
                return
            if w < cfg.small_space_min_bbox_side_px or h < cfg.small_space_min_bbox_side_px:
                rejected.append({
                    "component": component_index,
                    "split_index": split_index,
                    "reason": "small_bbox_too_thin",
                    "area": area,
                    "bbox": bbox,
                    "wall_enclosure": enclosure,
                })
                return
            if enclosure["supported_sides"] < cfg.small_space_min_wall_sides:
                rejected.append({
                    "component": component_index,
                    "split_index": split_index,
                    "reason": "small_space_not_enclosed",
                    "area": area,
                    "bbox": bbox,
                    "wall_enclosure": enclosure,
                })
                return
            small_enclosed = True
        if area > max_area:
            rejected.append({
                "component": component_index,
                "split_index": split_index,
                "reason": "area_too_large",
                "area": area,
                "bbox": bbox,
                "wall_enclosure": enclosure,
            })
            return
        min_side_px = (
            cfg.small_space_min_bbox_side_px if small_enclosed else cfg.min_bbox_side_px
        )
        if w < min_side_px or h < min_side_px:
            rejected.append({
                "component": component_index,
                "split_index": split_index,
                "reason": "bbox_too_thin",
                "area": area,
                "bbox": bbox,
                "wall_enclosure": enclosure,
            })
            return

        polygon = _component_to_polygon(component_mask, cfg)
        if len(polygon) < 3:
            rejected.append({
                "component": component_index,
                "split_index": split_index,
                "reason": "polygon_degenerate",
                "area": area,
                "bbox": bbox,
                "wall_enclosure": enclosure,
            })
            return

        source = (
            "geometry_small_enclosed_component"
            if small_enclosed
            else "geometry_free_space_component"
        )
        candidate = {
            "id": f"space_{len(candidates)}",
            "component": int(component_index),
            "label": "unknown",
            "bbox": bbox,
            "polygon": polygon,
            "area": int(area),
            "centroid": [int(round(cx)), int(round(cy))],
            "source": source,
            "confidence": 0.66 if small_enclosed else 0.7,
            "small_enclosed_space": bool(small_enclosed),
            "wall_enclosure": enclosure,
        }
        if split_index is not None:
            candidate["split_from_component"] = int(component_index)
            candidate["split_index"] = int(split_index)
            if not small_enclosed:
                candidate["source"] = "geometry_free_space_endpoint_gap_split"
                candidate["confidence"] = 0.68
        candidates.append(candidate)

    endpoint_gap_splits = []
    for idx in range(1, n_labels):
        x, y, w, h, area = [int(v) for v in stats[idx]]
        component = labels == idx
        parts = [component]
        if (
            cfg.split_spaces_on_endpoint_gaps
            and area >= min_area * 2
            and h > H * cfg.corridor_max_height_ratio
        ):
            split_parts = _split_component_by_endpoint_gaps(
                component,
                endpoint_gap_mask,
                min_area,
                cfg.min_bbox_side_px,
            )
            if len(split_parts) > 1:
                parts = split_parts
                endpoint_gap_splits.append({
                    "component": int(idx),
                    "bbox": [int(x), int(y), int(x + w - 1), int(y + h - 1)],
                    "split_count": int(len(split_parts)),
                })

        for split_index, part in enumerate(parts):
            append_component_candidate(
                int(idx),
                part,
                split_index=split_index if len(parts) > 1 else None,
            )

    candidates, suppressed_furniture = _suppress_furniture_enclosed_spaces(
        candidates,
        (W, H),
        cfg,
    )
    rejected.extend(suppressed_furniture)

    candidates, corridor_merges = _merge_corridor_fragments(candidates, (W, H), cfg)

    candidates.sort(key=lambda z: (z["bbox"][1], z["bbox"][0]))
    for i, candidate in enumerate(candidates):
        candidate["id"] = f"space_{i}"

    return {
        "image_path": str(image_path),
        "image_size": [W, H],
        "config": asdict(cfg),
        "footprint_found": bool(footprint_found),
        "footprint_outline": _mask_to_outline_polygon(footprint_mask, cfg),
        "footprint_pixels": int(footprint_mask.sum()),
        **top_facade_clip_meta,
        "wall_pixels": int(wall_mask.sum()),
        "door_gap_candidates": wall_meta.get("door_gap_candidates", []),
        "door_gap_candidate_count": wall_meta.get("door_gap_candidate_count", 0),
        "endpoint_gap_split_candidates": endpoint_gap_candidates,
        "endpoint_gap_split_candidate_count": len(endpoint_gap_candidates),
        "endpoint_gap_splits": endpoint_gap_splits,
        "endpoint_gap_split_count": len(endpoint_gap_splits),
        "corridor_merges": corridor_merges,
        "corridor_merge_count": len(corridor_merges),
        "suppressed_furniture_components": suppressed_furniture,
        "suppressed_furniture_component_count": len(suppressed_furniture),
        "free_components": int(n_labels - 1),
        "zones": candidates,
        "rejected_components": rejected,
    }


def to_final_schema(result: dict) -> dict:
    zones = []
    for zone in result.get("zones", []):
        label = zone.get("label") or "unknown"
        label_source = zone.get("label_source") or "geometry_only"
        label_confidence = zone.get("label_confidence", zone.get("confidence"))
        zones.append({
            "zone_id": zone["id"],
            "label": {
                "final": label,
                "source": label_source,
                "reason": "geometry_label_refinement" if label != "unknown" else "labeling_deferred",
                "trace": {
                    "source": zone.get("source"),
                    "confidence": label_confidence,
                    "area": zone.get("area"),
                    "bbox": zone.get("bbox"),
                    "small_enclosed_space": zone.get("small_enclosed_space"),
                    "wall_enclosure": zone.get("wall_enclosure"),
                    "label_trace": zone.get("label_trace"),
                    "needs_review": zone.get("needs_review"),
                },
            },
            "polygon": {
                "final": zone["polygon"],
                "source": "geometry_polygonized",
                "reason": "space_candidate_polygonization",
                "trace": {
                    "bbox": zone.get("bbox"),
                    "centroid": zone.get("centroid"),
                    "polygonization": zone.get("polygonization"),
                },
            },
        })
    return {
        "image_path": result.get("image_path"),
        "image_size": result.get("image_size"),
        "provider": "geometry-only",
        "geometry_px_scale": result.get("geometry_px_scale"),
        "geometry_reference_image_size": result.get("geometry_reference_image_size"),
        "footprint_found": result.get("footprint_found"),
        "footprint_outline": result.get("footprint_outline"),
        "footprint_pixels": result.get("footprint_pixels"),
        "zones": zones,
        "door_gap_candidates": result.get("door_gap_candidates", []),
        "door_gap_candidate_count": result.get("door_gap_candidate_count", 0),
        "endpoint_gap_splits": result.get("endpoint_gap_splits", []),
        "endpoint_gap_split_count": result.get("endpoint_gap_split_count", 0),
        "corridor_merges": result.get("corridor_merges", []),
        "corridor_merge_count": result.get("corridor_merge_count", 0),
        "suppressed_furniture_components": result.get("suppressed_furniture_components", []),
        "suppressed_furniture_component_count": result.get(
            "suppressed_furniture_component_count",
            0,
        ),
        "rejected_components": result.get("rejected_components", []),
        "refinement": result.get("refinement"),
        "polygonization": result.get("polygonization"),
    }


def save_space_candidates(result: dict, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def render_space_candidates(image_path: Path, result: dict, out_path: Path) -> Path:
    image = Image.open(image_path).convert("RGB")
    draw = ImageDraw.Draw(image, "RGBA")
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 16)
    except Exception:
        font = ImageFont.load_default()

    palette = [
        (255, 80, 80, 80),
        (80, 180, 255, 80),
        (80, 220, 140, 80),
        (255, 190, 80, 80),
        (180, 120, 255, 80),
    ]
    for gap in result.get("door_gap_candidates", []):
        x1, y1, x2, y2 = gap.get("bbox", [0, 0, 0, 0])
        if gap.get("orientation") == "horizontal":
            y = (y1 + y2) // 2
            draw.line((x1, y, x2, y), fill=(255, 90, 0, 220), width=4)
        else:
            x = (x1 + x2) // 2
            draw.line((x, y1, x, y2), fill=(255, 90, 0, 220), width=4)

    for idx, zone in enumerate(result.get("zones", [])):
        points = [tuple(p) for p in zone.get("polygon", [])]
        if len(points) < 3:
            continue
        fill = palette[idx % len(palette)]
        draw.polygon(points, fill=fill, outline=(220, 0, 0, 220))
        cx, cy = zone.get("centroid", [points[0][0], points[0][1]])
        label = zone.get("label") or "unknown"
        draw.text((cx, cy), f"{zone['id']}:{label}", fill=(0, 0, 0, 255), font=font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(out_path)
    return out_path
