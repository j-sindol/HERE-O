"""M6 Layout Recommender — 룰 기반 (5-5 / S14P31A206-491).

본 패키지는 `final_Design_DOC.md` (5-5a 수준 PoC) 정합 구현이다.

scope (5-5a):
  - 입력: ``LayoutRecommendationRequest`` (`polygon_json`은 M4
    ``FloorplanPreviewResult.model_dump()`` 호환 dict)
  - single-region only (multi-region은 5-5b)
  - SPA room polygon 기반 (5-6 wall topology 의존 없음)
  - 5 휴리스틱: corner / wall_ceiling / link_diversity / min_spacing /
    room_priority
  - fixed ESP node 입력 미지원 (DTO channel 부재)
  - 출력: ``LayoutRecommendation`` (정확히 N개, partial X)

에러 hierarchy는 router 에서 ``InferenceError`` 로 매핑한다.
"""

from __future__ import annotations

from .rule_based import (
    HEURISTIC_KEYS,
    HEURISTIC_WEIGHTS,
    OUTPUT_BREAKDOWN_KEYS,
    SEMANTIC_FACTORS,
    Candidate,
    LayoutGeometry,
    M6AlgorithmError,
    M6Error,
    M6InsufficientGeometryError,
    M6InvalidInputError,
    RoomGeometry,
    load_polygon_fixture,
    recommend,
)
from .visualize import (
    KpiSummary,
    compute_kpi,
    kpi_to_json,
    kpi_to_markdown,
    render_from_request,
    render_svg,
    write_synthetic_evidence,
)

__all__ = [
    "HEURISTIC_KEYS",
    "HEURISTIC_WEIGHTS",
    "OUTPUT_BREAKDOWN_KEYS",
    "SEMANTIC_FACTORS",
    "Candidate",
    "KpiSummary",
    "LayoutGeometry",
    "M6AlgorithmError",
    "M6Error",
    "M6InsufficientGeometryError",
    "M6InvalidInputError",
    "RoomGeometry",
    "compute_kpi",
    "kpi_to_json",
    "kpi_to_markdown",
    "load_polygon_fixture",
    "recommend",
    "render_from_request",
    "render_svg",
    "write_synthetic_evidence",
]
