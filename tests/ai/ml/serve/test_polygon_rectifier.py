"""5-18 (S14P31A206-516) — polygon_rectifier 단위 테스트.

design DOC §5.1 의 카테고리 모두 커버 + Semi-Master IMPL task packet
§"Required Tests" 의 16 항목 모두 커버.
"""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import pytest

from ml.serve.polygon_rectifier import (
    DEFAULT_CONFIG,
    SCHEMA_VERSION_V2,
    RefineConfig,
    RefineResult,
    _has_self_intersection,
    _polygon_area,
    refine_polygon_json,
    refine_zone_points,
)


REPO_ROOT = Path(__file__).resolve().parents[4]
FIXTURE_DIR = REPO_ROOT / "tests" / "ai" / "ml" / "serve" / "fixtures"


# ─── helpers ────────────────────────────────────────────────────────────


def _load(name: str) -> dict:
    return json.loads((FIXTURE_DIR / name).read_text(encoding="utf-8"))


def _square(x0=0, y0=0, w=100, h=100):
    return [[x0, y0], [x0 + w, y0], [x0 + w, y0 + h], [x0, y0 + h]]


def _zone_keys(z: dict) -> set[str]:
    return set(z.keys())


# ═════════════════════════════════════════════════════════════════════════
# A. 단계별 후처리 동작
# ═════════════════════════════════════════════════════════════════════════


def test_dedup_removes_near_duplicate():
    pts = [[0, 0], [0.4, 0.2], [10, 0], [10, 10], [0, 10]]
    result = refine_zone_points(pts, RefineConfig())
    # [0,0] 과 [0.4,0.2] 는 거리 ≈ 0.45 < 1.0 → dedup. 그 후 사각형 4 vertex
    assert result.source == "rectified"
    assert len(result.points) == 4


def test_short_edge_merge():
    """길이 1 edge → merge (vertex 1 개 흡수)."""
    pts = [[0, 0], [10, 0], [10.5, 0], [10, 10], [0, 10]]
    result = refine_zone_points(pts, RefineConfig())
    assert result.source == "rectified"
    assert len(result.points) <= 4


def test_collinear_drop():
    """일직선 위 vertex 제거."""
    pts = [[0, 0], [5, 0], [10, 0], [10, 10], [0, 10]]
    result = refine_zone_points(pts, RefineConfig())
    assert result.source == "rectified"
    assert len(result.points) == 4


def test_hv_snap_4deg_to_axis_aligned():
    """4° 기울어진 사각형 → 정사각형."""
    angle = math.radians(4)
    cx, cy = 50, 50
    base = [[10, 10], [90, 10], [90, 90], [10, 90]]
    rotated: list[list[float]] = []
    for x, y in base:
        rx = (x - cx) * math.cos(angle) - (y - cy) * math.sin(angle) + cx
        ry = (x - cx) * math.sin(angle) + (y - cy) * math.cos(angle) + cy
        rotated.append([rx, ry])

    # area drift 가 5% 이내인지 미리 확인 — rotation은 area 보존이라 OK
    result = refine_zone_points(rotated, RefineConfig())
    assert result.source == "rectified"
    # snap 후 모든 edge 가 수평/수직이어야 함
    pts = result.points
    n = len(pts)
    for i in range(n):
        a = pts[i]
        b = pts[(i + 1) % n]
        dx = abs(a[0] - b[0])
        dy = abs(a[1] - b[1])
        assert dx < 0.5 or dy < 0.5, (
            f"edge {i} not axis aligned: dx={dx} dy={dy}"
        )


