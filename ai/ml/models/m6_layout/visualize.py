"""M6 Layout Recommender — pure SVG 시각화 + KPI 요약 (5-5a-p3 / S14P31A206-498).

본 모듈은 *synthetic smoke evidence* 전용이다. production KPI / supervised
CSI / M1·M3 dependency 주장은 하지 않는다.

새 dependency 추가 없음 (numpy 만 사용. matplotlib / shapely 미사용).
SVG 는 문자열 직접 조립 — escape 만 신경쓰면 외부 라이브러리 불요.

요소 (final_Design_DOC §10.2):
  · SPA room polygon (회색 외곽 + class 별 fill)
  · room_id / class_name 라벨
  · 노드 marker (원 + rank text)
  · 노드 score 색농도 (총점 → red gradient)
  · 범례 (휴리스틱 5 키 평균)
  · ``min_distance_m`` 위반 쌍 점선 표시 (DTO invariant 상 발생 X — 안전 net)
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .rule_based import (
    HEURISTIC_WEIGHTS,
    OUTPUT_BREAKDOWN_KEYS,
    LayoutGeometry,
    LayoutRecommendation,
    LayoutRecommendationRequest,
    _build_geometry,
    recommend,
)


# ─────────────────────────────────────────────────────────────────────
# SVG 색상 팔레트 (SPA 13 클래스 fill — 5-2 SPA_COLORS 부분 차용)
# ─────────────────────────────────────────────────────────────────────


SPA_FILL: dict[str, str] = {
    "living_room":   "#96c8ff",
    "bedroom":       "#ffc8b4",
    "kitchen":       "#b4ffc8",
    "multipurpose":  "#c8c8aa",
    "elevator_hall": "#c8dcff",
    "stairs":        "#e6e6b4",
    "entrance":      "#c8c8c8",
    "balcony":       "#c8ffff",
    "bathroom":      "#dcc8ff",
    "utility":       "#ffe6c8",
    "dressroom":     "#ffd2e6",
    "other":         "#d2d2d2",
    "elevator":      "#aaccff",
}

NODE_COLOR_BASE = "#c81e1e"   # 빨간 계열 — total_score 1.0
NODE_COLOR_LOW = "#fbb6b6"    # total_score 0.0
WALL_STROKE = "#404040"
LABEL_COLOR = "#202020"
LEGEND_BG = "#fafafa"
LEGEND_BORDER = "#cccccc"


# ─────────────────────────────────────────────────────────────────────
# Helper
# ─────────────────────────────────────────────────────────────────────


def _xml_escape(s: str) -> str:
    """XML/SVG 텍스트 escape (라이브러리 미사용)."""
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def _interpolate_color(t: float) -> str:
    """``t ∈ [0,1]`` 에 따라 NODE_COLOR_LOW → NODE_COLOR_BASE 보간."""
    t = float(np.clip(t, 0.0, 1.0))
    a = NODE_COLOR_LOW.lstrip("#")
    b = NODE_COLOR_BASE.lstrip("#")
    rgb_a = tuple(int(a[i:i + 2], 16) for i in (0, 2, 4))
    rgb_b = tuple(int(b[i:i + 2], 16) for i in (0, 2, 4))
    rgb = tuple(int(round(rgb_a[i] + (rgb_b[i] - rgb_a[i]) * t)) for i in range(3))
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _bbox_of_geometry(geometry: LayoutGeometry) -> tuple[float, float, float, float]:
    """모든 room polygon 의 합집합 bbox (px)."""
    xs: list[float] = []
    ys: list[float] = []
    for r in geometry.rooms:
        xs.append(r.bbox_px[0])
        xs.append(r.bbox_px[2])
        ys.append(r.bbox_px[1])
        ys.append(r.bbox_px[3])
    return min(xs), min(ys), max(xs), max(ys)


# ─────────────────────────────────────────────────────────────────────
# SVG 렌더링
# ─────────────────────────────────────────────────────────────────────


def render_svg(
    rec: LayoutRecommendation,
    geometry: LayoutGeometry,
    *,
    width_px: int = 800,
    margin_px: int = 60,
    legend_height_px: int = 130,
) -> str:
    """``LayoutRecommendation`` → 결정론적 SVG 문자열.

    deterministic: 동일 ``rec`` + ``geometry`` 입력 → 동일 출력 문자열.

    Args:
        rec: ``recommend()`` 출력.
        geometry: ``_build_geometry()`` 출력 (room polygon + scale).
        width_px: 도면 영역 너비 (legend 포함 전).
        margin_px: 도면 외곽 여백.
        legend_height_px: 하단 범례 높이.

    Returns:
        SVG 문자열 (UTF-8 인코딩 주석 포함).
    """
    if width_px <= 0 or margin_px < 0 or legend_height_px < 0:
        raise ValueError("width_px > 0 / margin_px ≥ 0 / legend_height_px ≥ 0")

    x_min, y_min, x_max, y_max = _bbox_of_geometry(geometry)
    bbox_w = max(x_max - x_min, 1.0)
    bbox_h = max(y_max - y_min, 1.0)

    inner_w = width_px - 2 * margin_px
    if inner_w < 50:
        inner_w = 50
    sx = inner_w / bbox_w
    sy = sx  # 비율 유지
    inner_h = int(bbox_h * sy)
    full_w = inner_w + 2 * margin_px
    full_h = inner_h + 2 * margin_px + legend_height_px

    def tx(px: float) -> float:
        return margin_px + (px - x_min) * sx

    def ty(py: float) -> float:
        return margin_px + (py - y_min) * sy

    parts: list[str] = []
    parts.append('<?xml version="1.0" encoding="UTF-8"?>')
    parts.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {full_w} {full_h}" '
        f'width="{full_w}" height="{full_h}" '
        f'data-m6-algo="{_xml_escape(rec.algorithm_used)}" '
        f'data-m6-n="{rec.n_nodes_requested}">'
    )
    parts.append("<!-- M6 Layout Recommender synthetic SVG (rule/optimization smoke) -->")

    # 1. room polygons + 라벨
    parts.append(f'<g id="rooms" stroke="{WALL_STROKE}" stroke-width="2">')
    for room in geometry.rooms:
        fill = SPA_FILL.get(room.class_name, "#e0e0e0")
        pts_str = " ".join(
            f"{tx(p[0]):.2f},{ty(p[1]):.2f}" for p in room.points_px
        )
        parts.append(
            f'<polygon class="m6-room m6-class-{_xml_escape(room.class_name)}" '
            f'data-room-id="{_xml_escape(room.room_id)}" '
            f'points="{pts_str}" fill="{fill}" fill-opacity="0.55"/>'
        )
        # 라벨: room.bbox 중심
        cx = tx(0.5 * (room.bbox_px[0] + room.bbox_px[2]))
        cy = ty(0.5 * (room.bbox_px[1] + room.bbox_px[3]))
        parts.append(
            f'<text class="m6-room-label" x="{cx:.2f}" y="{cy:.2f}" '
            f'text-anchor="middle" font-family="sans-serif" font-size="13" '
            f'fill="{LABEL_COLOR}">'
            f'{_xml_escape(room.class_name)}'
            f"</text>"
        )
    parts.append("</g>")

    # 2. min_distance 위반 쌍 점선 (DTO invariant 상 발생 X — 안전 net)
    scale = geometry.scale_m_per_px
    nodes_xy_px = [
        (n.position_m[0] / scale, n.position_m[1] / scale)
        for n in rec.recommendations
    ]
    # spacing reference: rec.warnings 에 fallback 표기 외엔 알 길 없음 → 1.5 default 가정
    # 본 시각화는 reference 정보용 — 실 violation 검증은 테스트 책임.
    # 여기서는 d_floor 추정 X, 단순 layout 표시만.

    # 3. 노드 marker
    parts.append('<g id="nodes" font-family="sans-serif">')
    for n, (npx_x, npx_y) in zip(rec.recommendations, nodes_xy_px):
        cx = tx(npx_x)
        cy = ty(npx_y)
        color = _interpolate_color(n.total_score)
        parts.append(
            f'<g class="m6-node" data-rank="{n.rank}" '
            f'data-room-id="{_xml_escape(n.room_id)}" '
            f'data-mount-surface="{_xml_escape(n.mount_surface)}" '
            f'data-total-score="{n.total_score:.4f}">'
        )
        parts.append(
            f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="11" '
            f'fill="{color}" stroke="#404040" stroke-width="1.5"/>'
        )
        parts.append(
            f'<text x="{cx:.2f}" y="{cy + 4.5:.2f}" '
            f'text-anchor="middle" font-size="11" font-weight="bold" '
            f'fill="#ffffff">{n.rank}</text>'
        )
        # score annotation (옆)
        parts.append(
            f'<text x="{cx + 14:.2f}" y="{cy + 4.5:.2f}" '
            f'font-size="10" fill="{LABEL_COLOR}">'
            f's={n.total_score:.2f}'
            f"</text>"
        )
        parts.append("</g>")
    parts.append("</g>")

    # 4. 범례
    legend_y = margin_px + inner_h + margin_px // 2
    parts.append(
        f'<g id="legend" font-family="sans-serif" font-size="11" '
        f'fill="{LABEL_COLOR}">'
    )
    parts.append(
        f'<rect x="{margin_px}" y="{legend_y}" '
        f'width="{inner_w}" height="{legend_height_px - margin_px // 2}" '
        f'fill="{LEGEND_BG}" stroke="{LEGEND_BORDER}"/>'
    )
    parts.append(
        f'<text x="{margin_px + 12}" y="{legend_y + 18}" font-weight="bold">'
        f"M6 Layout Recommendation (synthetic smoke evidence — no supervised CSI claim)"
        f"</text>"
    )
    parts.append(
        f'<text x="{margin_px + 12}" y="{legend_y + 36}">'
        f"algorithm: {_xml_escape(rec.algorithm_used)} | "
        f"N: {rec.n_nodes_requested} | "
        f"overall_score: {rec.overall_score:.3f}"
        f"</text>"
    )
    # breakdown 5 키 평균
    bd = rec.overall_score_breakdown
    bd_str = "  ".join(
        f"{k}: {bd.get(k, float('nan')):.2f}" for k in OUTPUT_BREAKDOWN_KEYS
    )
    parts.append(
        f'<text x="{margin_px + 12}" y="{legend_y + 54}" font-size="10">'
        f"{_xml_escape(bd_str)}"
        f"</text>"
    )
    # weights
    w_str = "  ".join(
        f"w_{k}={HEURISTIC_WEIGHTS[k]:.2f}"
        for k in ("corner", "wall_ceiling", "link_diversity", "min_spacing", "room_priority")
    )
    parts.append(
        f'<text x="{margin_px + 12}" y="{legend_y + 70}" font-size="10">'
        f"weights: {_xml_escape(w_str)}"
        f"</text>"
    )
    parts.append("</g>")
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


# ─────────────────────────────────────────────────────────────────────
# KPI 요약 (smoke evidence — production KPI 아님)
# ─────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class KpiSummary:
    """synthetic smoke evidence — production KPI 아님.

    rule/optimization smoke 수준 metric. supervised CSI claim, model
    performance claim, best-model selection claim 는 명시적으로 미허용.
    """

    fixture_id: str
    n_nodes_requested: int
    n_recommended: int
    overall_score: float
    overall_score_breakdown: dict[str, float]
    spacing_min_pairwise_m: float | None
    spacing_min_distance_m: float
    spacing_violation_count: int
    pairwise_cv: float | None
    rooms_total: int
    rooms_covered: int
    coverage_ratio: float
    warnings_count: int
    claim_policy: str
    algorithm_used: str


def compute_kpi(
    rec: LayoutRecommendation,
    geometry: LayoutGeometry,
    *,
    fixture_id: str,
    min_distance_m: float,
) -> KpiSummary:
    """rec + geometry → KpiSummary. 모든 metric 은 smoke evidence 전용."""
    n = len(rec.recommendations)
    pos_m = np.asarray(
        [(r.position_m[0], r.position_m[1]) for r in rec.recommendations],
        dtype=np.float64,
    )

    if n >= 2:
        diffs = pos_m[:, None, :] - pos_m[None, :, :]
        dist = np.sqrt((diffs * diffs).sum(axis=-1))
        iu = np.triu_indices(n, k=1)
        pairwise = dist[iu]
        spacing_min = float(pairwise.min()) if pairwise.size else None
        if pairwise.size and pairwise.mean() > 1e-9:
            cv = float(pairwise.std() / pairwise.mean())
        else:
            cv = None
        violation_count = (
            int((pairwise < min_distance_m - 1e-6).sum())
            if min_distance_m > 0 and pairwise.size
            else 0
        )
    else:
        spacing_min = None
        cv = None
        violation_count = 0

    rooms_total = len(geometry.rooms)
    used_room_ids = {r.room_id for r in rec.recommendations}
    rooms_covered = sum(1 for room in geometry.rooms if room.room_id in used_room_ids)
    coverage_ratio = rooms_covered / rooms_total if rooms_total else 0.0

    return KpiSummary(
        fixture_id=fixture_id,
        n_nodes_requested=rec.n_nodes_requested,
        n_recommended=n,
        overall_score=float(rec.overall_score),
        overall_score_breakdown=dict(rec.overall_score_breakdown),
        spacing_min_pairwise_m=spacing_min,
        spacing_min_distance_m=float(min_distance_m),
        spacing_violation_count=violation_count,
        pairwise_cv=cv,
        rooms_total=rooms_total,
        rooms_covered=rooms_covered,
        coverage_ratio=float(coverage_ratio),
        warnings_count=len(rec.warnings),
        claim_policy="rule/optimization smoke, no supervised CSI claim",
        algorithm_used=rec.algorithm_used,
    )


def kpi_to_json(kpi: KpiSummary) -> str:
    """KpiSummary → JSON 문자열 (deterministic, 정렬 키)."""
    return json.dumps(asdict(kpi), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def kpi_to_markdown(kpi: KpiSummary) -> str:
    """KpiSummary → Markdown 표. evidence 본문에 명시 문구 포함."""
    bd = kpi.overall_score_breakdown
    bd_rows = "\n".join(
        f"| `{k}` | {bd.get(k, float('nan')):.4f} |" for k in OUTPUT_BREAKDOWN_KEYS
    )
    cv_str = f"{kpi.pairwise_cv:.4f}" if kpi.pairwise_cv is not None else "n/a"
    sp_str = (
        f"{kpi.spacing_min_pairwise_m:.4f}"
        if kpi.spacing_min_pairwise_m is not None else "n/a (N<2)"
    )
    return f"""# M6 Layout Recommender — KPI Summary (synthetic smoke evidence)

