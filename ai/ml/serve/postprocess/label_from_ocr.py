"""5-13 (S14P31A206-490) — region별 OCR 텍스트 → semantic label 후처리.

본 모듈은 두 가지 산출을 만든다.

  1. annotate_spa_polygons_from_ocr  : SPA polygon-level semantic 라벨 부여 (자유 dict 필드)
  2. select_region_summary_label     : region top-level summary 라벨 (FloorplanRegionResult 필드)

핵심 원칙:
  - SPA polygon의 `class_name` / `class_id` 는 모델 원본 그대로 유지 (downstream 호환).
  - semantic 라벨은 별도 필드 (`semantic_label`, `semantic_label_source`, ...) 로 부여.
  - 입력 polygon dict 는 mutate 하지 않고 새 dict 리스트로 반환한다 (refinement.py 와 동일 정책).
  - label_confidence = ocr_conf × alias_specificity × geometry_score (1.0 고정 금지).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Literal, Optional

from .ocr_text_classify import (
    AliasMap,
    ClassifiedToken,
    TextClass,
    classify_ocr_entries,
    match_aliases,
)


LabelSource = Literal["ocr_text_match", "spa_model_fallback", "mixed", "unknown"]

DEFAULT_MIN_OCR_CONF = 0.5
DEFAULT_NEAREST_DISTANCE_RATIO = 0.5    # polygon 외부 OCR 토큰 nearest 매칭 시
                                        # 거리 ≤ ratio × polygon_diag 까지만 인정
DEFAULT_SPECIFICITY_DIVISOR = 6.0       # alias 길이 정규화 (6자+ alias = 1.0)


# ─────────────────────────────────────────────────────────────────────────────
# 1. 결과 데이터 모델
# ─────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class LabelResult:
    """semantic label 결정 결과."""
    semantic_label: str
    source: LabelSource
    matched_text: Optional[str]      # OCR 원문 (예: "강의장 #1 75석")
    matched_alias: Optional[str]     # alias 사전 entry (예: "강의장")
    confidence: float                # 0~1 (ocr_conf × specificity × geometry)
    needs_review: bool = False


def _unknown_result() -> LabelResult:
    return LabelResult(
        semantic_label="unknown",
        source="unknown",
        matched_text=None,
        matched_alias=None,
        confidence=0.0,
    )


# ─────────────────────────────────────────────────────────────────────────────
# 2. geometry helpers
# ─────────────────────────────────────────────────────────────────────────────


def _polygon_bounds(points: list[list[float]]) -> tuple[float, float, float, float]:
    """polygon points → (x_min, y_min, x_max, y_max) 단순 axis-aligned bound."""
    if not points:
        return (0.0, 0.0, 0.0, 0.0)
    xs = [float(p[0]) for p in points]
    ys = [float(p[1]) for p in points]
    return (min(xs), min(ys), max(xs), max(ys))


def _point_in_axis_aligned_bound(
    point: tuple[float, float],
    bounds: tuple[float, float, float, float],
) -> bool:
    x, y = point
    x0, y0, x1, y1 = bounds
    return x0 <= x <= x1 and y0 <= y <= y1


def _point_in_polygon(
    point: tuple[float, float],
    polygon: list[list[float]],
) -> bool:
    """ray-casting 알고리즘 (numpy/cv2 의존성 회피).

    polygon은 axis-aligned 가까운 grid-snap 결과가 많아 단순 ray-casting 으로 충분.
    경계 위 점은 inside 로 간주 (>= 비교).
    """
    if not polygon or len(polygon) < 3:
        return False
    x, y = point
    n = len(polygon)
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i][0], polygon[i][1]
        xj, yj = polygon[j][0], polygon[j][1]
        # 세그먼트가 y와 교차하는지
        intersect = ((yi > y) != (yj > y)) and (
            x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi
        )
        if intersect:
            inside = not inside
        j = i
    return inside


def _polygon_diagonal(bounds: tuple[float, float, float, float]) -> float:
    x0, y0, x1, y1 = bounds
    dx = x1 - x0
    dy = y1 - y0
    return (dx * dx + dy * dy) ** 0.5


def _distance_point_to_bounds(
    point: tuple[float, float],
    bounds: tuple[float, float, float, float],
) -> float:
    """점 → axis-aligned bound 까지의 최소 거리 (안에 있으면 0)."""
    x, y = point
    x0, y0, x1, y1 = bounds
    dx = max(x0 - x, 0.0, x - x1)
    dy = max(y0 - y, 0.0, y - y1)
    return (dx * dx + dy * dy) ** 0.5


# ─────────────────────────────────────────────────────────────────────────────
# 3. confidence 계산
# ─────────────────────────────────────────────────────────────────────────────


def _specificity_factor(alias_len: int, divisor: float = DEFAULT_SPECIFICITY_DIVISOR) -> float:
    """alias 길이 → 0~1 정규화. 6자+ alias = 1.0, 1자 alias = 1/6."""
    if alias_len <= 0:
        return 0.0
    return min(1.0, float(alias_len) / divisor)


def _label_confidence(
    ocr_conf: float,
    alias_len: int,
    geometry_score: float,
) -> float:
    """final §6.5: ocr_conf × alias_specificity × geometry_score, [0,1] clamp."""
    val = float(ocr_conf) * _specificity_factor(alias_len) * float(geometry_score)
    if val < 0.0:
        return 0.0
    if val > 1.0:
        return 1.0
    return val


# ─────────────────────────────────────────────────────────────────────────────
# 4. polygon-level semantic annotation
# ─────────────────────────────────────────────────────────────────────────────


def _select_best_candidate_for_polygon(
    polygon_bounds: tuple[float, float, float, float],
    candidates: list[ClassifiedToken],
    alias_map: AliasMap,
) -> Optional[LabelResult]:
    """polygon 하나에 대한 최선 OCR 매칭.

    1. polygon 안에 들어간 token 후보 중 alias 매칭 결과 모두 수집
       → (cls, alias, alias_len, ocr_conf, geometry_score=1.0)
    2. polygon 밖 token도 가까운 거리(≤ ratio × diag)면 nearest fallback 후보로 수집
       → geometry_score = 1.0 - (distance / max_dist)
    3. 정렬 키: alias_len desc → ocr_conf desc → geometry_score desc
    4. 최선 후보 1개 반환 (없으면 None)
    """
    diag = _polygon_diagonal(polygon_bounds)
    max_dist = max(diag * DEFAULT_NEAREST_DISTANCE_RATIO, 1e-6)

    # (cls, alias, alias_len, ocr_conf, geometry_score, matched_text)
    pool: list[tuple[str, str, int, float, float, str]] = []

    for tok in candidates:
        in_poly = _point_in_axis_aligned_bound(tok.center, polygon_bounds)
        if in_poly:
            geom = 1.0
        else:
            d = _distance_point_to_bounds(tok.center, polygon_bounds)
            if d > max_dist:
                continue
            geom = 1.0 - (d / max_dist)

        for cls, alias, alias_len in match_aliases(tok.text, alias_map):
            pool.append((cls, alias, alias_len, tok.confidence, geom, tok.text))

    if not pool:
        return None

    pool.sort(key=lambda x: (-x[2], -x[3], -x[4]))
    cls, alias, alias_len, ocr_conf, geom, raw_text = pool[0]
    return LabelResult(
        semantic_label=cls,
        source="ocr_text_match",
        matched_text=raw_text,
        matched_alias=alias,
        confidence=_label_confidence(ocr_conf, alias_len, geom),
    )


def annotate_spa_polygons_from_ocr(
    spa_polygons: list[dict],
    region_ocr: list,                     # list[OCRRawEntry] (duck-typed)
    alias_map: AliasMap,
    *,
    min_ocr_conf: float = DEFAULT_MIN_OCR_CONF,
) -> list[dict]:
    """SPA polygon별 semantic_label 자유 필드 부여.

    출력은 새 dict 리스트 — 입력 polygon dict 는 mutate 하지 않는다.

    부여 필드 (성공 시):
        semantic_label, semantic_label_source, semantic_label_confidence,
        semantic_label_matched_text, semantic_label_matched_alias

    OCR 매칭 실패 시:
        semantic_label = polygon["class_name"], source = "spa_model_fallback",
        confidence = polygon.get("score", 0.5)

    polygon 의 class_name / class_id 는 입력 그대로 보존한다.
    """
    if not spa_polygons:
        return []

    # confidence 임계 + ROOM_LABEL 만 후보 풀로 사전 필터
    classified = classify_ocr_entries(region_ocr, alias_map)
    pool = [
        tok for tok in classified
        if tok.cls == TextClass.ROOM_LABEL and tok.confidence >= min_ocr_conf
    ]

    out: list[dict] = []
    for poly in spa_polygons:
        new_poly = dict(poly)   # 얕은 복사 — 호출자 mutation 방지

        bounds = _polygon_bounds(poly.get("points") or [])
        result: Optional[LabelResult] = None
        if pool and bounds != (0.0, 0.0, 0.0, 0.0):
            result = _select_best_candidate_for_polygon(bounds, pool, alias_map)

        if result is not None:
            new_poly["semantic_label"]               = result.semantic_label
            new_poly["semantic_label_source"]        = result.source
            new_poly["semantic_label_confidence"]    = result.confidence
            new_poly["semantic_label_matched_text"]  = result.matched_text
            new_poly["semantic_label_matched_alias"] = result.matched_alias
        else:
            # SPA 모델 fallback — class_name 자체를 semantic 라벨로 노출
            fb_label = poly.get("class_name") or "unknown"
            fb_score = float(poly.get("score", 0.5) or 0.5)
            new_poly["semantic_label"]               = fb_label
            new_poly["semantic_label_source"]        = "spa_model_fallback"
            new_poly["semantic_label_confidence"]    = fb_score
            new_poly["semantic_label_matched_text"]  = None
            new_poly["semantic_label_matched_alias"] = None

        out.append(new_poly)

    return out


# ─────────────────────────────────────────────────────────────────────────────
# 5. region summary label
# ─────────────────────────────────────────────────────────────────────────────


def _aggregate_label_score(polygons: Iterable[dict], label: str) -> tuple[float, float]:
    """label 별 (sum_area, sum_conf*area) 집계 — dominant 계산용."""
    sum_area = 0.0
    sum_score = 0.0
    for p in polygons:
        if p.get("semantic_label") != label:
            continue
        area = float(p.get("area", 0.0) or 0.0)
        conf = float(p.get("semantic_label_confidence", 0.0) or 0.0)
        sum_area += area
        sum_score += conf * max(area, 1.0)
    return sum_area, sum_score


def select_region_summary_label(
    annotated_spa_polygons: list[dict],
    region_ocr: list,                # list[OCRRawEntry] — 현재 미사용 reserved (후속 enrich)
) -> LabelResult:
    """region 전체를 한 마디로 표현하는 summary label 결정.

    final §6.7:
      - OCR semantic 1종    → 해당 label, source 그대로 (ocr_text_match)
      - OCR semantic 2종+   → source="mixed", dominant 는 area * conf
      - OCR 매칭 없음, polygon 있음 → 최대 area class_name fallback
      - polygon 없음        → unknown
    """
    del region_ocr  # 시그니처 보존 — 후속 task 에서 region 직접 OCR 신호 enrich

    if not annotated_spa_polygons:
        return _unknown_result()

    ocr_polys = [
        p for p in annotated_spa_polygons
        if p.get("semantic_label_source") == "ocr_text_match"
    ]

    if ocr_polys:
        unique_labels = {p.get("semantic_label") for p in ocr_polys if p.get("semantic_label")}
        if len(unique_labels) == 1:
            best = max(ocr_polys, key=lambda p: float(p.get("area", 0.0) or 0.0))
            return LabelResult(
                semantic_label=best["semantic_label"],
                source="ocr_text_match",
                matched_text=best.get("semantic_label_matched_text"),
                matched_alias=best.get("semantic_label_matched_alias"),
                confidence=float(best.get("semantic_label_confidence", 0.0) or 0.0),
            )

        # 여러 label 동시 등장 — dominant by area*conf
        scores: list[tuple[str, float, float]] = []   # (label, sum_area, sum_score)
        for label in unique_labels:
            if not label:
                continue
            sa, ss = _aggregate_label_score(ocr_polys, label)
            scores.append((label, sa, ss))
        scores.sort(key=lambda x: (-x[2], -x[1]))
        dominant = scores[0][0] if scores else "unknown"

        # dominant label 의 대표 polygon (가장 큰 area) 의 매칭 text/alias/conf 노출
        rep = max(
            (p for p in ocr_polys if p.get("semantic_label") == dominant),
            key=lambda p: float(p.get("area", 0.0) or 0.0),
            default=None,
        )
        return LabelResult(
            semantic_label=dominant,
            source="mixed",
            matched_text=rep.get("semantic_label_matched_text") if rep else None,
            matched_alias=rep.get("semantic_label_matched_alias") if rep else None,
            confidence=float(rep.get("semantic_label_confidence", 0.0) or 0.0) if rep else 0.0,
            needs_review=True,
        )

    # OCR 매칭 한 polygon 도 없음 — class_name 최대 area fallback
    fb_polys = [p for p in annotated_spa_polygons if p.get("class_name")]
    if not fb_polys:
        return _unknown_result()
    best = max(fb_polys, key=lambda p: float(p.get("area", 0.0) or 0.0))
    return LabelResult(
        semantic_label=best.get("class_name", "unknown"),
        source="spa_model_fallback",
        matched_text=None,
        matched_alias=None,
        confidence=float(best.get("score", 0.5) or 0.5),
    )
