"""mask → orthogonal polygon 변환 유틸.

이전 프로토타입(feat/fe/three-d-floorplan-prototype-S14P31A206-157)의
floorplan-ai/polygon_utils.py를 ai/ml/serve로 마이그레이션 (로직 동일).
"""
from __future__ import annotations

from typing import Iterable

import cv2
import numpy as np


Point = list[int]


def smooth_mask(mask: np.ndarray, cls_id: int, kernel_size: int = 15) -> np.ndarray:
    cls_mask = (mask == cls_id).astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kernel_size, kernel_size))
    smoothed = cv2.morphologyEx(cls_mask, cv2.MORPH_CLOSE, kernel)
    smoothed = cv2.morphologyEx(smoothed, cv2.MORPH_OPEN, kernel)
    return (smoothed > 127).astype(np.uint8)


def remove_consecutive_duplicates(points: Iterable[tuple[int, int] | Point]) -> list[Point]:
    deduped: list[Point] = []
    for raw_point in points:
        point = [int(raw_point[0]), int(raw_point[1])]
        if not deduped or point != deduped[-1]:
            deduped.append(point)
    if len(deduped) > 1 and deduped[0] == deduped[-1]:
        deduped.pop()
    return deduped


def remove_collinear_points(points: list[Point]) -> list[Point]:
    if len(points) < 3:
        return points

    result: list[Point] = []
    total = len(points)
    for idx in range(total):
        prev_point = points[idx - 1]
        point = points[idx]
        next_point = points[(idx + 1) % total]

        same_x = prev_point[0] == point[0] == next_point[0]
        same_y = prev_point[1] == point[1] == next_point[1]
        if same_x or same_y:
            continue
        result.append(point)

    return result if len(result) >= 3 else points


def contour_to_orthogonal_polygon(contour: np.ndarray, grid: int = 8) -> list[Point]:
    raw_points = [(int(x), int(y)) for [[x, y]] in contour]
    if not raw_points:
        return []

    expanded: list[tuple[int, int]] = [raw_points[0]]
    for next_point in raw_points[1:]:
        prev_x, prev_y = expanded[-1]
        next_x, next_y = next_point

        if prev_x != next_x and prev_y != next_y:
            if len(expanded) >= 2:
                older_x, older_y = expanded[-2]
                if older_x == prev_x:
                    expanded.append((prev_x, next_y))
                elif older_y == prev_y:
                    expanded.append((next_x, prev_y))
                else:
                    expanded.append((next_x, prev_y))
            else:
                expanded.append((next_x, prev_y))

        expanded.append((next_x, next_y))

    if grid > 1:
        expanded = [
            (round(x / grid) * grid, round(y / grid) * grid)
            for x, y in expanded
        ]

    normalized = remove_consecutive_duplicates(expanded)

    previous_length = -1
    while len(normalized) != previous_length:
        previous_length = len(normalized)
        normalized = remove_collinear_points(normalized)
        normalized = remove_consecutive_duplicates(normalized)

    return normalized if len(normalized) >= 3 else []


def contour_to_polygon_entry(
    contour: np.ndarray,
    class_id: int,
    class_name: str,
    area: float,
    grid: int = 8,
) -> dict | None:
    points = contour_to_orthogonal_polygon(contour, grid=grid)
    if len(points) < 3:
        return None

    return {
        "class_id": class_id,
        "class_name": class_name,
        "area": float(area),
        "points": points,
    }


def extract_polygons(
    mask: np.ndarray,
    class_names: dict[int, str],
    min_area: int = 200,
    is_str: bool = False,
    grid: int = 8,
) -> list[dict]:
    polygons: list[dict] = []

    for cls_id, class_name in class_names.items():
        if is_str and class_name == "wall":
            cls_binary = smooth_mask(mask, cls_id, kernel_size=5)
        elif is_str:
            cls_binary = smooth_mask(mask, cls_id, kernel_size=7)
        else:
            cls_binary = smooth_mask(mask, cls_id, kernel_size=11)

        if cls_binary.sum() == 0:
            continue

        contour_mode = cv2.RETR_CCOMP if class_name == "wall" else cv2.RETR_EXTERNAL
        contours, hierarchy = cv2.findContours(
            cls_binary * 255,
            contour_mode,
            cv2.CHAIN_APPROX_NONE,
        )

        if class_name != "wall":
            for contour in contours:
                area = cv2.contourArea(contour)
                if area < min_area:
                    continue
                entry = contour_to_polygon_entry(contour, cls_id, class_name, area, grid=grid)
                if entry is not None:
                    polygons.append(entry)
            continue

        if hierarchy is None:
            continue

        hierarchy_rows = hierarchy[0]
        contour_index = 0
        while contour_index >= 0:
            contour = contours[contour_index]
            area = cv2.contourArea(contour)
            if area >= min_area:
                entry = contour_to_polygon_entry(contour, cls_id, class_name, area, grid=grid)
                if entry is not None:
                    holes: list[list[Point]] = []
                    child_index = hierarchy_rows[contour_index][2]
                    while child_index >= 0:
                        child_contour = contours[child_index]
                        child_area = cv2.contourArea(child_contour)
                        if child_area >= min_area:
                            hole_points = contour_to_orthogonal_polygon(child_contour, grid=grid)
                            if len(hole_points) >= 3:
                                holes.append(hole_points)
                        child_index = hierarchy_rows[child_index][0]

                    if holes:
                        entry["holes"] = holes
                    polygons.append(entry)

            contour_index = hierarchy_rows[contour_index][0]

    return polygons


def render_mask_from_polygons(polygons: list[dict], height: int, width: int) -> np.ndarray:
    mask = np.zeros((height, width), dtype=np.uint8)
    for polygon in polygons:
        points = np.array(polygon["points"], dtype=np.int32)
        cv2.fillPoly(mask, [points], polygon["class_id"])
        for hole in polygon.get("holes", []):
            hole_points = np.array(hole, dtype=np.int32)
            cv2.fillPoly(mask, [hole_points], 0)
    return mask