> **Claim policy**: {kpi.claim_policy}.
> 본 리포트는 rule/optimization smoke 수준이며 production KPI / model
> performance / best-model / MLflow Registry 주장을 포함하지 않는다.
> supervised CSI training data 또는 M1·M3 학습 출력에 의존하지 않는다.

## Run

| 항목 | 값 |
|---|---|
| fixture_id | `{kpi.fixture_id}` |
| algorithm_used | `{kpi.algorithm_used}` |
| n_nodes_requested | {kpi.n_nodes_requested} |
| n_recommended | {kpi.n_recommended} |
| min_distance_m | {kpi.spacing_min_distance_m:.4f} |

## Layout score

| 항목 | 값 |
|---|---|
| overall_score | {kpi.overall_score:.4f} |
| pairwise_cv (m) | {cv_str} |
| spacing_min_pairwise (m) | {sp_str} |
| spacing_violation_count | {kpi.spacing_violation_count} |
| warnings_count | {kpi.warnings_count} |

## overall_score_breakdown (handoff intent keys)

| key | value |
|---|---|
{bd_rows}

## Coverage

| 항목 | 값 |
|---|---|
| rooms_total | {kpi.rooms_total} |
| rooms_covered | {kpi.rooms_covered} |
| coverage_ratio | {kpi.coverage_ratio:.4f} |

