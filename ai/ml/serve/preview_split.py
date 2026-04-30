"""5-4.3 Sub-region detection (anchor + whitespace fallback).

알고리즘:
  A — SPA anchor-based deterministic clustering (1차)
      anchor priority: living_room → kitchen → entrance → bathroom
      anchor count = region 수, numpy.argmin nearest neighbor
  C — Whitespace projection fallback (1차원, 가로 또는 세로)
  최종 — single_region (모두 실패 시)

추가 dependency 0 (numpy + cv2 + 기존 모듈만).
"""
from __future__ import annotations

import cv2
import numpy as np


ANCHOR_PRIORITY: tuple[str, ...] = (
    "living_room",
    "kitchen",
    "entrance",
    "bathroom",
)
ANCHOR_MIN_COUNT: int = 2
DEFAULT_PADDING_RATIO: float = 0.02   # 이미지 dim의 2%
WHITESPACE_GAP_RATIO: float = 0.05    # 5% 이상 빈 공간이면 분할 후보
WHITESPACE_THRESHOLD_RATIO: float = 0.05   # profile 최댓값의 5% 이하 = 빈 공간


# ---------------------------------------------------------------------
# 헬퍼
# ---------------------------------------------------------------------

def _polygon_centroid(points: list[list[int]]) -> tuple[float, float]:
    arr = np.array(points, dtype=np.float64)
    return (float(arr[:, 0].mean()), float(arr[:, 1].mean()))


def _bbox_from_points(points: np.ndarray) -> list[float]:
    """점 집합 → [x_min, y_min, x_max, y_max] (clamp 전)."""
    return [
        float(points[:, 0].min()),
        float(points[:, 1].min()),
        float(points[:, 0].max()),
        float(points[:, 1].max()),
    ]


def _pad_bbox(bbox: list[float], image_w: int, image_h: int, ratio: float = DEFAULT_PADDING_RATIO) -> list[float]:
    """bbox padding + 이미지 경계 clamp."""
    pad_x = image_w * ratio
    pad_y = image_h * ratio
    x_min, y_min, x_max, y_max = bbox
    return [
        max(0.0, x_min - pad_x),
        max(0.0, y_min - pad_y),
        min(float(image_w), x_max + pad_x),
        min(float(image_h), y_max + pad_y),
    ]


def _clamp_bbox(bbox: list[float], image_w: int, image_h: int) -> list[float]:
    """bbox를 이미지 경계 안으로 clamp (padding 없이)."""
    x_min, y_min, x_max, y_max = bbox
    return [
        max(0.0, x_min),
        max(0.0, y_min),
        min(float(image_w), x_max),
        min(float(image_h), y_max),
    ]


