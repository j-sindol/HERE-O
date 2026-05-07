"""M6 룰 기반 Layout Recommender (5-5 / S14P31A206-491).

설계 SoT: ``docs/final_Design_DOC.md`` (5-5a 수준 PoC).

본 모듈 책임 (P2 slice):
  1. ``LayoutRecommendationRequest`` 검증 + algorithm guard
  2. ``polygon_json`` (M4 ``FloorplanPreviewResult`` 호환 dict) → 내부 geometry
     (single-region, SPA polygon only)
  3. 후보 위치 생성 (corner / centroid / grid fallback)
  4. 5 휴리스틱 점수 (corner / wall_ceiling / link_diversity /
     min_spacing / room_priority)
  5. constraint (must_include / exclude / min_distance / prefer_*) 적용
  6. deterministic greedy 선택 + grid fallback chain
  7. ``LayoutRecommendation`` DTO 빌드 (정확히 N개)

출력 ``score_breakdown`` 은 handoff intent 키로 매핑 — 5 internal 휴리스틱 →
{coverage, link_diversity, obstacle_risk, install_practicality, room_priority}.
매핑 정의는 ``_build_output_breakdown()`` 참조.

본 구현은 *rule/optimization smoke* 수준이다. supervised CSI 데이터·M1/M3 학습
출력에 의존하지 않으며, KPI 또는 모델 성능 주장은 하지 않는다.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from time import perf_counter
from typing import Any, Final, Literal

import numpy as np

from ...datasets.schema_input import LayoutConstraint, LayoutRecommendationRequest
from ...datasets.schema_output import LayoutRecommendation, NodeRecommendation


# ─────────────────────────────────────────────────────────────────────
# 상수
# ─────────────────────────────────────────────────────────────────────

#: 5 internal 휴리스틱 키 (final_Design_DOC §2.6 SoT — 점수 함수 식별자).
HEURISTIC_KEYS: Final[tuple[str, ...]] = (
    "corner",
    "wall_ceiling",
    "link_diversity",
    "min_spacing",
    "room_priority",
)

#: 출력 ``score_breakdown`` / ``overall_score_breakdown`` 키 (handoff intent
#: aligned). 각 키의 값은 ``HEURISTIC_KEYS`` 점수에서 매핑된다.
OUTPUT_BREAKDOWN_KEYS: Final[tuple[str, ...]] = (
    "coverage",
    "link_diversity",
    "obstacle_risk",
    "install_practicality",
    "room_priority",
)

#: 가중치 (Σ = 1.0). final_Design_DOC §7.
HEURISTIC_WEIGHTS: Final[dict[str, float]] = {
    "corner": 0.25,
    "wall_ceiling": 0.20,
    "link_diversity": 0.20,
    "min_spacing": 0.15,
    "room_priority": 0.20,
}

#: 천장 default 높이 (m).
DEFAULT_HEIGHT_M: Final[float] = 2.4

#: SPA 13 클래스 의미 가중표 (final_Design_DOC §6 H5).
SEMANTIC_FACTORS: Final[dict[str, float]] = {
    "living_room": 1.3,
    "multipurpose": 1.2,
    "kitchen": 1.1,
    "bedroom": 1.0,
    "dressroom": 1.0,
    "other": 1.0,
    "bathroom": 0.7,
    "balcony": 0.7,
    "utility": 0.7,
    "entrance": 0.7,
    "elevator_hall": 0.5,
    "stairs": 0.5,
    "elevator": 0.5,
}

#: constraint 미제공 시 default 최소 거리 (m).
DEFAULT_MIN_DISTANCE_M: Final[float] = 1.5

#: corner offset (vertex → centroid 안쪽, m).
CORNER_OFFSET_M: Final[float] = 0.2

#: H1 코너 감쇠 길이 hard floor (m).
LAMBDA_CORNER_FLOOR_M: Final[float] = 0.05

#: H1 코너 감쇠 길이 = min(room_w, room_h) × 이 비율.
LAMBDA_CORNER_RATIO: Final[float] = 0.1

#: H2 벽 감쇠 길이 (m).
LAMBDA_WALL_M: Final[float] = 0.5

#: H3 링크 다양성 target CV.
LINK_DIVERSITY_CV_TARGET: Final[float] = 0.35

#: prefer_wall 보너스 배수.
PREFER_WALL_BONUS: Final[float] = 1.2

#: corner score 임계값 (mount_surface 결정용).
CORNER_HIGH_THRESHOLD: Final[float] = 0.7

#: wall score 임계값 (mount_surface 결정용).
WALL_NEAR_THRESHOLD: Final[float] = 0.5

#: grid fallback tier 그리드 크기.
GRID_FALLBACK_TIERS: Final[tuple[int, ...]] = (8, 16, 24)

#: deterministic sort 의 origin_type 우선순위.
ORIGIN_TYPE_PRIORITY: Final[dict[str, int]] = {
    "corner": 0,
    "centroid": 1,
    "grid": 2,
}


# ─────────────────────────────────────────────────────────────────────
# 에러 계층
# ─────────────────────────────────────────────────────────────────────


class M6Error(Exception):
    """M6 모듈 공통 base. router 단에서 ``InferenceError`` 로 매핑."""


class M6InvalidInputError(M6Error):
    """입력 계약 위반 — router 매핑: ``INVALID_INPUT``.

    예: scale 누락, multi-region, constraint conflict, algorithm 미지원.
    """


class M6InsufficientGeometryError(M6Error):
    """후보 부족으로 N 보장 불가 — router 매핑: ``INVALID_INPUT``.

    grid fallback 후에도 N 미만이면 raise.
    """


class M6AlgorithmError(M6Error):
    """알고리즘 내부 결함 — router 매핑: ``MODEL_INFERENCE_FAILED``.

    DTO 불변식 위반·수치 불안정 등.
    """


# ─────────────────────────────────────────────────────────────────────
# 내부 dataclass
# ─────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class RoomGeometry:
    """preview dict → adapter 가 만드는 단일 SPA room.

    Attributes:
        room_id: ``"{region_id}:{class_name}:{index}"`` 고유 식별자.
        region_id: 원본 region 식별자.
        class_name: SPA 영문 라벨 (예: ``living_room``).
        class_id: SPA class_id (1..13).
        points_px: ``(M, 2) float64`` numpy array, 픽셀 좌표.
        area_px2: shoelace 면적 (px²).
        area_m2: ``area_px2 × scale²`` (m²).
        bbox_px: ``(x_min, y_min, x_max, y_max)`` 픽셀.
        height_m: 천장 높이 (default 2.4 m).
    """

    room_id: str
    region_id: str
    class_name: str
    class_id: int
    points_px: np.ndarray
    area_px2: float
    area_m2: float
    bbox_px: tuple[float, float, float, float]
    height_m: float = DEFAULT_HEIGHT_M


@dataclass(frozen=True)
class Candidate:
    """후보 위치 1개.

    Attributes:
        room: 소속 ``RoomGeometry``.
        x_px / y_px: 픽셀 좌표 (polygon 내부 보장).
        z_m: 설치 높이 (m).
        origin_type: ``corner`` | ``centroid`` | ``grid``.
        s_corner / s_wall: H1·H2 사전 점수 ([0, 1]).
    """

    room: RoomGeometry
    x_px: float
    y_px: float
    z_m: float
    origin_type: Literal["corner", "centroid", "grid"]
    s_corner: float
    s_wall: float


@dataclass(frozen=True)
class LayoutGeometry:
    """``recommend()`` adapter 출력 — 점수·greedy 가 사용하는 컨텍스트.

    Attributes:
        rooms: usable SPA room 리스트 (vertices ≥ 3, area > 0).
        scale_m_per_px: m / px.
        region_id: 단일 region id (5-5a single-region).
        height_m: 모든 room 공통 천장 높이.
    """

    rooms: tuple[RoomGeometry, ...]
    scale_m_per_px: float
    region_id: str
    height_m: float = DEFAULT_HEIGHT_M


# ─────────────────────────────────────────────────────────────────────
# 기하 유틸 (pure numpy — opencv 의존 없음, 테스트 portability 우선)
# ─────────────────────────────────────────────────────────────────────


def _polygon_area_px2(points: np.ndarray) -> float:
    """shoelace 면적 (절댓값, px²)."""
    x = points[:, 0]
    y = points[:, 1]
    return float(0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y)))


def _polygon_centroid_px(points: np.ndarray) -> tuple[float, float]:
    """polygon moment 기반 centroid. degenerate 시 vertex 평균 fallback."""
    x = points[:, 0]
    y = points[:, 1]
    cross = x * np.roll(y, -1) - np.roll(x, -1) * y
    a = 0.5 * cross.sum()
    if abs(a) < 1e-9:
        return float(x.mean()), float(y.mean())
    cx = float((1 / (6 * a)) * ((x + np.roll(x, -1)) * cross).sum())
    cy = float((1 / (6 * a)) * ((y + np.roll(y, -1)) * cross).sum())
    return cx, cy


def _point_in_polygon(point: tuple[float, float], polygon: np.ndarray) -> bool:
    """ray casting point-in-polygon. boundary 는 inside 로 친다 (≥ 0).

    pure numpy / 순수 python — cv2 미사용 (test env portability).
    """
    x, y = point
    n = len(polygon)
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = float(polygon[i, 0]), float(polygon[i, 1])
        xj, yj = float(polygon[j, 0]), float(polygon[j, 1])
        # 정확히 vertex 위면 inside
        if abs(xi - x) < 1e-9 and abs(yi - y) < 1e-9:
            return True
        if (yi > y) != (yj > y):
            x_intersect = xi + (y - yi) * (xj - xi) / (yj - yi)
            if x < x_intersect:
                inside = not inside
        j = i
    return inside


def _point_to_segment_dist(
    p: tuple[float, float],
    a: tuple[float, float],
    b: tuple[float, float],
) -> float:
    """점 p 와 선분 ab 의 최단 거리 (px 단위)."""
    px, py = p
    ax, ay = a
    bx, by = b
    dx = bx - ax
    dy = by - ay
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq < 1e-12:
        return float(np.hypot(px - ax, py - ay))
    t = ((px - ax) * dx + (py - ay) * dy) / seg_len_sq
    t = max(0.0, min(1.0, t))
    closest_x = ax + t * dx
    closest_y = ay + t * dy
    return float(np.hypot(px - closest_x, py - closest_y))


def _min_dist_to_polygon_edges(
    point: tuple[float, float], polygon: np.ndarray
) -> float:
    """점과 polygon edge 들의 최단 거리 (px)."""
    n = len(polygon)
    best = float("inf")
    for i in range(n):
        a = (float(polygon[i, 0]), float(polygon[i, 1]))
        b = (float(polygon[(i + 1) % n, 0]), float(polygon[(i + 1) % n, 1]))
        d = _point_to_segment_dist(point, a, b)
        if d < best:
            best = d
    return best


def _min_dist_to_vertex(
    point: tuple[float, float], polygon: np.ndarray
) -> float:
    """점과 polygon vertex 의 최단 거리 (px)."""
    diffs = polygon - np.asarray(point, dtype=np.float64)
    return float(np.sqrt((diffs * diffs).sum(axis=1)).min())


# ─────────────────────────────────────────────────────────────────────
# Adapter — preview dict → LayoutGeometry
# ─────────────────────────────────────────────────────────────────────


def _extract_scale(polygon_json: dict) -> float:
    """scale_m_per_px 3단 우선순위 추출 (final_Design_DOC §2.3).

    1. ``polygon_json["_m6"]["scale_m_per_px"]``
    2. ``polygon_json["scale_m_per_px"]``
    3. ``polygon_json["scale_factor"]``

    값이 ``> 0`` 인 float/int 만 채택. 없으면 ``M6InvalidInputError``.
    """
    m6_envelope = polygon_json.get("_m6")
    if isinstance(m6_envelope, dict):
        v = m6_envelope.get("scale_m_per_px")
        if isinstance(v, (int, float)) and v > 0:
            return float(v)

    v = polygon_json.get("scale_m_per_px")
    if isinstance(v, (int, float)) and v > 0:
        return float(v)

    v = polygon_json.get("scale_factor")
    if isinstance(v, (int, float)) and v > 0:
        return float(v)

    raise M6InvalidInputError(
        "scale_m_per_px 추출 실패. polygon_json 에 "
        "'_m6.scale_m_per_px' / 'scale_m_per_px' / 'scale_factor' 중 "
        "최소 한 곳에 양의 float 값이 필요하다."
    )


def _normalize_points(raw_points: Any) -> np.ndarray | None:
    """polygon ``points`` 정규화.

    - 첫 점 == 마지막 점이면 last 제거
    - 연속 중복 제거
    - 결과 ``(M, 2) float64``, M < 3 이면 None.
    """
    if not isinstance(raw_points, list) or len(raw_points) == 0:
        return None
    pts: list[tuple[float, float]] = []
    for p in raw_points:
        if not isinstance(p, (list, tuple)) or len(p) < 2:
            return None
        x, y = float(p[0]), float(p[1])
        if pts and pts[-1] == (x, y):
            continue
        pts.append((x, y))
    if len(pts) >= 2 and pts[0] == pts[-1]:
        pts.pop()
    if len(pts) < 3:
        return None
    return np.asarray(pts, dtype=np.float64)


def _build_geometry(request: LayoutRecommendationRequest) -> LayoutGeometry:
    """``polygon_json`` → ``LayoutGeometry``.

    Raises:
        M6InvalidInputError: scale 누락, multi-region, dict 형식 오류.
        M6InsufficientGeometryError: usable SPA room 0.
    """
    pj = request.polygon_json
    if not isinstance(pj, dict):
        raise M6InvalidInputError("polygon_json must be dict")

    scale = _extract_scale(pj)

    regions = pj.get("regions")
    if not isinstance(regions, list) or len(regions) == 0:
        raise M6InvalidInputError("polygon_json.regions 가 비어있다")
    if len(regions) > 1:
        raise M6InvalidInputError(
            f"5-5a single-region only — got {len(regions)} regions. "
            "multi-region 은 5-5b 에서 target_region_id 계약 추가 후 지원."
        )

    region = regions[0]
    if not isinstance(region, dict):
        raise M6InvalidInputError("regions[0] must be dict")
    region_id = region.get("region_id")
    if not isinstance(region_id, str) or not region_id:
        raise M6InvalidInputError("regions[0].region_id 누락")

    polygons = region.get("polygons")
    if not isinstance(polygons, dict):
        raise M6InvalidInputError("regions[0].polygons must be dict")
    spa_list = polygons.get("SPA")
    if not isinstance(spa_list, list):
        raise M6InvalidInputError("regions[0].polygons.SPA must be list")

    cls_counter: dict[str, int] = {}
    rooms: list[RoomGeometry] = []
    for poly in spa_list:
        if not isinstance(poly, dict):
            continue
        class_name = poly.get("class_name")
        class_id = poly.get("class_id")
        if not isinstance(class_name, str) or not isinstance(class_id, int):
            continue
        pts = _normalize_points(poly.get("points"))
        if pts is None:
            continue
        area_px2 = _polygon_area_px2(pts)
        if area_px2 <= 0.0:
            continue
        idx = cls_counter.get(class_name, 0)
        cls_counter[class_name] = idx + 1
        room_id = f"{region_id}:{class_name}:{idx}"
        x_min = float(pts[:, 0].min())
        y_min = float(pts[:, 1].min())
        x_max = float(pts[:, 0].max())
        y_max = float(pts[:, 1].max())
        rooms.append(
            RoomGeometry(
                room_id=room_id,
                region_id=region_id,
                class_name=class_name,
                class_id=class_id,
                points_px=pts,
                area_px2=area_px2,
                area_m2=area_px2 * scale * scale,
                bbox_px=(x_min, y_min, x_max, y_max),
            )
        )

    if not rooms:
        raise M6InsufficientGeometryError(
            "usable SPA room 0 — vertices ≥ 3 + area > 0 인 polygon 이 없다"
        )

    return LayoutGeometry(
        rooms=tuple(rooms),
        scale_m_per_px=scale,
        region_id=region_id,
    )


# ─────────────────────────────────────────────────────────────────────
# Constraint 처리
# ─────────────────────────────────────────────────────────────────────


def _resolve_constraint(
    constraint: LayoutConstraint | None, geometry: LayoutGeometry
) -> tuple[LayoutConstraint, list[str]]:
    """constraint 결정 + conflict 검증 + warning 수집.

    Returns:
        (effective_constraint, warnings)

    Raises:
        M6InvalidInputError: 충돌·미존재 must / 전체 exclude.
    """
    warnings: list[str] = []
    if constraint is None:
        # default — constraint == None 이면 spacing 완화는 없지만 fallback
        # 시 grid 후보 추가는 허용. final_Design_DOC §4.3.
        eff = LayoutConstraint(
            must_include_rooms=[],
            exclude_rooms=[],
            prefer_ceiling=False,
            prefer_wall=False,
            min_distance_m=DEFAULT_MIN_DISTANCE_M,
        )
        return eff, warnings

    must = list(constraint.must_include_rooms)
    excl = list(constraint.exclude_rooms)

    # 같은 class 가 must + exclude 동시 → conflict
    overlap = set(must) & set(excl)
    if overlap:
        raise M6InvalidInputError(
            f"constraint conflict — must_include 와 exclude 에 동일 class: {sorted(overlap)}"
        )

    available_classes = {r.class_name for r in geometry.rooms}

    # must_include 미존재 class → 실패
    must_missing = [c for c in must if c not in available_classes]
    if must_missing:
        raise M6InvalidInputError(
            f"must_include_rooms 에 polygon 미존재 class: {must_missing}. "
            f"available: {sorted(available_classes)}"
        )

    # exclude 미존재 class → warning
    excl_unknown = [c for c in excl if c not in available_classes]
    if excl_unknown:
        warnings.append(
            f"exclude_rooms 에 polygon 미존재 class (무시): {excl_unknown}"
        )

    # 전체 exclude → 실패
    remaining = [r for r in geometry.rooms if r.class_name not in set(excl)]
    if not remaining:
        raise M6InvalidInputError(
            "exclude_rooms 적용 후 usable room 0 — 모든 방이 제외됨"
        )

    return constraint, warnings


# ─────────────────────────────────────────────────────────────────────
# 후보 생성
# ─────────────────────────────────────────────────────────────────────


def _corner_candidates(room: RoomGeometry, scale: float) -> list[tuple[float, float, str]]:
    """vertex 별 코너 후보. centroid 방향 0.2m offset, in-polygon 검증.

    Returns:
        ``[(x_px, y_px, "corner"), ...]``
    """
    cx, cy = _polygon_centroid_px(room.points_px)
    offset_px = CORNER_OFFSET_M / scale if scale > 0 else 0.0
    out: list[tuple[float, float, str]] = []
    for v in room.points_px:
        vx, vy = float(v[0]), float(v[1])
        dx = cx - vx
        dy = cy - vy
        d = float(np.hypot(dx, dy))
        if d < 1e-9:
            continue
        nx = vx + dx / d * offset_px
        ny = vy + dy / d * offset_px
        if _point_in_polygon((nx, ny), room.points_px):
            out.append((nx, ny, "corner"))
    return out


def _centroid_candidate(
    room: RoomGeometry,
) -> tuple[float, float, str] | None:
    """polygon centroid. inside 보장."""
    cx, cy = _polygon_centroid_px(room.points_px)
    if _point_in_polygon((cx, cy), room.points_px):
        return cx, cy, "centroid"
    # bbox grid 8x8 fallback
    return _grid_first_inside(room, 8)


def _grid_first_inside(
    room: RoomGeometry, n_per_side: int
) -> tuple[float, float, str] | None:
    """bbox 를 ``n×n`` grid 로 분할, deterministic order 첫 inside 점."""
    x_min, y_min, x_max, y_max = room.bbox_px
    for i in range(n_per_side):
        for j in range(n_per_side):
            u = (i + 0.5) / n_per_side
            v = (j + 0.5) / n_per_side
            x = x_min + u * (x_max - x_min)
            y = y_min + v * (y_max - y_min)
            if _point_in_polygon((x, y), room.points_px):
                return x, y, "grid"
    return None


def _grid_candidates(room: RoomGeometry, n_per_side: int) -> list[tuple[float, float, str]]:
    """bbox grid 의 모든 inside 점."""
    x_min, y_min, x_max, y_max = room.bbox_px
    out: list[tuple[float, float, str]] = []
    for i in range(n_per_side):
        for j in range(n_per_side):
            u = (i + 0.5) / n_per_side
            v = (j + 0.5) / n_per_side
            x = x_min + u * (x_max - x_min)
            y = y_min + v * (y_max - y_min)
            if _point_in_polygon((x, y), room.points_px):
                out.append((x, y, "grid"))
    return out


# ─────────────────────────────────────────────────────────────────────
# 휴리스틱 점수
# ─────────────────────────────────────────────────────────────────────


def _score_corner(x_px: float, y_px: float, room: RoomGeometry, scale: float) -> float:
    """H1 corner — vertex 와의 최단 거리 기반 지수 감쇠."""
    d_px = _min_dist_to_vertex((x_px, y_px), room.points_px)
    d_m = d_px * scale
    room_w_m = (room.bbox_px[2] - room.bbox_px[0]) * scale
    room_h_m = (room.bbox_px[3] - room.bbox_px[1]) * scale
    lam = max(min(room_w_m, room_h_m) * LAMBDA_CORNER_RATIO, LAMBDA_CORNER_FLOOR_M)
    return float(np.exp(-d_m / lam))


def _score_wall_ceiling(
    x_px: float,
    y_px: float,
    room: RoomGeometry,
    scale: float,
    *,
    prefer_wall: bool,
) -> float:
    """H2 wall_ceiling — edge 와의 최단 거리 기반 지수 감쇠.

    prefer_wall=True 시 1.2x bonus (max 1.0).
    """
    d_px = _min_dist_to_polygon_edges((x_px, y_px), room.points_px)
    d_m = d_px * scale
    s = float(np.exp(-d_m / LAMBDA_WALL_M))
    if prefer_wall:
        s = min(1.0, s * PREFER_WALL_BONUS)
    return s


def _score_link_diversity(positions_m: np.ndarray) -> float:
    """H3 link_diversity — pairwise 거리 CV 기반.

    - N == 1 → 1.0 (단일 노드 보너스 X)
    - N >= 2 → CV 가 target 0.35 에 가까울수록 높게.
    """
    n = len(positions_m)
    if n < 2:
        return 1.0
    diffs = positions_m[:, None, :] - positions_m[None, :, :]
    dist = np.sqrt((diffs * diffs).sum(axis=-1))
    iu = np.triu_indices(n, k=1)
    pairwise = dist[iu]
    if pairwise.size == 0:
        return 1.0
    if pairwise.size == 1:
        # N=2 → 단일 거리, CV 정의 X. 보수적 1.0.
        return 1.0
    mean = float(pairwise.mean())
    if mean < 1e-9:
        return 0.0
    cv = float(pairwise.std() / mean)
    return float(np.clip(1.0 - abs(cv - LINK_DIVERSITY_CV_TARGET) / LINK_DIVERSITY_CV_TARGET, 0.0, 1.0))


def _score_min_spacing(positions_m: np.ndarray, d_floor: float) -> float:
    """H4 min_spacing — 모든 쌍이 d_floor 이상이면 1.0, 아니면 quadratic penalty."""
    n = len(positions_m)
    if n < 2:
        return 1.0
    if d_floor <= 0:
        return 1.0
    diffs = positions_m[:, None, :] - positions_m[None, :, :]
    dist = np.sqrt((diffs * diffs).sum(axis=-1))
    iu = np.triu_indices(n, k=1)
    pairwise = dist[iu]
    if pairwise.size == 0:
        return 1.0
    mn = float(pairwise.min())
    if mn >= d_floor:
        return 1.0
    return float((mn / d_floor) ** 2)


def _score_room_priority(
    room_class: str,
    desired_n: int,
    actual_in_room: int,
) -> float:
    """H5 room_priority — desired 충족 = 1.0, 초과 시 quadratic penalty.

    - desired_n == 0 인 방에 배치된 노드 → 0.5 penalty.
    """
    if desired_n == 0:
        return 0.5
    if actual_in_room <= desired_n:
        return 1.0
    excess = actual_in_room - desired_n
    return float(max(0.0, 1.0 - excess / max(desired_n, 1)))


# ─────────────────────────────────────────────────────────────────────
# Room weight / desired_n 계산
# ─────────────────────────────────────────────────────────────────────


def _compute_desired_n_per_room(
    rooms: tuple[RoomGeometry, ...],
    n_nodes: int,
    must_include: set[str],
) -> dict[str, int]:
    """방별 desired 노드 수 계산 (H5).

    - weight_i = area_m2 × semantic_factor
    - desired_n_i = round(N × weight_i / Σ weight)
    - sum 보정: weight 큰 room 부터 +/- 1
    - must_include class 의 방 중 적어도 한 개에 ≥ 1 강제

    Returns:
        ``{room_id: desired_n}``.
    """
    if not rooms:
        return {}

    weights = []
    for r in rooms:
        f = SEMANTIC_FACTORS.get(r.class_name, 1.0)
        weights.append(r.area_m2 * f)
    total_w = float(sum(weights))
    if total_w <= 0:
        # area_m2 가 모두 0 (degenerate scale) — 균등 분배
        ints = [n_nodes // len(rooms)] * len(rooms)
        for i in range(n_nodes - sum(ints)):
            ints[i] += 1
        return {r.room_id: ints[i] for i, r in enumerate(rooms)}

    raw = [n_nodes * w / total_w for w in weights]
    ints = [int(np.floor(v)) for v in raw]
    diff = n_nodes - sum(ints)
    # diff > 0 → 가장 fractional 큰 순서로 +1
    fracs = sorted(
        range(len(rooms)),
        key=lambda i: (-(raw[i] - ints[i]), -weights[i], rooms[i].room_id),
    )
    pos = 0
    while diff > 0:
        ints[fracs[pos % len(fracs)]] += 1
        diff -= 1
        pos += 1
    # diff < 0 → 가장 작은 fractional 부터 -1
    fracs_rev = sorted(
        range(len(rooms)),
        key=lambda i: (raw[i] - ints[i], weights[i], rooms[i].room_id),
    )
    pos = 0
    while diff < 0:
        idx = fracs_rev[pos % len(fracs_rev)]
        if ints[idx] > 0:
            ints[idx] -= 1
            diff += 1
        pos += 1

    desired = {r.room_id: ints[i] for i, r in enumerate(rooms)}

    # must_include 강제 — 각 must class 의 첫 방에 ≥ 1
    for cls in must_include:
        cls_rooms = [r for r in rooms if r.class_name == cls]
        if not cls_rooms:
            continue
        # 이미 ≥1 인 방이 있으면 skip
        if any(desired[r.room_id] >= 1 for r in cls_rooms):
            continue
        # 첫 방(largest weight) 에 +1, 다른 방에서 -1
        # — 가장 ints 가 큰 방에서 차감
        target = cls_rooms[0]
        donor_idx = max(
            (i for i in range(len(rooms)) if rooms[i].class_name not in must_include),
            key=lambda i: (ints[i], weights[i]),
            default=None,
        )
        if donor_idx is not None and ints[donor_idx] > 0:
            ints[donor_idx] -= 1
            desired[rooms[donor_idx].room_id] = ints[donor_idx]
            target_i = next(i for i, r in enumerate(rooms) if r.room_id == target.room_id)
            ints[target_i] += 1
            desired[target.room_id] = ints[target_i]

    return desired


# ─────────────────────────────────────────────────────────────────────
# Greedy 선택 + fallback
# ─────────────────────────────────────────────────────────────────────


def _build_candidate_pool(
    rooms: list[RoomGeometry],
    scale: float,
    *,
    prefer_wall: bool,
    extra_grid_tier: int | None = None,
) -> dict[str, list[Candidate]]:
    """방별 후보 풀 생성. corner + centroid + (optional) grid tier.

    Returns:
        ``{room_id: [Candidate sorted desc by (s_corner+s_wall)]}``
    """
    pool: dict[str, list[Candidate]] = {}
    for room in rooms:
        z_m = room.height_m
        triples: list[tuple[float, float, str]] = []
        triples.extend(_corner_candidates(room, scale))
        c = _centroid_candidate(room)
        if c is not None:
            triples.append(c)
        if extra_grid_tier is not None:
            triples.extend(_grid_candidates(room, extra_grid_tier))

        # dedupe: round(x, y, 3) + origin 우선순위 corner > centroid > grid
        seen: dict[tuple[int, int], Candidate] = {}
        cands_for_room: list[Candidate] = []
        for x_px, y_px, origin in triples:
            s_c = _score_corner(x_px, y_px, room, scale)
            s_w = _score_wall_ceiling(x_px, y_px, room, scale, prefer_wall=prefer_wall)
            cand = Candidate(
                room=room,
                x_px=float(x_px),
                y_px=float(y_px),
                z_m=float(z_m),
                origin_type=origin,  # type: ignore[arg-type]
                s_corner=s_c,
                s_wall=s_w,
            )
            key = (int(round(x_px * 1000)), int(round(y_px * 1000)))
            existing = seen.get(key)
            if existing is None or ORIGIN_TYPE_PRIORITY[origin] < ORIGIN_TYPE_PRIORITY[existing.origin_type]:
                seen[key] = cand

        cands_for_room = list(seen.values())
        cands_for_room.sort(
            key=lambda c: (
                -(c.s_corner + c.s_wall),
                ORIGIN_TYPE_PRIORITY[c.origin_type],
                round(c.x_px, 6),
                round(c.y_px, 6),
            )
        )
        pool[room.room_id] = cands_for_room
    return pool


def _greedy_pick(
    pool: dict[str, list[Candidate]],
    desired_n: dict[str, int],
    must_include_classes: set[str],
    rooms: list[RoomGeometry],
    *,
    d_floor_m: float,
    scale: float,
    existing_positions_m: list[tuple[float, float]] | None = None,
) -> list[Candidate]:
    """deterministic greedy 선택.

    - must_include class 방부터 우선 1개 확보
    - 이후 desired_n 채우기
    - d_floor 위반 후보는 reject (``existing_positions_m`` 도 함께 검증)
    """
    selected: list[Candidate] = []
    selected_xy_m: list[tuple[float, float]] = list(existing_positions_m or [])
    assigned: dict[str, int] = {r.room_id: 0 for r in rooms}

    def _violates(cand: Candidate) -> bool:
        if d_floor_m <= 0:
            return False
        cx_m = cand.x_px * scale
        cy_m = cand.y_px * scale
        for sx, sy in selected_xy_m:
            if (cx_m - sx) ** 2 + (cy_m - sy) ** 2 < d_floor_m ** 2:
                return True
        return False

    def _pick_from_room(room_id: str) -> bool:
        for cand in pool[room_id]:
            if _violates(cand):
                continue
            # 이미 같은 좌표가 선택돼 있으면 skip
            if any(
                abs(s.x_px - cand.x_px) < 1e-6 and abs(s.y_px - cand.y_px) < 1e-6 and s.room.room_id == cand.room.room_id
                for s in selected
            ):
                continue
            selected.append(cand)
            selected_xy_m.append((cand.x_px * scale, cand.y_px * scale))
            assigned[room_id] += 1
            # 사용한 후보는 풀에서 제거
            pool[room_id] = [c for c in pool[room_id] if not (
                abs(c.x_px - cand.x_px) < 1e-6 and abs(c.y_px - cand.y_px) < 1e-6
            )]
            return True
        return False

    # must_include 우선 (room_id deterministic 순서)
    must_room_ids = sorted(
        [r.room_id for r in rooms if r.class_name in must_include_classes]
    )
    # must class 의 첫 방에만 강제 ≥ 1
    handled_classes: set[str] = set()
    for rid in must_room_ids:
        room = next(r for r in rooms if r.room_id == rid)
        if room.class_name in handled_classes:
            continue
        if _pick_from_room(rid):
            handled_classes.add(room.class_name)

    # 나머지 desired 채우기 — desired_n 큰 방, room_id 순
    iter_order = sorted(
        [r.room_id for r in rooms],
        key=lambda rid: (-desired_n.get(rid, 0), rid),
    )
    progress = True
    while progress:
        progress = False
        for rid in iter_order:
            if assigned[rid] >= desired_n.get(rid, 0):
                continue
            if _pick_from_room(rid):
                progress = True

    return selected


def _greedy_with_fallback(
    geometry: LayoutGeometry,
    constraint: LayoutConstraint,
    n_nodes: int,
) -> tuple[list[Candidate], dict[str, int], list[str]]:
    """greedy + grid fallback chain.

    Returns:
        (selected, desired_n, warnings_collected)

    Raises:
        M6InsufficientGeometryError: fallback 모두 시도 후에도 N 미만.
    """
    warnings: list[str] = []
    excluded = set(constraint.exclude_rooms)
    must = set(constraint.must_include_rooms)
    rooms = [r for r in geometry.rooms if r.class_name not in excluded]
    if not rooms:
        # _resolve_constraint 에서 사전 차단되지만 안전 net
        raise M6InvalidInputError("exclude_rooms 적용 후 usable room 0")

    desired_n = _compute_desired_n_per_room(tuple(rooms), n_nodes, must)

    d_floor = float(constraint.min_distance_m)
    scale = geometry.scale_m_per_px

    # tier 0 — corner + centroid only
    pool = _build_candidate_pool(rooms, scale, prefer_wall=constraint.prefer_wall)
    selected = _greedy_pick(
        pool, dict(desired_n), must, rooms, d_floor_m=d_floor, scale=scale
    )

    # fallback grid tier — 후보 부족 시 grid 추가
    for tier_i, n_per_side in enumerate(GRID_FALLBACK_TIERS, start=1):
        if len(selected) >= n_nodes:
            break
        warnings.append(
            f"fallback tier {tier_i}: grid {n_per_side}×{n_per_side} 추가 후보 생성"
        )
        pool_tier = _build_candidate_pool(
            rooms, scale, prefer_wall=constraint.prefer_wall, extra_grid_tier=n_per_side
        )
        # 이미 선택된 좌표는 pool 에서 제외
        sel_keys = {(s.room.room_id, round(s.x_px, 6), round(s.y_px, 6)) for s in selected}
        for rid in pool_tier:
            pool_tier[rid] = [
                c for c in pool_tier[rid]
                if (rid, round(c.x_px, 6), round(c.y_px, 6)) not in sel_keys
            ]
        # desired 보정 — 이미 채워진 만큼 차감
        remaining_desired = {rid: max(0, desired_n.get(rid, 0)) for rid in desired_n}
        for s in selected:
            remaining_desired[s.room.room_id] = max(0, remaining_desired[s.room.room_id] - 1)
        # 모자란 만큼 desired 재조정 — 부족분을 area 큰 방에 분배
        shortage = n_nodes - len(selected)
        if shortage > 0 and not any(remaining_desired.values()):
            # 모든 desired 가 0 이지만 N 미달 — 큰 방부터 +1
            order = sorted(
                rooms, key=lambda r: (-r.area_m2, r.room_id)
            )
            for r in order:
                if shortage <= 0:
                    break
                remaining_desired[r.room_id] += 1
                shortage -= 1

        new_selected = _greedy_pick(
            pool_tier,
            remaining_desired,
            set(),  # must_include 는 이미 처리됨
            rooms,
            d_floor_m=d_floor,
            scale=scale,
            existing_positions_m=[
                (s.x_px * scale, s.y_px * scale) for s in selected
            ],
        )
        # 중복 제거 후 추가
        for cand in new_selected:
            key = (cand.room.room_id, round(cand.x_px, 6), round(cand.y_px, 6))
            if key not in sel_keys:
                selected.append(cand)
                sel_keys.add(key)
                if len(selected) >= n_nodes:
                    break

    if len(selected) < n_nodes:
        raise M6InsufficientGeometryError(
            f"후보 부족 — N={n_nodes} 요청, 최종 selected={len(selected)}. "
            f"grid fallback {GRID_FALLBACK_TIERS} 모두 시도. "
            f"폴리곤 면적·d_floor={d_floor}m 조합을 검토하라."
        )

    # N 초과 시 (fallback 더미가 추가된 경우) total_score top-N 으로 트리밍은
    # rank 단계에서 자연 처리. 현재까지 selected 가 N 이하면 그대로.
    selected = selected[:n_nodes]
    return selected, desired_n, warnings


# ─────────────────────────────────────────────────────────────────────
# mount_surface 결정
# ─────────────────────────────────────────────────────────────────────


def _decide_mount_surface(
    s_corner: float,
    s_wall: float,
    origin_type: str,
    *,
    prefer_ceiling: bool,
    prefer_wall: bool,
) -> str:
    """final_Design_DOC §9 5분기. entrance 라벨은 5-5a 미사용."""
    if prefer_ceiling and not prefer_wall:
        return "ceiling_corner" if s_corner >= CORNER_HIGH_THRESHOLD else "ceiling_center"
    if prefer_wall and not prefer_ceiling:
        return "wall_corner" if s_corner >= CORNER_HIGH_THRESHOLD else "wall_center"
    if origin_type == "corner" and s_wall >= WALL_NEAR_THRESHOLD:
        return "wall_corner"
    if origin_type == "corner":
        return "ceiling_corner"
    if s_wall >= WALL_NEAR_THRESHOLD:
        return "wall_center"
    return "ceiling_center"


# ─────────────────────────────────────────────────────────────────────
# 출력 breakdown 매핑 (handoff intent ← internal heuristic)
# ─────────────────────────────────────────────────────────────────────


def _build_output_breakdown(
    *,
    s_corner: float,
    s_wall: float,
    s_link: float,
    s_spacing: float,
    s_room: float,
) -> dict[str, float]:
    """internal 5 휴리스틱 → handoff intent 5 키 매핑.

    매핑 정의:

    * ``coverage`` ← ``s_room`` (방 우선순위가 cover 신호의 1차 prior).
    * ``link_diversity`` ← ``s_link`` (1:1).
    * ``obstacle_risk`` ← ``s_spacing`` ("avoidance score" 의미 — 높을수록
      간격이 넉넉해 risk 낮음. 5-5a 는 wall topology / 가구 obstacle 입력
      channel 이 없어 spacing 을 obstacle 의 단일 proxy 로 사용한다).
    * ``install_practicality`` ← mean(``s_corner``, ``s_wall``) — 코너 +
      벽천장은 ESP32 설치 현실성의 1차 신호.
    * ``room_priority`` ← ``s_room`` (1:1).

    값은 모두 [0, 1]. higher = better 컨벤션.
    """
    return {
        "coverage": float(s_room),
        "link_diversity": float(s_link),
        "obstacle_risk": float(s_spacing),
        "install_practicality": float(0.5 * (s_corner + s_wall)),
        "room_priority": float(s_room),
    }


def _total_score(
    *,
    s_corner: float,
    s_wall: float,
    s_link: float,
    s_spacing: float,
    s_room: float,
) -> float:
    """weighted sum (final_Design_DOC §7 가중치)."""
    return float(
        HEURISTIC_WEIGHTS["corner"] * s_corner
        + HEURISTIC_WEIGHTS["wall_ceiling"] * s_wall
        + HEURISTIC_WEIGHTS["link_diversity"] * s_link
        + HEURISTIC_WEIGHTS["min_spacing"] * s_spacing
        + HEURISTIC_WEIGHTS["room_priority"] * s_room
    )


# ─────────────────────────────────────────────────────────────────────
# Reasoning_kr 생성
# ─────────────────────────────────────────────────────────────────────


def _reasoning_kr(
    cand: Candidate,
    *,
    s_link: float,
    s_spacing: float,
    s_room: float,
    surface: str,
    desired_n: int,
    actual_n: int,
) -> str:
    """사람이 읽는 추천 근거. 길이 약 60~120자."""
    return (
        f"{cand.room.class_name} "
        f"({cand.origin_type}, surface={surface}). "
        f"corner={cand.s_corner:.2f}, wall={cand.s_wall:.2f}, "
        f"link_div={s_link:.2f}, spacing={s_spacing:.2f}, "
        f"room_prio={s_room:.2f} (desired={desired_n}/actual={actual_n})"
    )


# ─────────────────────────────────────────────────────────────────────
# Public entry
# ─────────────────────────────────────────────────────────────────────


def recommend(request: LayoutRecommendationRequest) -> LayoutRecommendation:
    """룰 기반 Layout 추천 entry (5-5a).

    Args:
        request: 정식 입력 DTO.

    Returns:
        ``LayoutRecommendation`` — 정확히 ``request.n_nodes`` 개,
        ``rank == 1..N``. ``algorithm_used == "rule_based"``,
        ``alternatives == []`` (5-5a slice).

    Raises:
        M6InvalidInputError: 입력 계약 위반.
        M6InsufficientGeometryError: 후보 부족으로 N 보장 불가.
        M6AlgorithmError: 알고리즘 내부 결함.

    본 구현은 *rule/optimization smoke* 수준이며 supervised CSI training
    data 또는 M1/M3 학습 출력에 의존하지 않는다.
    """
    t0 = perf_counter()

    if request.algorithm != "rule_based":
        raise M6InvalidInputError(
            f"algorithm={request.algorithm!r} 미지원. 5-5a 는 'rule_based' 만 구현."
        )

    geometry = _build_geometry(request)
    constraint, warnings = _resolve_constraint(request.constraint, geometry)

    selected, desired_n, fallback_warnings = _greedy_with_fallback(
        geometry, constraint, request.n_nodes
    )
    warnings.extend(fallback_warnings)

    if len(selected) != request.n_nodes:
        raise M6AlgorithmError(
            f"selected={len(selected)} != n_nodes={request.n_nodes} (post-fallback)"
        )

    # layout-level 점수 (H3, H4)
    scale = geometry.scale_m_per_px
    positions_m = np.asarray(
        [(c.x_px * scale, c.y_px * scale) for c in selected], dtype=np.float64
    )
    s_link = _score_link_diversity(positions_m)
    s_spacing = _score_min_spacing(positions_m, float(constraint.min_distance_m))

    # spacing hard-constraint 사후 검증 (final_Design_DOC §6.4)
    if constraint.min_distance_m > 0 and request.n_nodes >= 2:
        diffs = positions_m[:, None, :] - positions_m[None, :, :]
        dist = np.sqrt((diffs * diffs).sum(axis=-1))
        iu = np.triu_indices(request.n_nodes, k=1)
        if dist[iu].size > 0 and dist[iu].min() < constraint.min_distance_m - 1e-6:
            raise M6AlgorithmError(
                f"min_spacing hard constraint 위반 — "
                f"min={float(dist[iu].min()):.4f} < {constraint.min_distance_m}"
            )

    # H5 — 방별 desired vs actual
    actual_per_room: dict[str, int] = {}
    for c in selected:
        actual_per_room[c.room.room_id] = actual_per_room.get(c.room.room_id, 0) + 1

    # NodeRecommendation 빌드 + total_score 정렬 → rank
    nodes_pre: list[tuple[float, NodeRecommendation, str]] = []
    for c in selected:
        actual_n = actual_per_room[c.room.room_id]
        d_n = desired_n.get(c.room.room_id, 0)
        s_room = _score_room_priority(c.room.class_name, d_n, actual_n)

        breakdown = _build_output_breakdown(
            s_corner=c.s_corner,
            s_wall=c.s_wall,
            s_link=s_link,
            s_spacing=s_spacing,
            s_room=s_room,
        )
        total = float(np.clip(
            _total_score(
                s_corner=c.s_corner,
                s_wall=c.s_wall,
                s_link=s_link,
                s_spacing=s_spacing,
                s_room=s_room,
            ),
            0.0,
            1.0,
        ))

        surface = _decide_mount_surface(
            c.s_corner,
            c.s_wall,
            c.origin_type,
            prefer_ceiling=constraint.prefer_ceiling,
            prefer_wall=constraint.prefer_wall,
        )

        x_m = c.x_px * scale
        y_m = c.y_px * scale
        z_m = c.z_m

        node = NodeRecommendation(
            rank=1,  # 후 정렬 시 재부여
            position_m=(float(x_m), float(y_m), float(z_m)),
            room_id=c.room.room_id,
            mount_surface=surface,  # type: ignore[arg-type]
            total_score=total,
            score_breakdown=breakdown,
            reasoning_kr=_reasoning_kr(
                c,
                s_link=s_link,
                s_spacing=s_spacing,
                s_room=s_room,
                surface=surface,
                desired_n=d_n,
                actual_n=actual_n,
            ),
        )
        nodes_pre.append((total, node, c.room.room_id))

    # deterministic sort: total desc, room_id asc, rank tiebreaker by position
    nodes_pre.sort(
        key=lambda t: (
            -t[0],
            t[2],
            round(t[1].position_m[0], 6),
            round(t[1].position_m[1], 6),
        )
    )
    nodes: list[NodeRecommendation] = []
    for i, (_, node, _rid) in enumerate(nodes_pre, start=1):
        nodes.append(node.model_copy(update={"rank": i}))

    # overall_score / overall_score_breakdown — 평균
    overall_score = float(np.mean([n.total_score for n in nodes]))
    overall_breakdown = {
        k: float(np.mean([n.score_breakdown[k] for n in nodes]))
        for k in OUTPUT_BREAKDOWN_KEYS
    }

    proc_sec = perf_counter() - t0

    rec = LayoutRecommendation(
        request_id=request.request_id,
        building_id=request.building_id,
        floor_number=request.floor_number,
        n_nodes_requested=request.n_nodes,
        recommendations=nodes,
        overall_score=float(np.clip(overall_score, 0.0, 1.0)),
        overall_score_breakdown=overall_breakdown,
        alternatives=[],  # rule_based 5-5a slice — 단일 결과
        algorithm_used="rule_based",
        processing_time_sec=float(max(0.0, proc_sec)),
        warnings=warnings,
    )
    return rec


# ─────────────────────────────────────────────────────────────────────
# fixture 로더 (tests / synthetic)
# ─────────────────────────────────────────────────────────────────────


def load_polygon_fixture(path: str) -> dict:
    """JSON polygon fixture 로더."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


__all__ = [
    # 상수
    "HEURISTIC_KEYS",
    "OUTPUT_BREAKDOWN_KEYS",
    "HEURISTIC_WEIGHTS",
    "DEFAULT_HEIGHT_M",
    "SEMANTIC_FACTORS",
    "DEFAULT_MIN_DISTANCE_M",
    "CORNER_OFFSET_M",
    "GRID_FALLBACK_TIERS",
    # 에러
    "M6Error",
    "M6InvalidInputError",
    "M6InsufficientGeometryError",
    "M6AlgorithmError",
    # 내부 dataclass
    "RoomGeometry",
    "Candidate",
    "LayoutGeometry",
    # entry
    "recommend",
    "load_polygon_fixture",
    # DTO 재경유
    "LayoutRecommendation",
    "NodeRecommendation",
    "LayoutRecommendationRequest",
    "LayoutConstraint",
]