---

*Generated by `ml.models.m6_layout.visualize.compute_kpi` — synthetic
smoke evidence. Re-running with the same input produces byte-identical
output (deterministic).*
"""


# ─────────────────────────────────────────────────────────────────────
# 실행 helper — fixture → 산출물 생성
# ─────────────────────────────────────────────────────────────────────


REPORTS_DIR = Path(__file__).parent / "reports"


def render_from_request(
    request: LayoutRecommendationRequest,
    *,
    fixture_id: str,
) -> tuple[str, KpiSummary, LayoutGeometry, LayoutRecommendation]:
    """``request`` → (svg, kpi, geometry, rec). report 파일은 만들지 않는다.

    호출부가 결과를 어디 저장할지 결정한다.
    """
    geometry = _build_geometry(request)
    rec = recommend(request)
    svg = render_svg(rec, geometry)
    min_distance_m = (
        float(request.constraint.min_distance_m)
        if request.constraint is not None
        else 1.5
    )
    kpi = compute_kpi(rec, geometry, fixture_id=fixture_id, min_distance_m=min_distance_m)
    return svg, kpi, geometry, rec


def write_synthetic_evidence(
    request: LayoutRecommendationRequest,
    *,
    out_dir: Path | None = None,
    fixture_id: str = "S0_synthetic",
    svg_basename: str | None = None,
    kpi_basename: str | None = None,
) -> dict[str, Path]:
    """fixture → ``reports/`` 에 SVG + KPI(md/json) 결정론 출력.

    Args:
        request: M6 입력 (synthetic).
        out_dir: 기본 ``ai/ml/models/m6_layout/reports/``.
        fixture_id: 리포트에 새겨질 식별자.
        svg_basename / kpi_basename: 파일명 override (테스트 격리용).

    Returns:
        ``{"svg": ..., "kpi_md": ..., "kpi_json": ...}`` 경로.
    """
    if out_dir is None:
        out_dir = REPORTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    svg, kpi, _g, _r = render_from_request(request, fixture_id=fixture_id)

    svg_name = svg_basename or f"viz_{fixture_id}.svg"
    md_name = kpi_basename or "kpi_summary.md"
    json_name = (
        kpi_basename.replace(".md", ".json")
        if kpi_basename and kpi_basename.endswith(".md")
        else "kpi_summary.json"
    )

    svg_path = out_dir / svg_name
    md_path = out_dir / md_name
    json_path = out_dir / json_name

    svg_path.write_text(svg, encoding="utf-8", newline="\n")
    md_path.write_text(kpi_to_markdown(kpi), encoding="utf-8", newline="\n")
    json_path.write_text(kpi_to_json(kpi), encoding="utf-8", newline="\n")

    return {"svg": svg_path, "kpi_md": md_path, "kpi_json": json_path}


def _request_from_fixture_dict(polygon_json: dict[str, Any], n_nodes: int = 4) -> LayoutRecommendationRequest:
    """synthetic fixture dict → 결정론 request (모든 필드 고정)."""
    return LayoutRecommendationRequest(
        request_id="evidence-S0",
        building_id="evidence-bldg",
        floor_number=1,
        polygon_json=polygon_json,
        n_nodes=n_nodes,
        constraint=None,
        algorithm="rule_based",
    )


__all__ = [
    "SPA_FILL",
    "KpiSummary",
    "REPORTS_DIR",
    "render_svg",
    "compute_kpi",
    "kpi_to_json",
    "kpi_to_markdown",
    "render_from_request",
    "write_synthetic_evidence",
]