def sort_bboxes_reading_order(bboxes: list[list[float]], image_h: int) -> list[int]:
    """top-to-bottom, left-to-right 정렬 인덱스 반환.

    y_min을 bin 단위로 row 그룹핑 → row 내 x_min 순.
    bin_size = image_h * 10% (preview 양식 기준 충분히 큰 row 분리).
    """
    if not bboxes:
        return []
    bin_size = max(20.0, image_h * 0.10)
    indexed = list(enumerate(bboxes))
    indexed.sort(key=lambda iv: (int(iv[1][1] // bin_size), iv[1][0]))
    return [i for i, _ in indexed]


# ---------------------------------------------------------------------
# 알고리즘 A — SPA anchor clustering
# ---------------------------------------------------------------------

def split_by_anchor(
    spa_polygons: list[dict],
    *,
    anchor_priority: tuple[str, ...] = ANCHOR_PRIORITY,
    min_count: int = ANCHOR_MIN_COUNT,
) -> tuple[list[list[float]], str] | None:
    """SPA anchor centroid를 기반으로 region cluster 생성.

    1차 cluster bbox는 SPA polygon만 기준 — 2-pass 후 재계산은 caller(pipeline)에서.
    실패 (anchor 없음 또는 count < min_count) 시 None 반환.

    반환: (bboxes_unsorted, algorithm_label) 또는 None.
    """
    if not spa_polygons:
        return None

    counts = {cls: sum(1 for p in spa_polygons if p.get("class_name") == cls) for cls in anchor_priority}
    anchor_cls = next((cls for cls in anchor_priority if counts[cls] >= min_count), None)
    if anchor_cls is None:
        return None

    anchor_polys = [p for p in spa_polygons if p.get("class_name") == anchor_cls]
    anchor_centroids = np.array([_polygon_centroid(p["points"]) for p in anchor_polys])

    # cluster_members[i] = anchor_polys[i] + 가까운 다른 polygon들
    cluster_members: list[list[dict]] = [[p] for p in anchor_polys]
    for poly in spa_polygons:
        if poly.get("class_name") == anchor_cls:
            continue
        c = np.array(_polygon_centroid(poly["points"]))
        dists = np.linalg.norm(anchor_centroids - c, axis=1)
        nearest = int(np.argmin(dists))
        cluster_members[nearest].append(poly)

    # cluster별 bbox (1차 — 모든 멤버 polygon points min/max)
    bboxes: list[list[float]] = []
    for members in cluster_members:
        all_points = np.array([pt for p in members for pt in p["points"]], dtype=np.float64)
        if len(all_points) == 0:
            continue
        bboxes.append(_bbox_from_points(all_points))

    if len(bboxes) < min_count:
        return None

    return bboxes, f"anchor_{anchor_cls}"


# ---------------------------------------------------------------------
# 알고리즘 C — Whitespace projection fallback
# ---------------------------------------------------------------------

def _find_gaps(profile: np.ndarray, min_gap: int, *, threshold_ratio: float = WHITESPACE_THRESHOLD_RATIO) -> list[tuple[int, int]]:
    """profile에서 ≤ threshold (배경) 연속 구간 ≥ min_gap 길이 찾기.

    반환: [(gap_start, gap_end), ...] (gap_end exclusive).
    """
    if profile.size == 0 or profile.max() == 0:
        return []
    threshold = profile.max() * threshold_ratio
    is_empty = profile <= threshold

    gaps: list[tuple[int, int]] = []
    start: int | None = None
    for i, empty in enumerate(is_empty):
        if empty and start is None:
            start = i
        elif not empty and start is not None:
            if i - start >= min_gap:
                gaps.append((start, i))
            start = None
    if start is not None and len(profile) - start >= min_gap:
        gaps.append((start, int(len(profile))))
    return gaps


def _split_axis_by_gaps(
    gaps: list[tuple[int, int]],
    axis_length: int,
    other_dim_full: int,
    axis: str,
) -> list[list[float]]:
    """gap 사이 영역을 bbox로 변환. axis="h" (수평 분할 → 가로 bbox), "v" (수직 분할 → 세로 bbox)."""
    if not gaps:
        return [[0.0, 0.0, float(axis_length), float(other_dim_full)] if axis == "h"
                else [0.0, 0.0, float(other_dim_full), float(axis_length)]]

    bboxes: list[list[float]] = []
    cursor = 0
    for gap_start, gap_end in gaps:
        if gap_start > cursor:
            if axis == "h":
                bboxes.append([float(cursor), 0.0, float(gap_start), float(other_dim_full)])
            else:
                bboxes.append([0.0, float(cursor), float(other_dim_full), float(gap_start)])
        cursor = gap_end
    if cursor < axis_length:
        if axis == "h":
            bboxes.append([float(cursor), 0.0, float(axis_length), float(other_dim_full)])
        else:
            bboxes.append([0.0, float(cursor), float(other_dim_full), float(axis_length)])
    return bboxes


def split_by_whitespace(
    image_shape: tuple[int, int, int] | tuple[int, int],
    str_polygons: list[dict],
    spa_polygons: list[dict],
    *,
    min_gap_ratio: float = WHITESPACE_GAP_RATIO,
) -> tuple[list[list[float]], str] | None:
    """STR/SPA polygon 점유 mask projection profile에서 큰 gap 검출 → bbox 분할.

    가로 분할(수직 gap)을 우선, 없으면 세로 분할(수평 gap). 둘 다 없으면 None.
    """
    h = image_shape[0]
    w = image_shape[1]

    mask = np.zeros((h, w), dtype=np.uint8)
    for poly in (str_polygons or []) + (spa_polygons or []):
        pts = np.array(poly["points"], dtype=np.int32)
        if len(pts) < 3:
            continue
        cv2.fillPoly(mask, [pts], 1)

    if mask.sum() == 0:
        return None

    col_profile = mask.sum(axis=0).astype(np.float64)
    row_profile = mask.sum(axis=1).astype(np.float64)

    h_gaps = _find_gaps(col_profile, min_gap=int(w * min_gap_ratio))
    v_gaps = _find_gaps(row_profile, min_gap=int(h * min_gap_ratio))

    # 가장자리 gap (이미지 시작/끝 빈 공간)은 의미 없으므로 제외
    h_gaps_inner = [g for g in h_gaps if g[0] > 0 and g[1] < w]
    v_gaps_inner = [g for g in v_gaps if g[0] > 0 and g[1] < h]

    if h_gaps_inner:
        bboxes = _split_axis_by_gaps(h_gaps_inner, w, h, axis="h")
        if len(bboxes) >= 2:
            return bboxes, "whitespace_horizontal"
    if v_gaps_inner:
        bboxes = _split_axis_by_gaps(v_gaps_inner, h, w, axis="v")
        if len(bboxes) >= 2:
            return bboxes, "whitespace_vertical"

    return None


# ---------------------------------------------------------------------
# Internal whitespace post-refinement
# (anchor split 이후 region bbox 내부에 큰 gap이 있으면 추가 분할)
# ---------------------------------------------------------------------

INTERNAL_REFINE_GAP_RATIO: float = 0.05         # bbox dim의 5% 이상 gap
INTERNAL_REFINE_DENSITY_RATIO: float = 0.05     # gap 양쪽 polygon pixel >= 5% of total (sparse 옥탑/지붕도 발동)
INTERNAL_REFINE_MIN_SUBBBOX_RATIO: float = 0.05 # 분할 후 양 sub-bbox 면적 >= 원본의 5% (DEH 옥탑 8.4% 통과)
INTERNAL_REFINE_MAX_DEPTH: int = 1              # 1단계 분할만 (over-split 1차 guard)
MERGE_BBOX_IOU_THRESHOLD: float = 0.30          # bbox 쌍 IoU >= 0.30 이면 merge (anchor 중복/over-split 2차 guard)


def _polygon_centroid_in_bbox(poly: dict, bbox: list[float]) -> bool:
    pts = poly.get("points", [])
    if not pts:
        return False
    arr = np.array(pts, dtype=np.float64)
    cx, cy = float(arr[:, 0].mean()), float(arr[:, 1].mean())
    return bbox[0] <= cx <= bbox[2] and bbox[1] <= cy <= bbox[3]


def _bbox_iou(a: list[float], b: list[float]) -> float:
    ix_min = max(a[0], b[0])
    iy_min = max(a[1], b[1])
    ix_max = min(a[2], b[2])
    iy_max = min(a[3], b[3])
    iw = max(0.0, ix_max - ix_min)
    ih = max(0.0, iy_max - iy_min)
    inter = iw * ih
    if inter <= 0:
        return 0.0
    area_a = max(0.0, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(0.0, (b[2] - b[0]) * (b[3] - b[1]))
    union = area_a + area_b - inter
    if union <= 0:
        return 0.0
    return inter / union


def merge_overlapping_bboxes(
    bboxes: list[list[float]],
    *,
    iou_threshold: float = MERGE_BBOX_IOU_THRESHOLD,
) -> list[list[float]]:
    """bbox 쌍 IoU >= 임계 시 union으로 merge (반복).

    anchor cluster 중복(같은 영역에 SPA polygon 모두 모여 cluster끼리 겹침) +
    internal refine over-split 보정. 결과 순서는 안정적이지 않음 — caller가 sort.
    """
    if len(bboxes) <= 1:
        return [list(b) for b in bboxes]

    current = [list(b) for b in bboxes]
    while True:
        merged_any = False
        out: list[list[float]] = []
        used = [False] * len(current)
        for i in range(len(current)):
            if used[i]:
                continue
            box_i = current[i]
            for j in range(i + 1, len(current)):
                if used[j]:
                    continue
                if _bbox_iou(box_i, current[j]) >= iou_threshold:
                    box_i = [
                        min(box_i[0], current[j][0]),
                        min(box_i[1], current[j][1]),
                        max(box_i[2], current[j][2]),
                        max(box_i[3], current[j][3]),
                    ]
                    used[j] = True
                    merged_any = True
            used[i] = True
            out.append(box_i)
        current = out
        if not merged_any:
            break
    return current


def refine_region_by_internal_whitespace(
    bbox: list[float],
    polygons_in_region: list[dict],
    image_shape: tuple[int, int, int] | tuple[int, int],
    *,
    min_gap_ratio: float = INTERNAL_REFINE_GAP_RATIO,
    min_polygon_density_ratio: float = INTERNAL_REFINE_DENSITY_RATIO,
    min_subbbox_area_ratio: float = INTERNAL_REFINE_MIN_SUBBBOX_RATIO,
    max_depth: int = INTERNAL_REFINE_MAX_DEPTH,
) -> list[list[float]]:
    """region bbox 내부 whitespace gap 탐지 → 추가 분할 (재귀, max_depth 제한).

    분할 조건 (3중 guard):
      1. gap 길이 >= bbox dim * min_gap_ratio
      2. gap 양쪽 모두 전체 polygon pixel의 >= min_polygon_density_ratio 충족
      3. 분할 후 양 sub-bbox 면적 >= 원본 면적 * min_subbbox_area_ratio (over-split 거부)

    수평 분할(위/아래) 우선, 없으면 수직 분할(좌/우). 미충족 시 [bbox] 반환.
    image_shape는 향후 외부 좌표 변환 hook을 위한 인자 (현재 ROI mask 내부 연산만 사용).
    """
    _ = image_shape  # reserved
    bbox_list = [float(v) for v in bbox]
    if max_depth <= 0:
        return [bbox_list]

    x_min, y_min, x_max, y_max = bbox_list
    bbox_w = int(round(x_max - x_min))
    bbox_h = int(round(y_max - y_min))
    if bbox_w < 10 or bbox_h < 10:
        return [bbox_list]
    bbox_area = float(bbox_w * bbox_h)

    mask = np.zeros((bbox_h, bbox_w), dtype=np.uint8)
    for poly in polygons_in_region:
        pts = poly.get("points", [])
        if not pts or len(pts) < 3:
            continue
        arr = np.array(pts, dtype=np.float64)
        arr[:, 0] -= x_min
        arr[:, 1] -= y_min
        cv2.fillPoly(mask, [arr.astype(np.int32)], 1)

    total_pixels = int(mask.sum())
    if total_pixels == 0:
        return [bbox_list]

    # 1) 수평 분할 (위/아래) 우선 — row projection y축
    row_profile = mask.sum(axis=1).astype(np.float64)
    v_gaps_inner = [
        g for g in _find_gaps(row_profile, min_gap=max(2, int(bbox_h * min_gap_ratio)))
        if g[0] > 0 and g[1] < bbox_h
    ]
    if v_gaps_inner:
        gap_start, gap_end = max(v_gaps_inner, key=lambda g: g[1] - g[0])
        upper_pixels = float(row_profile[:gap_start].sum())
        lower_pixels = float(row_profile[gap_end:].sum())
        upper_ratio = upper_pixels / total_pixels
        lower_ratio = lower_pixels / total_pixels
        upper_area_ratio = (gap_start * bbox_w) / bbox_area
        lower_area_ratio = ((bbox_h - gap_end) * bbox_w) / bbox_area
        if (
            upper_ratio >= min_polygon_density_ratio
            and lower_ratio >= min_polygon_density_ratio
            and upper_area_ratio >= min_subbbox_area_ratio
            and lower_area_ratio >= min_subbbox_area_ratio
        ):
            upper_bbox = [x_min, y_min, x_max, y_min + gap_start]
            lower_bbox = [x_min, y_min + gap_end, x_max, y_max]
            upper_polys = [p for p in polygons_in_region if _polygon_centroid_in_bbox(p, upper_bbox)]
            lower_polys = [p for p in polygons_in_region if _polygon_centroid_in_bbox(p, lower_bbox)]
            return refine_region_by_internal_whitespace(
                upper_bbox, upper_polys, image_shape,
                min_gap_ratio=min_gap_ratio,
                min_polygon_density_ratio=min_polygon_density_ratio,
                min_subbbox_area_ratio=min_subbbox_area_ratio,
                max_depth=max_depth - 1,
            ) + refine_region_by_internal_whitespace(
                lower_bbox, lower_polys, image_shape,
                min_gap_ratio=min_gap_ratio,
                min_polygon_density_ratio=min_polygon_density_ratio,
                min_subbbox_area_ratio=min_subbbox_area_ratio,
                max_depth=max_depth - 1,
            )

    # 2) 수직 분할 (좌/우) — col projection x축
    col_profile = mask.sum(axis=0).astype(np.float64)
    h_gaps_inner = [
        g for g in _find_gaps(col_profile, min_gap=max(2, int(bbox_w * min_gap_ratio)))
        if g[0] > 0 and g[1] < bbox_w
    ]
    if h_gaps_inner:
        gap_start, gap_end = max(h_gaps_inner, key=lambda g: g[1] - g[0])
        left_pixels = float(col_profile[:gap_start].sum())
        right_pixels = float(col_profile[gap_end:].sum())
        left_ratio = left_pixels / total_pixels
        right_ratio = right_pixels / total_pixels
        left_area_ratio = (gap_start * bbox_h) / bbox_area
        right_area_ratio = ((bbox_w - gap_end) * bbox_h) / bbox_area
        if (
            left_ratio >= min_polygon_density_ratio
            and right_ratio >= min_polygon_density_ratio
            and left_area_ratio >= min_subbbox_area_ratio
            and right_area_ratio >= min_subbbox_area_ratio
        ):
            left_bbox = [x_min, y_min, x_min + gap_start, y_max]
            right_bbox = [x_min + gap_end, y_min, x_max, y_max]
            left_polys = [p for p in polygons_in_region if _polygon_centroid_in_bbox(p, left_bbox)]
            right_polys = [p for p in polygons_in_region if _polygon_centroid_in_bbox(p, right_bbox)]
            return refine_region_by_internal_whitespace(
                left_bbox, left_polys, image_shape,
                min_gap_ratio=min_gap_ratio,
                min_polygon_density_ratio=min_polygon_density_ratio,
                min_subbbox_area_ratio=min_subbbox_area_ratio,
                max_depth=max_depth - 1,
            ) + refine_region_by_internal_whitespace(
                right_bbox, right_polys, image_shape,
                min_gap_ratio=min_gap_ratio,
                min_polygon_density_ratio=min_polygon_density_ratio,
                min_subbbox_area_ratio=min_subbbox_area_ratio,
                max_depth=max_depth - 1,
            )

    return [bbox_list]


# ---------------------------------------------------------------------
# Diagnostic — refine이 split을 reject한 이유 수치 진단 (튜닝 전용, BE 호출 X)
# ---------------------------------------------------------------------

def _classify_decision(density_ok: bool, area_ok: bool) -> str:
    if density_ok and area_ok:
        return "PASS"
    if not density_ok and not area_ok:
        return "REJECT_BY_DENSITY_AND_AREA"
    if not density_ok:
        return "REJECT_BY_DENSITY"
    return "REJECT_BY_AREA"


def diagnose_internal_whitespace(
    bbox: list[float],
    polygons_in_region: list[dict],
    image_shape: tuple[int, int, int] | tuple[int, int],
    *,
    min_gap_ratio: float = INTERNAL_REFINE_GAP_RATIO,
    min_polygon_density_ratio: float = INTERNAL_REFINE_DENSITY_RATIO,
    min_subbbox_area_ratio: float = INTERNAL_REFINE_MIN_SUBBBOX_RATIO,
    top_k: int = 5,
) -> dict:
    """refine 함수와 동일 mask + gap 후보 계산을 거쳐, 각 후보의 PASS / REJECT 사유 dict 반환.

    실 sample에서 split 발동/거부 원인을 수치로 확인하기 위한 도구.
    BE/pipeline에서는 호출하지 않음.
    """
    _ = image_shape  # reserved
    bbox_list = [float(v) for v in bbox]
    x_min, y_min, x_max, y_max = bbox_list
    bbox_w = int(round(x_max - x_min))
    bbox_h = int(round(y_max - y_min))

    diag: dict = {
        "bbox": bbox_list,
        "bbox_w": bbox_w,
        "bbox_h": bbox_h,
        "polygon_count": len(polygons_in_region),
        "thresholds": {
            "min_gap_ratio": min_gap_ratio,
            "min_polygon_density_ratio": min_polygon_density_ratio,
            "min_subbbox_area_ratio": min_subbbox_area_ratio,
        },
    }
    if bbox_w < 10 or bbox_h < 10:
        diag["skipped"] = "bbox too small (<10px)"
        return diag

    bbox_area = float(bbox_w * bbox_h)
    mask = np.zeros((bbox_h, bbox_w), dtype=np.uint8)
    for poly in polygons_in_region:
        pts = poly.get("points", [])
        if not pts or len(pts) < 3:
            continue
        arr = np.array(pts, dtype=np.float64)
        arr[:, 0] -= x_min
        arr[:, 1] -= y_min
        cv2.fillPoly(mask, [arr.astype(np.int32)], 1)
    total_pixels = int(mask.sum())
    diag["total_mask_pixels"] = total_pixels
    if total_pixels == 0:
        diag["skipped"] = "empty mask (no polygon overlap)"
        return diag

    # Horizontal split candidates (y축 gap → 위/아래 분리)
    row_profile = mask.sum(axis=1).astype(np.float64)
    h_gap_min = max(2, int(bbox_h * min_gap_ratio))
    v_gaps_inner = [
        g for g in _find_gaps(row_profile, min_gap=h_gap_min)
        if g[0] > 0 and g[1] < bbox_h
    ]
    h_candidates: list[dict] = []
    for gap_start, gap_end in sorted(v_gaps_inner, key=lambda g: g[1] - g[0], reverse=True)[:top_k]:
        gap_len = gap_end - gap_start
        upper_pixels = float(row_profile[:gap_start].sum())
        lower_pixels = float(row_profile[gap_end:].sum())
        upper_density = upper_pixels / total_pixels
        lower_density = lower_pixels / total_pixels
        upper_area_ratio = (gap_start * bbox_w) / bbox_area
        lower_area_ratio = ((bbox_h - gap_end) * bbox_w) / bbox_area
        density_ok = upper_density >= min_polygon_density_ratio and lower_density >= min_polygon_density_ratio
        area_ok = upper_area_ratio >= min_subbbox_area_ratio and lower_area_ratio >= min_subbbox_area_ratio
        h_candidates.append({
            "axis": "horizontal_split",
            "gap_y_start": int(gap_start),
            "gap_y_end": int(gap_end),
            "gap_length_px": int(gap_len),
            "gap_length_ratio": float(gap_len / bbox_h),
            "upper_density": float(upper_density),
            "lower_density": float(lower_density),
            "upper_area_ratio": float(upper_area_ratio),
            "lower_area_ratio": float(lower_area_ratio),
            "decision": _classify_decision(density_ok, area_ok),
        })
    diag["horizontal_candidates"] = h_candidates

    # Vertical split candidates (x축 gap → 좌/우 분리)
    col_profile = mask.sum(axis=0).astype(np.float64)
    w_gap_min = max(2, int(bbox_w * min_gap_ratio))
    h_gaps_inner = [
        g for g in _find_gaps(col_profile, min_gap=w_gap_min)
        if g[0] > 0 and g[1] < bbox_w
    ]
    v_candidates: list[dict] = []
    for gap_start, gap_end in sorted(h_gaps_inner, key=lambda g: g[1] - g[0], reverse=True)[:top_k]:
        gap_len = gap_end - gap_start
        left_pixels = float(col_profile[:gap_start].sum())
        right_pixels = float(col_profile[gap_end:].sum())
        left_density = left_pixels / total_pixels
        right_density = right_pixels / total_pixels
        left_area_ratio = (gap_start * bbox_h) / bbox_area
        right_area_ratio = ((bbox_w - gap_end) * bbox_h) / bbox_area
        density_ok = left_density >= min_polygon_density_ratio and right_density >= min_polygon_density_ratio
        area_ok = left_area_ratio >= min_subbbox_area_ratio and right_area_ratio >= min_subbbox_area_ratio
        v_candidates.append({
            "axis": "vertical_split",
            "gap_x_start": int(gap_start),
            "gap_x_end": int(gap_end),
            "gap_length_px": int(gap_len),
            "gap_length_ratio": float(gap_len / bbox_w),
            "left_density": float(left_density),
            "right_density": float(right_density),
            "left_area_ratio": float(left_area_ratio),
            "right_area_ratio": float(right_area_ratio),
            "decision": _classify_decision(density_ok, area_ok),
        })
    diag["vertical_candidates"] = v_candidates

    # 어느 후보든 PASS이면 split 발동 가능
    any_pass = any(c["decision"] == "PASS" for c in h_candidates + v_candidates)
    diag["split_would_pass"] = any_pass
    return diag


# ---------------------------------------------------------------------
# 최종 fallback — single region
# ---------------------------------------------------------------------

def split_single_region(image_shape: tuple[int, int, int] | tuple[int, int]) -> tuple[list[list[float]], str]:
    """전체 이미지 = 1 region. 모든 알고리즘 실패 시 graceful fallback."""
    h = image_shape[0]
    w = image_shape[1]
    return [[0.0, 0.0, float(w), float(h)]], "single_region"