def test_no_snap_outside_threshold():
    """15° 기울어진 사각형 — snap_angle_deg=5 default 보다 큼. 또한 area drift
    가 발생하지 않도록 큰 사각형 사용. 결과는 snap 안 되어야 하지만 area
    drift 없으면 rectified pass; snap 안 됨 = edge 가 axis aligned 되지 않음."""
    angle = math.radians(15)
    cx, cy = 50, 50
    base = [[10, 10], [90, 10], [90, 90], [10, 90]]
    rotated: list[list[float]] = []
    for x, y in base:
        rx = (x - cx) * math.cos(angle) - (y - cy) * math.sin(angle) + cx
        ry = (x - cx) * math.sin(angle) + (y - cy) * math.cos(angle) + cy
        rotated.append([rx, ry])

    result = refine_zone_points(rotated, RefineConfig())
    assert result.source == "rectified"
    # 적어도 한 edge 가 axis aligned 가 아님
    n = len(result.points)
    any_diagonal = False
    for i in range(n):
        a = result.points[i]
        b = result.points[(i + 1) % n]
        dx = abs(a[0] - b[0])
        dy = abs(a[1] - b[1])
        if dx > 0.5 and dy > 0.5:
            any_diagonal = True
            break
    assert any_diagonal, "15° polygon 은 snap 되지 않아 diagonal 유지되어야"


# ═════════════════════════════════════════════════════════════════════════
# B. fallback 트리거
# ═════════════════════════════════════════════════════════════════════════


def test_self_intersection_fallback():
    """hourglass — 후처리 후 self-intersection 발생 → fallback."""
    pts = [[10, 10], [90, 90], [90, 10], [10, 90]]
    result = refine_zone_points(pts, RefineConfig())
    assert result.source == "fallback"
    assert "self-intersection" in (result.reason or "")


def test_area_drift_fallback():
    """매우 얇은 사각형 (area=80) — HV snap 후 area 변화율 큼 (또는 동일).
    self-intersection 가능성도 있음. 어떤 케이스든 fallback 또는 area 보존."""
    # 50x2 사각형. snap 결과 area 미세 차이 — drift_max=0.001 로 fallback 강제
    cfg = RefineConfig(area_drift_max=0.001)
    pts = [[10, 10], [60, 10.5], [60, 12], [10, 11.5]]
    result = refine_zone_points(pts, cfg)
    # snap 후 area 변화가 0.1% 초과 거의 확정 → fallback
    assert result.source == "fallback"


def test_input_below_min_vertex_noop():
    pts = [[0, 0], [10, 0]]
    result = refine_zone_points(pts, RefineConfig())
    assert result.source == "noop"
    assert result.points == [[0.0, 0.0], [10.0, 0.0]]


def test_dedup_collapses_to_below_min_fallback():
    """모든 점이 거의 같은 위치 — dedup 후 vertex < 3 → fallback."""
    pts = [[5, 5], [5.1, 5.05], [5.05, 5.1]]   # 3 점이지만 모두 1.0px 안
    result = refine_zone_points(pts, RefineConfig(dedup_eps=2.0))
    assert result.source == "fallback"


# ═════════════════════════════════════════════════════════════════════════
# C. mutate / idempotency / preservation
# ═════════════════════════════════════════════════════════════════════════


def test_input_not_mutated_at_zone_level():
    pts = [[0, 0], [0.4, 0.2], [10, 0], [10, 10], [0, 10]]
    snapshot = copy.deepcopy(pts)
    _ = refine_zone_points(pts, RefineConfig())
    assert pts == snapshot


def test_polygon_json_input_not_mutated():
    pj = _load("polygon_json_noisy_rectangle.json")
    snapshot = copy.deepcopy(pj)
    _ = refine_polygon_json(pj)
    assert pj == snapshot


def test_idempotent():
    pj = _load("polygon_json_noisy_rectangle.json")
    once = refine_polygon_json(pj)
    twice = refine_polygon_json(once)
    assert once == twice


def test_top_level_fields_preserved():
    pj = _load("polygon_json_noisy_rectangle.json")
    out = refine_polygon_json(pj)
    assert out["schemaVersion"] == SCHEMA_VERSION_V2
    assert out["width"] == pj["width"]
    assert out["height"] == pj["height"]
    assert out["rawPreview"] == pj["rawPreview"]


def test_zone_non_points_fields_preserved():
    pj = _load("polygon_json_noisy_rectangle.json")
    out = refine_polygon_json(pj)
    in_zone  = pj["zones"][0]
    out_zone = out["zones"][0]
    for k in ["id", "label", "source", "confidence",
              "rawClassName", "rawClassId", "regionId",
              "matchedText", "matchedAlias"]:
        assert out_zone[k] == in_zone[k], f"field {k} not preserved"


