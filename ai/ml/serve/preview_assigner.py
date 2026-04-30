"""5-4.3 polygon/OCR centroid → region bbox 배정.

배정 정책:
- centroid가 어느 bbox 안인지 → 그 region에 배정
- 어느 bbox에도 없으면 가장 가까운 bbox center로 배정 (numpy nearest)
- bbox 0건이면 ValueError
"""
from __future__ import annotations

import numpy as np

from .metadata_schema import OCRRawEntry


def _polygon_centroid(points: list[list[int]]) -> tuple[float, float]:
    arr = np.array(points, dtype=np.float64)
    return (float(arr[:, 0].mean()), float(arr[:, 1].mean()))


def _ocr_bbox_centroid(bbox: list[list[float]]) -> tuple[float, float]:
    """OCR quadrilateral bbox → centroid."""
    arr = np.array(bbox, dtype=np.float64)
    return (float(arr[:, 0].mean()), float(arr[:, 1].mean()))


def _which_region(cx: float, cy: float, bboxes: list[list[float]]) -> int:
    """centroid in bbox? 어느 bbox에도 없으면 가장 가까운 center로."""
    if not bboxes:
        raise ValueError("bboxes must have at least 1 region")
    for i, (x_min, y_min, x_max, y_max) in enumerate(bboxes):
        if x_min <= cx <= x_max and y_min <= cy <= y_max:
            return i
    centers = np.array([[(b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0] for b in bboxes])
    dists = np.linalg.norm(centers - np.array([cx, cy]), axis=1)
    return int(np.argmin(dists))


def assign_polygons_to_regions(
    polygons: dict[str, list[dict]],
    bboxes: list[list[float]],
) -> list[dict[str, list[dict]]]:
    """polygon centroid → region 배정. 반환: region별 {"STR": [...], "SPA": [...]}."""
    if not bboxes:
        raise ValueError("bboxes must have at least 1 region")
    region_polygons: list[dict[str, list[dict]]] = [{"STR": [], "SPA": []} for _ in bboxes]
    for model_key in ("STR", "SPA"):
        for poly in polygons.get(model_key, []):
            if "points" not in poly or len(poly["points"]) < 1:
                continue
            cx, cy = _polygon_centroid(poly["points"])
            assigned = _which_region(cx, cy, bboxes)
            region_polygons[assigned][model_key].append(poly)
    return region_polygons


def assign_ocr_to_regions(
    ocr_boxes: list[OCRRawEntry],
    bboxes: list[list[float]],
) -> list[list[OCRRawEntry]]:
    """OCR centroid → region 배정. 반환: region별 OCRRawEntry list."""
    if not bboxes:
        raise ValueError("bboxes must have at least 1 region")
    region_ocr: list[list[OCRRawEntry]] = [[] for _ in bboxes]
    for entry in ocr_boxes:
        cx, cy = _ocr_bbox_centroid(entry.bbox)
        assigned = _which_region(cx, cy, bboxes)
        region_ocr[assigned].append(entry)
    return region_ocr


def recompute_bbox_from_assigned(
    region_polygons: dict[str, list[dict]],
    image_w: int,
    image_h: int,
    *,
    initial_bbox: list[float] | None = None,
    padding_ratio: float = 0.02,
) -> list[float]:
    """2-pass — region에 배정된 polygon 전체 points 기준 bbox 재계산.

    배정된 polygon이 없으면 initial_bbox 사용 (clamp만 적용).
    padding 후 이미지 경계 clamp.
    """
    all_points: list[list[float]] = []
    for poly in region_polygons.get("STR", []) + region_polygons.get("SPA", []):
        all_points.extend(poly.get("points", []))

    if not all_points:
        if initial_bbox is None:
            return [0.0, 0.0, float(image_w), float(image_h)]
        return _clamp(initial_bbox, image_w, image_h)

    arr = np.array(all_points, dtype=np.float64)
    bbox = [
        float(arr[:, 0].min()),
        float(arr[:, 1].min()),
        float(arr[:, 0].max()),
        float(arr[:, 1].max()),
    ]
    pad_x = image_w * padding_ratio
    pad_y = image_h * padding_ratio
    padded = [
        bbox[0] - pad_x,
        bbox[1] - pad_y,
        bbox[2] + pad_x,
        bbox[3] + pad_y,
    ]
    return _clamp(padded, image_w, image_h)


def _clamp(bbox: list[float], image_w: int, image_h: int) -> list[float]:
    return [
        max(0.0, bbox[0]),
        max(0.0, bbox[1]),
        min(float(image_w), bbox[2]),
        min(float(image_h), bbox[3]),
    ]
