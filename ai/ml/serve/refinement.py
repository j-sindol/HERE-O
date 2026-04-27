"""5-1 raw polygon → 후처리 안정화 (DP simplify + 직각 재snap + 동적 min_area + hole 필터).

5-1 `extract_polygons`는 grid-snap orthogonal로 raw polygon을 생성한다.
refinement는 그 출력에 대해 다음을 적용한다 (5-1 코드는 비변경):

  1. Douglas-Peucker (cv2.approxPolyDP, closed=True) — 잔여 점 추가 단순화
  2. 90° grid 재snap — DP가 깨뜨릴 수 있는 직각 정렬 복원
  3. polygon_utils의 collinear/duplicate 제거 헬퍼 재사용
  4. 동적 min_area — `max(절대 하한, 이미지면적 × 비율)`
  5. hole 필터 — `hole_min_area` 미달 inner contour 제거

비파괴 — `{**polygon, ...}` 패턴으로 새 dict를 반환.
호출자 추가 key(예: `class_name_ko`)는 자동 보존.
"""
from __future__ import annotations

import cv2
import numpy as np

from .polygon_utils import (
    Point,
    remove_collinear_points,
    remove_consecutive_duplicates,
)


# ---- Defaults (보수적 설정 — 5-1 IoU baseline 보존 우선) ----
DEFAULT_DP_EPSILON_FACTOR: float = 0.002
DEFAULT_GRID: int = 8
DEFAULT_MIN_AREA_ABS: int = 200
DEFAULT_MIN_AREA_REL: float = 0.00005   # 0.005% of image area
DEFAULT_HOLE_MIN_AREA: int = 100

# wall 클래스는 5-1 extract 단계에서 RETR_CCOMP + holes로 처리됨 (polygon_utils:136~).
# DP simplify가 외곽+inner contour 구조를 손상시켜 IoU 회귀 발생 (실측 0.9610 → 0.6471).
# 안전한 default: refinement 적용 대상에서 wall 제외 (raw 그대로 pass-through).
DEFAULT_SKIP_CLASSES: frozenset[str] = frozenset({"wall"})


def simplify_dp(points: list[Point], epsilon_factor: float = DEFAULT_DP_EPSILON_FACTOR) -> list[Point]:
    """Douglas-Peucker 단순화. ε = max(1.0, perimeter × factor). 입력 < 4점은 그대로."""
    if len(points) < 4:
        return [list(p) for p in points]
    contour = np.array(points, dtype=np.int32).reshape(-1, 1, 2)
    perimeter = cv2.arcLength(contour, closed=True)
    epsilon = max(1.0, perimeter * epsilon_factor)
    simplified = cv2.approxPolyDP(contour, epsilon, closed=True)
    return [[int(pt[0][0]), int(pt[0][1])] for pt in simplified]


def snap_to_grid(points: list[Point], grid: int = DEFAULT_GRID) -> list[Point]:
    """각 점을 grid 배수로 반올림 → 직각 격자 정렬 강화 (DP 후 직각 복원)."""
    if grid <= 1:
        return [list(p) for p in points]
    return [[int(round(x / grid) * grid), int(round(y / grid) * grid)] for x, y in points]


def _polygon_area(points: list[Point]) -> float:
    if len(points) < 3:
        return 0.0
    contour = np.array(points, dtype=np.int32).reshape(-1, 1, 2)
    return float(cv2.contourArea(contour))


def _refine_ring(
    points: list[Point],
    epsilon_factor: float,
    grid: int,
) -> list[Point]:
    """단일 ring(외곽 또는 hole) 후처리 — DP → grid snap → 중복/공선 제거."""
    out = simplify_dp(points, epsilon_factor)
    out = snap_to_grid(out, grid)
    out = remove_consecutive_duplicates(out)
    out = remove_collinear_points(out)
    return out


def refine_polygon(
    polygon: dict,
    *,
    epsilon_factor: float = DEFAULT_DP_EPSILON_FACTOR,
    grid: int = DEFAULT_GRID,
    min_area: int = DEFAULT_MIN_AREA_ABS,
    hole_min_area: int = DEFAULT_HOLE_MIN_AREA,
) -> dict | None:
    """단일 polygon dict refine. min_area 미달 또는 < 3점이면 None.

    원본 비파괴 — 새 dict 반환. 입력의 추가 key(예: class_name_ko)는 그대로 보존.
    area는 refined outer polygon 기준 재계산 (hole 차감 X — 5-1 schema와 일치).
    """
    refined_points = _refine_ring(polygon["points"], epsilon_factor, grid)
    if len(refined_points) < 3:
        return None

    area = _polygon_area(refined_points)
    if area < min_area:
        return None

    out = {**polygon, "points": refined_points, "area": area}

    if "holes" in polygon:
        refined_holes: list[list[Point]] = []
        for hole_points in polygon["holes"]:
            hp = _refine_ring(hole_points, epsilon_factor, grid)
            if len(hp) >= 3 and _polygon_area(hp) >= hole_min_area:
                refined_holes.append(hp)
        if refined_holes:
            out["holes"] = refined_holes
        else:
            out.pop("holes", None)

    return out


def refine_polygons(
    polygons: list[dict],
    image_height: int,
    image_width: int,
    *,
    epsilon_factor: float = DEFAULT_DP_EPSILON_FACTOR,
    grid: int = DEFAULT_GRID,
    min_area_rel: float = DEFAULT_MIN_AREA_REL,
    min_area_abs: int = DEFAULT_MIN_AREA_ABS,
    hole_min_area: int = DEFAULT_HOLE_MIN_AREA,
    skip_classes: frozenset[str] | set[str] = DEFAULT_SKIP_CLASSES,
) -> list[dict]:
    """polygon 리스트 일괄 refine.

    동적 min_area = max(min_area_abs, image_height × image_width × min_area_rel).
    refine 후 None인 항목은 결과에서 제외.

    `skip_classes`에 포함된 class_name은 refine 대상에서 제외 — 입력 그대로 pass-through
    (얕은 복사). 기본값은 wall — RETR_CCOMP holes 구조 보존 목적.
    """
    image_area = image_height * image_width
    min_area = max(min_area_abs, int(image_area * min_area_rel))

    refined: list[dict] = []
    for polygon in polygons:
        if polygon.get("class_name") in skip_classes:
            refined.append(dict(polygon))   # pass-through (얕은 복사)
            continue
        out = refine_polygon(
            polygon,
            epsilon_factor=epsilon_factor,
            grid=grid,
            min_area=min_area,
            hole_min_area=hole_min_area,
        )
        if out is not None:
            refined.append(out)
    return refined
