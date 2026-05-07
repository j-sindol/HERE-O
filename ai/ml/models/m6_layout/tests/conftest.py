"""m6_layout 테스트 fixture 및 helper.

본 fixture 는 *synthetic* 로, real CSI/OCR 출력이 아니다 — rule/optimization
smoke 검증 전용. supervised CSI claim, KPI claim 미허용 (handoff 정책).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from ml.datasets.schema_input import LayoutConstraint, LayoutRecommendationRequest


FIXTURE_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def synthetic_3room_dict() -> dict:
    """3-room synthetic polygon dict (living_room + bedroom × 2)."""
    with open(FIXTURE_DIR / "synthetic_3room.json", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def make_request(synthetic_3room_dict):
    """factory — synthetic_3room 기반 request 생성."""

    def _make(
        n_nodes: int = 3,
        constraint: LayoutConstraint | None = None,
        algorithm: str = "rule_based",
        polygon_override: dict | None = None,
    ) -> LayoutRecommendationRequest:
        return LayoutRecommendationRequest(
            request_id="test-req-1",
            building_id="test-bldg",
            floor_number=1,
            polygon_json=polygon_override if polygon_override is not None else dict(synthetic_3room_dict),
            n_nodes=n_nodes,
            constraint=constraint,
            algorithm=algorithm,  # type: ignore[arg-type]
        )

    return _make
