"""5-18 (S14P31A206-516) — floorplan_polygon_v2 zones[].points 직선화 후처리.

본 모듈은 ``M4Pipeline.process()`` 가 반환하는 ``floorplan_polygon_v2``
dict 의 ``zones[*].points`` 를 다음 6 단계로 후처리한다.

  (1) dedup            : 인접/마지막↔첫 vertex 의 near-duplicate 제거
  (2) merge_short_edges: 길이 < min_edge_length 인 edge 의 vertex 흡수
  (3) drop_collinear   : 거의 일직선상 vertex (각도 차이 < threshold) 제거
  (4) hv_snap          : edge 가 0/90/180/270 ±snap_deg 안이면 수평/수직 정렬
  (5) self-intersection: 비인접 edge 쌍 segment intersection 검사
  (6) area_drift       : shoelace area 변화율 임계 초과 검사

design 정책 (design DOC §1.2 / §3 강제):

  - ``schemaVersion`` = ``"floorplan_polygon_v2"`` 그대로 유지
  - ``zones[*].points`` 만 변경. 다른 zone 필드 / ``rawPreview`` 그대로
  - production payload 에 ``pointsOriginal`` / ``refineSource`` 등 신규 키 0
  - 입력 dict mutate 0 (얕은 복사 후 새 dict 반환)
  - zone-level fallback only — 한 polygon 실패가 전체 payload 실패가 되면 안 됨
  - 신규 dependency 0 (pure Python geometry)

design DOC §2.1 default 값 — RefineConfig 외부 주입 가능.
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Literal


log = logging.getLogger(__name__)


SCHEMA_VERSION_V2 = "floorplan_polygon_v2"

Point = list[float]   # [x, y]


# ─────────────────────────────────────────────────────────────────────────────
# 1. 설정 및 결과 데이터 모델
# ─────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class RefineConfig:
    """polygon refinement 파라미터.

    default 값 근거 (design DOC §2.1):
      - dedup_eps=1.0px / min_edge_length=2.0px : 5-12 polygon JSON 실측 wiggling 1~3 px
      - collinear_angle_deg=5° / snap_angle_deg=5° : 도면 출력·스캔 0~5° 오차 일반
      - area_drift_max=0.05 (5%) : final_Design_DOC §6.5 wall IoU 기준 정합
      - min_vertex_count=3 : polygon 정의 최소
    """
    dedup_eps:           float = 1.0
    min_edge_length:     float = 2.0
    collinear_angle_deg: float = 5.0
    snap_angle_deg:      float = 5.0
    area_drift_max:      float = 0.05
    min_vertex_count:    int   = 3


DEFAULT_CONFIG = RefineConfig()


@dataclass(frozen=True)
class RefineResult:
    """단일 zone refinement 결과.

    source:
      - "rectified" : 후처리 성공
      - "fallback"  : 후처리 단계 중 실패 → 원본 points 반환
      - "noop"      : 입력 자체가 후처리 대상 아님 (vertex 부족, empty 등)
    """
    points: list[Point]
    source: Literal["rectified", "fallback", "noop"]
    reason: str | None = None


# ─────────────────────────────────────────────────────────────────────────────
# 2. 기하 유틸 (pure Python, 신규 dep 0)
# ─────────────────────────────────────────────────────────────────────────────


def _to_xy(p: object) -> tuple[float, float]:
    """다양한 입력 타입 (list/tuple/숫자 쌍) → (float, float).

    유효하지 않으면 ValueError. 호출자가 Point 단위 검증.
    """
    if not isinstance(p, (list, tuple)) or len(p) < 2:
        raise ValueError(f"invalid point: {p!r}")
    x, y = p[0], p[1]
    return float(x), float(y)


def _normalize_points(points: object) -> list[Point]:
    """입력을 list[[float, float]] 으로 변환. 잘못된 점은 ValueError."""
    if not isinstance(points, (list, tuple)):
        raise ValueError(f"points must be list, got {type(points).__name__}")
    out: list[Point] = []
    for raw in points:
        x, y = _to_xy(raw)
        out.append([x, y])
    return out


def _dist(a: Point, b: Point) -> float:
    dx = a[0] - b[0]
    dy = a[1] - b[1]
    return math.hypot(dx, dy)


def _polygon_area(points: list[Point]) -> float:
    """shoelace formula. 부호는 ring 방향에 따라 ± — 절대값 반환."""
    n = len(points)
    if n < 3:
        return 0.0
    s = 0.0
    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return abs(s) * 0.5


def _orientation(p: Point, q: Point, r: Point) -> int:
    """3 점의 orientation. 0=collinear, 1=CW, 2=CCW."""
    val = (q[1] - p[1]) * (r[0] - q[0]) - (q[0] - p[0]) * (r[1] - q[1])
    if val == 0:
        return 0
    return 1 if val > 0 else 2


def _on_segment(p: Point, q: Point, r: Point) -> bool:
    """q 가 colinear 한 (p,r) segment 의 bbox 안인지."""
    return (
        min(p[0], r[0]) <= q[0] <= max(p[0], r[0])
        and min(p[1], r[1]) <= q[1] <= max(p[1], r[1])
    )


def _segments_intersect(p1: Point, p2: Point, p3: Point, p4: Point) -> bool:
    """두 segment (p1,p2) vs (p3,p4) 의 proper / improper intersection."""
    o1 = _orientation(p1, p2, p3)
    o2 = _orientation(p1, p2, p4)
    o3 = _orientation(p3, p4, p1)
    o4 = _orientation(p3, p4, p2)
    if o1 != o2 and o3 != o4:
        return True
    if o1 == 0 and _on_segment(p1, p3, p2):
        return True
    if o2 == 0 and _on_segment(p1, p4, p2):
        return True
    if o3 == 0 and _on_segment(p3, p1, p4):
        return True
    if o4 == 0 and _on_segment(p3, p2, p4):
        return True
    return False


def _has_self_intersection(points: list[Point]) -> bool:
    """비인접 edge 쌍 self-intersection 검사. O(n²) — n 보통 4~50.

    인접 edge (i, i+1) 와 (i+1, i+2) 는 공유 vertex 가 있어 intersect 정의상
    참이지만 self-intersection 으로 분류하지 않음 — 그래서 j ≠ i, i±1 조건.
    """
    n = len(points)
    if n < 4:
        return False
    for i in range(n):
        a1 = points[i]
        a2 = points[(i + 1) % n]
        # j 시작은 i+2, 끝은 n-1 (마지막 edge 와 첫 edge 인접 처리)
        for j in range(i + 2, n):
            # 마지막 edge 와 첫 edge 인접 — skip
            if i == 0 and j == n - 1:
                continue
            b1 = points[j]
            b2 = points[(j + 1) % n]
            if _segments_intersect(a1, a2, b1, b2):
                return True
    return False


# ─────────────────────────────────────────────────────────────────────────────
# 3. 후처리 단계
# ─────────────────────────────────────────────────────────────────────────────


def _dedup(points: list[Point], eps: float) -> list[Point]:
    """인접 / 마지막↔첫 vertex 의 near-duplicate 제거.

    eps == 0 이거나 입력이 작은 경우 그대로 반환.
    """
    if eps <= 0 or len(points) < 2:
        return list(points)
    out: list[Point] = [list(points[0])]
    for p in points[1:]:
        if _dist(out[-1], p) >= eps:
            out.append(list(p))
    # closed polygon 마지막 ↔ 첫 vertex
    if len(out) > 1 and _dist(out[0], out[-1]) < eps:
        out.pop()
    return out


def _merge_short_edges(points: list[Point], min_len: float) -> list[Point]:
    """길이 < min_len 인 edge 의 두 vertex 를 평균으로 병합 (vertex 1 개 제거).

    반복 적용 — 한 번 병합 후 새로 생긴 짧은 edge 도 제거.
    결과 vertex 가 너무 적으면 그대로 반환 (호출자가 fallback 판단).
    """
    if min_len <= 0:
        return list(points)

    work = [list(p) for p in points]
    changed = True
    while changed and len(work) >= 3:
        changed = False
        n = len(work)
        for i in range(n):
            j = (i + 1) % n
            if _dist(work[i], work[j]) < min_len:
                merged = [(work[i][0] + work[j][0]) * 0.5,
                          (work[i][1] + work[j][1]) * 0.5]
                # i 와 j 둘 중 더 작은 인덱스를 평균으로 갱신, 다른 하나 제거
                if j == 0:
                    work[0] = merged
                    work.pop(i)
                else:
                    work[i] = merged
                    work.pop(j)
                changed = True
                break
    return work


def _drop_collinear(points: list[Point], angle_deg: float) -> list[Point]:
    """일직선상 vertex 제거.

    각도 차이가 angle_deg 미만이면 P_i 제거. ring 모듈러 순회.
    반복 적용 — 한 번 drop 후 새로 collinear 된 vertex 도 제거.
    """
    if angle_deg <= 0:
        return list(points)

    work = [list(p) for p in points]
    threshold_rad = math.radians(angle_deg)
    changed = True
    while changed and len(work) >= 3:
        changed = False
        n = len(work)
        for i in range(n):
            prev_p = work[i - 1]
            cur_p  = work[i]
            next_p = work[(i + 1) % n]
            v1x, v1y = cur_p[0] - prev_p[0], cur_p[1] - prev_p[1]
            v2x, v2y = next_p[0] - cur_p[0], next_p[1] - cur_p[1]
            # zero-length edge 방어 (이미 dedup/merge 후라 드물지만)
            if (v1x == 0 and v1y == 0) or (v2x == 0 and v2y == 0):
                # 동일 점 → 제거
                work.pop(i)
                changed = True
                break
            ang1 = math.atan2(v1y, v1x)
            ang2 = math.atan2(v2y, v2x)
            diff = abs(ang1 - ang2)
            if diff > math.pi:
                diff = 2 * math.pi - diff
            if diff < threshold_rad:
                work.pop(i)
                changed = True
                break
    return work


def _hv_snap(points: list[Point], snap_deg: float) -> list[Point]:
    """edge 가 0/90/180/270 ±snap_deg 안이면 수평/수직 정렬.

    수평 정렬: 두 vertex 의 y 를 평균으로.
    수직 정렬: 두 vertex 의 x 를 평균으로.
    """
    if snap_deg <= 0 or len(points) < 2:
        return list(points)

    work = [list(p) for p in points]
    n = len(work)
    snap_rad = math.radians(snap_deg)
    half_pi  = math.pi * 0.5

    for i in range(n):
        j = (i + 1) % n
        a = work[i]
        b = work[j]
        dx = b[0] - a[0]
        dy = b[1] - a[1]
        if dx == 0 and dy == 0:
            continue
        ang = math.atan2(dy, dx)
        # 0 / ±π 부근 → 수평
        if abs(ang) < snap_rad or abs(abs(ang) - math.pi) < snap_rad:
            mid_y = (a[1] + b[1]) * 0.5
            work[i][1] = mid_y
            work[j][1] = mid_y
        # ±π/2 부근 → 수직
        elif abs(abs(ang) - half_pi) < snap_rad:
            mid_x = (a[0] + b[0]) * 0.5
            work[i][0] = mid_x
            work[j][0] = mid_x
    return work


# ─────────────────────────────────────────────────────────────────────────────
# 4. zone-level refinement
# ─────────────────────────────────────────────────────────────────────────────


def refine_zone_points(
    raw_points: object,
    config: RefineConfig | None = None,
) -> RefineResult:
    """단일 zone 의 points 후처리.

    fallback 트리거 우선순위 (design DOC §3):
      1. 입력 자체 vertex < min_vertex_count    → no-op (원본 그대로)
      2. 단계 (2)/(3) 후 vertex < min_vertex_count → fallback
      3. self-intersection 발생                 → fallback
      4. area drift > area_drift_max            → fallback
      5. 알고리즘 예외                            → fallback + log warning
    """
    cfg = config or DEFAULT_CONFIG

    # 입력 정규화 (잘못된 형식이면 noop fallback)
    try:
        original = _normalize_points(raw_points)
    except Exception as exc:  # noqa: BLE001
        log.info("polygon refine noop: invalid points (%s)", exc)
        # 원본을 그대로 통과 — input mutate 0 보장 위해 원본 그대로 반환
        return RefineResult(
            points=list(raw_points) if isinstance(raw_points, list) else [],
            source="noop",
            reason=f"invalid points: {exc}",
        )

    if len(original) < cfg.min_vertex_count:
        return RefineResult(
            points=[list(p) for p in original],
            source="noop",
            reason="vertex count < min_vertex_count",
        )

    try:
        # 1. dedup
        p1 = _dedup(original, cfg.dedup_eps)
        if len(p1) < cfg.min_vertex_count:
            return _fallback(original, "vertex<min after dedup")

        # 2. merge short edges
        p2 = _merge_short_edges(p1, cfg.min_edge_length)
        if len(p2) < cfg.min_vertex_count:
            return _fallback(original, "vertex<min after merge_short_edges")

        # 3. drop collinear
        p3 = _drop_collinear(p2, cfg.collinear_angle_deg)
        if len(p3) < cfg.min_vertex_count:
            return _fallback(original, "vertex<min after drop_collinear")

        # 4. HV snap
        p4 = _hv_snap(p3, cfg.snap_angle_deg)
        if len(p4) < cfg.min_vertex_count:
            return _fallback(original, "vertex<min after hv_snap")

        # 5. self-intersection
        if _has_self_intersection(p4):
            return _fallback(original, "self-intersection")

        # 6. area drift
        area_before = _polygon_area(original)
        area_after  = _polygon_area(p4)
        if area_before <= 0:
            return _fallback(original, "degenerate area_before<=0")
        drift = abs(1.0 - area_after / area_before)
        if drift > cfg.area_drift_max:
            return _fallback(original, f"area_drift={drift:.3f}>max")

    except Exception as exc:  # noqa: BLE001
        log.warning("polygon refine exception, fallback: %s", exc)
        return _fallback(original, f"exception:{type(exc).__name__}")

    return RefineResult(points=p4, source="rectified", reason=None)


def _fallback(original: list[Point], reason: str) -> RefineResult:
    log.info("polygon refine fallback: %s", reason)
    return RefineResult(
        points=[list(p) for p in original],
        source="fallback",
        reason=reason,
    )


# ─────────────────────────────────────────────────────────────────────────────
# 5. polygon_json 전체 refinement
# ─────────────────────────────────────────────────────────────────────────────


def refine_polygon_json(
    polygon_json: object,
    config: RefineConfig | None = None,
) -> dict:
    """floorplan_polygon_v2 dict → 후처리된 새 dict.

    입력 dict 는 mutate 하지 않는다. zones[*] 도 새 dict 로 재구성하며
    points 만 갱신. 다른 모든 zone 필드 / top-level 필드 / rawPreview 보존.

    No-op 케이스 (입력 그대로 새 dict 로 반환):
      - dict 가 아닌 경우
      - schemaVersion 이 floorplan_polygon_v2 가 아닌 경우
      - zones 가 list 가 아닌 경우

    fallback 은 zone-level only — 한 polygon 의 fallback 이 전체 payload 의
    실패가 되지 않는다 (해당 zone 만 원본 points 보존).

    Production 추가 키 0 정책:
      - rectified / fallback / noop 어떤 결과여도 zones[*] 의 keys 집합은
        입력 zones[*] 와 동일.
      - refineSource / pointsOriginal 같은 trace 키는 production payload 에
        포함되지 않는다 (design DOC §1.2 강제).
    """
    cfg = config or DEFAULT_CONFIG

    # No-op 케이스 — 입력 그대로 반환 (identity 보존, mutation 0)
    # rectifier 가 처리하지 않는 입력은 host pipeline 의 기존 fallback (5-13d
    # dict path 등) 과 정합 위해 dict identity 를 그대로 노출한다. rectifier
    # 자체가 mutation 을 하지 않으므로 identity 보존이 안전.
    if not isinstance(polygon_json, dict):
        return polygon_json  # type: ignore[return-value]
    if polygon_json.get("schemaVersion") != SCHEMA_VERSION_V2:
        return polygon_json
    zones = polygon_json.get("zones")
    if not isinstance(zones, list):
        return polygon_json

    new_zones: list[dict] = []
    for zone in zones:
        if not isinstance(zone, dict):
            new_zones.append(zone)
            continue
        new_zone = dict(zone)   # 얕은 복사 — input zone dict mutate 0
        if "points" in new_zone:
            result = refine_zone_points(new_zone["points"], cfg)
            new_zone["points"] = result.points
        new_zones.append(new_zone)

    new_pj = dict(polygon_json)   # top-level 얕은 복사
    new_pj["zones"] = new_zones
    return new_pj