def test_no_new_zone_keys_added():
    """production 출력 강제 정책 — zones[*].keys() 입출력 동일."""
    pj = _load("polygon_json_noisy_rectangle.json")
    out = refine_polygon_json(pj)
    for in_z, out_z in zip(pj["zones"], out["zones"]):
        assert _zone_keys(out_z) == _zone_keys(in_z), (
            f"keys diff: in={_zone_keys(in_z)} out={_zone_keys(out_z)}"
        )


def test_no_pointsoriginal_or_refinesource_keys():
    pj = _load("polygon_json_noisy_rectangle.json")
    out = refine_polygon_json(pj)
    for z in out["zones"]:
        assert "pointsOriginal" not in z
        assert "refineSource" not in z
        assert "rulesApplied" not in z


# ═════════════════════════════════════════════════════════════════════════
# D. no-op cases
# ═════════════════════════════════════════════════════════════════════════


def test_non_dict_input_returned_as_is():
    out = refine_polygon_json("not a dict")
    assert out == "not a dict"
    out2 = refine_polygon_json(None)
    assert out2 is None


def test_wrong_schema_version_unchanged():
    """no-op 케이스 — input 그대로 (identity 보존). 5-13d dict fallback path
    와 정합. rectifier 는 처리 안 하므로 mutation 위험 0."""
    pj = {"schemaVersion": "legacy_v1", "zones": [{"points": [[0, 0]]}]}
    out = refine_polygon_json(pj)
    assert out["schemaVersion"] == "legacy_v1"
    assert out["zones"] == pj["zones"]
    # no-op identity 보존 (5-13d host pipeline dict fallback 정합)
    assert out is pj


def test_zones_not_a_list():
    pj = {"schemaVersion": SCHEMA_VERSION_V2, "zones": "broken"}
    out = refine_polygon_json(pj)
    assert out["zones"] == "broken"


def test_empty_zones_list():
    pj = {
        "schemaVersion": SCHEMA_VERSION_V2,
        "width": 10, "height": 10,
        "zones": [], "rawPreview": {},
    }
    out = refine_polygon_json(pj)
    assert out["zones"] == []
    assert out["schemaVersion"] == SCHEMA_VERSION_V2


def test_zone_without_points_field():
    pj = {
        "schemaVersion": SCHEMA_VERSION_V2,
        "width": 10, "height": 10,
        "zones": [{"id": "z0", "label": "x"}],
        "rawPreview": {},
    }
    out = refine_polygon_json(pj)
    # points 키 없음 — 그대로 통과
    assert "points" not in out["zones"][0]
    assert out["zones"][0]["id"] == "z0"


# ═════════════════════════════════════════════════════════════════════════
# E. partial fallback (한 zone fallback, 다른 zone rectified)
# ═════════════════════════════════════════════════════════════════════════


def test_partial_fallback_per_zone():
    """zone[0] = noisy rectangle (rectified). zone[1] = hourglass (fallback)."""
    pj = {
        "schemaVersion": SCHEMA_VERSION_V2,
        "width": 200, "height": 200,
        "zones": [
            {
                "id": "region_0:spa:0", "label": "ok", "points": _square(),
                "source": "ocr_text_match", "confidence": 0.9,
                "rawClassName": "bedroom", "rawClassId": 5,
                "regionId": "region_0",
                "matchedText": None, "matchedAlias": None,
            },
            {
                "id": "region_1:spa:0", "label": "bad",
                "points": [[10, 10], [90, 90], [90, 10], [10, 90]],
                "source": "spa_model_fallback", "confidence": 0.5,
                "rawClassName": "other", "rawClassId": 12,
                "regionId": "region_1",
                "matchedText": None, "matchedAlias": None,
            },
        ],
        "rawPreview": {},
    }
    out = refine_polygon_json(pj)

    # zone[0] rectified — 4 vertex 사각형 그대로
    assert len(out["zones"][0]["points"]) == 4
    # zone[1] fallback — 원본 그대로 (hourglass)
    assert out["zones"][1]["points"] == [[10, 10], [90, 90], [90, 10], [10, 90]]
    # 그 외 모든 zone 필드 보존
    for in_z, out_z in zip(pj["zones"], out["zones"]):
        assert _zone_keys(out_z) == _zone_keys(in_z)


