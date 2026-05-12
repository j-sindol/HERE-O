"""Final polygon cleanup for geometry-derived floor spaces.

G1 splits the drawing into space candidates. This stage promotes those
candidates into delivery polygons by snapping vertices, enforcing Manhattan
edges, removing redundant points, and rejecting cleanup if it distorts area too
much.
"""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from pathlib import Path

from ml.serve.polygon_utils import (
    remove_collinear_points,
    remove_consecutive_duplicates,
)


Point = list[int]


@dataclass(frozen=True)
class PolygonizeConfig:
    grid: int = 2
    min_edge_px: int = 4
    max_area_delta_ratio: float = 0.15


DEFAULT_CONFIG = PolygonizeConfig()


def _polygon_area(points: list[Point]) -> float:
    if len(points) < 3:
        return 0.0
    area = 0.0
    for idx, point in enumerate(points):
        nxt = points[(idx + 1) % len(points)]
        area += float(point[0]) * float(nxt[1])
        area -= float(nxt[0]) * float(point[1])
    return abs(area) / 2.0


def _bbox(points: list[Point]) -> list[int]:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return [min(xs), min(ys), max(xs), max(ys)]


def _centroid(points: list[Point]) -> list[float]:
    if not points:
        return [0.0, 0.0]
    return [
        round(sum(p[0] for p in points) / len(points), 2),
        round(sum(p[1] for p in points) / len(points), 2),
    ]


def _orientation(p1: Point, p2: Point, p3: Point) -> int:
    value = (p2[1] - p1[1]) * (p3[0] - p2[0])
    value -= (p2[0] - p1[0]) * (p3[1] - p2[1])
    if value == 0:
        return 0
    return 1 if value > 0 else 2


def _segments_intersect(p1: Point, p2: Point, p3: Point, p4: Point) -> bool:
    o1 = _orientation(p1, p2, p3)
    o2 = _orientation(p1, p2, p4)
    o3 = _orientation(p3, p4, p1)
    o4 = _orientation(p3, p4, p2)
    return o1 != o2 and o3 != o4


def _has_self_intersection(points: list[Point]) -> bool:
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


def _snap_to_grid(points: list[Point], grid: int) -> list[Point]:
    grid = max(1, int(grid))
    return [
        [int(round(point[0] / grid) * grid), int(round(point[1] / grid) * grid)]
        for point in points
    ]


def _insert_manhattan_corners(points: list[Point], *, prefer_next_x: bool) -> list[Point]:
    if len(points) < 3:
        return points
    out: list[Point] = []
    for idx, point in enumerate(points):
        current = [int(point[0]), int(point[1])]
        nxt = points[(idx + 1) % len(points)]
        out.append(current)
        if current[0] != nxt[0] and current[1] != nxt[1]:
            if prefer_next_x:
                out.append([int(nxt[0]), int(current[1])])
            else:
                out.append([int(current[0]), int(nxt[1])])
    return _basic_clean(out)


def _basic_clean(points: list[Point]) -> list[Point]:
    cleaned = remove_consecutive_duplicates(points)
    previous_len = -1
    while len(cleaned) != previous_len:
        previous_len = len(cleaned)
        cleaned = remove_collinear_points(cleaned)
        cleaned = remove_consecutive_duplicates(cleaned)
    return cleaned


def _edge_length(a: Point, b: Point) -> int:
    return abs(int(a[0]) - int(b[0])) + abs(int(a[1]) - int(b[1]))


def _is_valid_cleanup(
    candidate: list[Point],
    original_area: float,
    cfg: PolygonizeConfig,
) -> bool:
    if len(candidate) < 3:
        return False
    if _has_self_intersection(candidate):
        return False
    candidate_area = _polygon_area(candidate)
    if candidate_area <= 0:
        return False
    if original_area <= 0:
        return True
    delta = abs(candidate_area - original_area) / original_area
    return delta <= cfg.max_area_delta_ratio


def _remove_short_edge_vertices(
    points: list[Point],
    original_area: float,
    cfg: PolygonizeConfig,
) -> list[Point]:
    cleaned = points
    for _ in range(3):
        changed = False
        for idx in range(len(cleaned)):
            if len(cleaned) <= 4:
                return cleaned
            prev_point = cleaned[idx - 1]
            point = cleaned[idx]
            next_point = cleaned[(idx + 1) % len(cleaned)]
            if (
                _edge_length(prev_point, point) >= cfg.min_edge_px
                and _edge_length(point, next_point) >= cfg.min_edge_px
            ):
                continue
            candidate = cleaned[:idx] + cleaned[idx + 1 :]
            candidate = _basic_clean(candidate)
            if _is_valid_cleanup(candidate, original_area, cfg):
                cleaned = candidate
                changed = True
                break
        if not changed:
            break
    return cleaned


def polygonize_space_polygon(
    points: list[list[int | float]],
    cfg: PolygonizeConfig = DEFAULT_CONFIG,
) -> tuple[list[Point], dict]:
    raw = [[int(round(p[0])), int(round(p[1]))] for p in points]
    raw = _basic_clean(raw)
    original_area = _polygon_area(raw)

    snapped = _snap_to_grid(raw, cfg.grid)
    snapped = _basic_clean(snapped)
    primary = _insert_manhattan_corners(snapped, prefer_next_x=True)
    secondary = _insert_manhattan_corners(snapped, prefer_next_x=False)
    candidates = [primary, secondary, snapped, raw]

    valid = [
        candidate
        for candidate in candidates
        if _is_valid_cleanup(candidate, original_area, cfg)
    ]
    cleaned = min(valid, key=len) if valid else raw
    cleaned = _remove_short_edge_vertices(cleaned, original_area, cfg)

    if not _is_valid_cleanup(cleaned, original_area, cfg):
        cleaned = raw

    cleaned_area = _polygon_area(cleaned)
    area_delta = (
        abs(cleaned_area - original_area) / original_area
        if original_area > 0
        else 0.0
    )
    return cleaned, {
        "stage": "geometry_polygonize_v1",
        "grid": cfg.grid,
        "min_edge_px": cfg.min_edge_px,
        "raw_vertex_count": len(raw),
        "final_vertex_count": len(cleaned),
        "raw_area": round(original_area, 2),
        "final_area": round(cleaned_area, 2),
        "area_delta_ratio": round(area_delta, 4),
        "changed": cleaned != raw,
    }


def polygonize_geometry_result(
    geometry_result: dict,
    cfg: PolygonizeConfig = DEFAULT_CONFIG,
) -> dict:
    result = copy.deepcopy(geometry_result)
    changed_count = 0
    for zone in result.get("zones", []):
        raw_polygon = zone.get("polygon") or []
        clean_polygon, meta = polygonize_space_polygon(raw_polygon, cfg)
        zone["raw_polygon"] = raw_polygon
        zone["polygon"] = clean_polygon
        zone["bbox"] = _bbox(clean_polygon) if clean_polygon else zone.get("bbox")
        zone["area"] = _polygon_area(clean_polygon) or zone.get("area")
        zone["centroid"] = _centroid(clean_polygon)
        zone["polygonization"] = meta
        if meta["changed"]:
            changed_count += 1

    result["polygonization"] = {
        "stage": "geometry_polygonize_v1",
        "grid": cfg.grid,
        "min_edge_px": cfg.min_edge_px,
        "zones": len(result.get("zones", [])),
        "changed_zones": changed_count,
    }
    return result


def save_polygonized_geometry(result: dict, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path