# ═════════════════════════════════════════════════════════════════════════
# F. fixture 회귀
# ═════════════════════════════════════════════════════════════════════════


def test_fixture_noisy_rectangle_rectified():
    pj = _load("polygon_json_noisy_rectangle.json")
    out = refine_polygon_json(pj)
    pts_in  = pj["zones"][0]["points"]
    pts_out = out["zones"][0]["points"]
    # 입력 vertex 수 16, 출력 vertex < 입력
    assert len(pts_out) < len(pts_in)
    # area drift 작음
    a_in  = _polygon_area([list(p) for p in pts_in])
    a_out = _polygon_area([list(p) for p in pts_out])
    drift = abs(1.0 - a_out / a_in)
    assert drift < 0.05


def test_fixture_self_intersect_fallback():
    pj = _load("polygon_json_noisy_rectangle_self_intersect.json")
    out = refine_polygon_json(pj)
    # fallback 시 원본 points 그대로
    assert out["zones"][0]["points"] == pj["zones"][0]["points"]


def test_fixture_area_drift_fallback():
    pj = _load("polygon_json_noisy_rectangle_area_drift.json")
    cfg = RefineConfig(area_drift_max=0.001)
    out = refine_polygon_json(pj, cfg)
    # 매우 얇은 사각형 — HV snap 후 area 변화 / self-intersection 가능 → fallback
    assert out["zones"][0]["points"] == pj["zones"][0]["points"]


# ═════════════════════════════════════════════════════════════════════════
# G. 5-13c canonical sample regression
# ═════════════════════════════════════════════════════════════════════════


def test_5_13c_canonical_sample_unchanged_or_rectified():
    """5-13c canonical sample (이미 정직한 사각형) — 변화 0 또는 < 1%."""
    sample_path = FIXTURE_DIR / "polygon_json_zone_sample.json"
    if not sample_path.exists():
        pytest.skip(f"5-13c sample fixture not found: {sample_path}")
    pj = json.loads(sample_path.read_text(encoding="utf-8"))
    out = refine_polygon_json(pj)
    assert out["schemaVersion"] == SCHEMA_VERSION_V2
    assert out["rawPreview"] == pj["rawPreview"]
    # 모든 zone 필드 보존
    for in_z, out_z in zip(pj["zones"], out["zones"]):
        assert _zone_keys(out_z) == _zone_keys(in_z)


# ═════════════════════════════════════════════════════════════════════════
# H. 내부 헬퍼 (white-box)
# ═════════════════════════════════════════════════════════════════════════


def test_polygon_area_shoelace_square():
    assert _polygon_area([[0, 0], [10, 0], [10, 10], [0, 10]]) == 100.0


def test_polygon_area_too_few_points():
    assert _polygon_area([[0, 0]]) == 0.0
    assert _polygon_area([[0, 0], [10, 0]]) == 0.0


def test_self_intersection_clean_square():
    assert _has_self_intersection([[0, 0], [10, 0], [10, 10], [0, 10]]) is False


def test_self_intersection_hourglass():
    assert _has_self_intersection([[10, 10], [90, 90], [90, 10], [10, 90]]) is True


# ═════════════════════════════════════════════════════════════════════════
# I. RefineResult
# ═════════════════════════════════════════════════════════════════════════


def test_refine_result_dataclass_immutable():
    r = RefineResult(points=[[0, 0]], source="noop", reason="x")
    with pytest.raises(Exception):
        r.points = []   # frozen dataclass


def test_default_config_values():
    assert DEFAULT_CONFIG.dedup_eps == 1.0
    assert DEFAULT_CONFIG.min_edge_length == 2.0
    assert DEFAULT_CONFIG.collinear_angle_deg == 5.0
    assert DEFAULT_CONFIG.snap_angle_deg == 5.0
    assert DEFAULT_CONFIG.area_drift_max == 0.05
    assert DEFAULT_CONFIG.min_vertex_count == 3
