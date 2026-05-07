"""M6 rule_based.recommend() unit / smoke tests.

scope: rule/optimization smoke. supervised CSI 데이터·M1/M3 학습 출력에
의존하지 않는다. KPI / model performance / Best 선정 / MLflow Registry
주장 없음.
"""
from __future__ import annotations

import copy

import pytest

from ml.datasets.schema_input import LayoutConstraint
from ml.models.m6_layout.rule_based import (
    HEURISTIC_KEYS,
    HEURISTIC_WEIGHTS,
    OUTPUT_BREAKDOWN_KEYS,
    M6AlgorithmError,
    M6InsufficientGeometryError,
    M6InvalidInputError,
    recommend,
)


# ─────────────────────────────────────────────────────────────────────
# 1. DTO invariant
# ─────────────────────────────────────────────────────────────────────


def test_dto_invariants(make_request):
    rec = recommend(make_request(n_nodes=3))
    assert rec.algorithm_used == "rule_based"
    assert rec.alternatives == []
    assert rec.n_nodes_requested == 3
    assert len(rec.recommendations) == 3

    ranks = sorted(n.rank for n in rec.recommendations)
    assert ranks == [1, 2, 3]

    for n in rec.recommendations:
        assert 0.0 <= n.total_score <= 1.0
        assert set(n.score_breakdown.keys()) == set(OUTPUT_BREAKDOWN_KEYS)
        for v in n.score_breakdown.values():
            assert 0.0 <= float(v) <= 1.0
        assert isinstance(n.reasoning_kr, str) and n.reasoning_kr

    assert 0.0 <= rec.overall_score <= 1.0
    assert set(rec.overall_score_breakdown.keys()) == set(OUTPUT_BREAKDOWN_KEYS)


def test_overall_breakdown_is_mean_of_node_breakdowns(make_request):
    rec = recommend(make_request(n_nodes=4))
    for k in OUTPUT_BREAKDOWN_KEYS:
        node_mean = sum(n.score_breakdown[k] for n in rec.recommendations) / len(rec.recommendations)
        assert abs(rec.overall_score_breakdown[k] - node_mean) < 1e-9


def test_internal_heuristic_keys_constant():
    # final_Design_DOC §2.6 SoT — internal 5 휴리스틱 식별자
    assert HEURISTIC_KEYS == (
        "corner",
        "wall_ceiling",
        "link_diversity",
        "min_spacing",
        "room_priority",
    )
    assert abs(sum(HEURISTIC_WEIGHTS.values()) - 1.0) < 1e-9


# ─────────────────────────────────────────────────────────────────────
# 2. scale 처리
# ─────────────────────────────────────────────────────────────────────


def test_scale_missing_raises_invalid_input(make_request, synthetic_3room_dict):
    pj = copy.deepcopy(synthetic_3room_dict)
    pj.pop("_m6", None)
    pj.pop("scale_m_per_px", None)
    pj.pop("scale_factor", None)
    with pytest.raises(M6InvalidInputError, match="scale_m_per_px"):
        recommend(make_request(polygon_override=pj))


def test_scale_invalid_zero_raises(make_request, synthetic_3room_dict):
    pj = copy.deepcopy(synthetic_3room_dict)
    pj["_m6"]["scale_m_per_px"] = 0.0
    with pytest.raises(M6InvalidInputError):
        recommend(make_request(polygon_override=pj))


def test_scale_envelope_priority_m6_first(make_request, synthetic_3room_dict):
    # _m6.scale_m_per_px=0.01, scale_m_per_px=999 (잘못된 값) 일 때 m6 envelope 가 우선
    pj = copy.deepcopy(synthetic_3room_dict)
    pj["scale_m_per_px"] = 999.0
    rec = recommend(make_request(polygon_override=pj))
    # 정상 동작 확인 (잘못된 999 가 우선됐다면 좌표가 비정상적으로 커짐)
    for n in rec.recommendations:
        x_m = n.position_m[0]
        assert x_m < 50.0  # 0.01 scale 기준 max ~11m, 999 라면 수백m


def test_scale_factor_legacy_field(make_request, synthetic_3room_dict):
    pj = copy.deepcopy(synthetic_3room_dict)
    del pj["_m6"]
    pj["scale_factor"] = 0.02
    rec = recommend(make_request(polygon_override=pj))
    assert len(rec.recommendations) == 3


# ─────────────────────────────────────────────────────────────────────
# 3. algorithm guard
# ─────────────────────────────────────────────────────────────────────


def test_algorithm_monte_carlo_rejected(make_request):
    with pytest.raises(M6InvalidInputError, match="rule_based"):
        recommend(make_request(algorithm="monte_carlo"))


# ─────────────────────────────────────────────────────────────────────
# 4. multi-region rejected
# ─────────────────────────────────────────────────────────────────────


def test_multi_region_rejected(make_request, synthetic_3room_dict):
    pj = copy.deepcopy(synthetic_3room_dict)
    pj["regions"].append({**pj["regions"][0], "region_id": "region_1"})
    with pytest.raises(M6InvalidInputError, match="single-region"):
        recommend(make_request(polygon_override=pj))


def test_zero_regions_rejected(make_request, synthetic_3room_dict):
    pj = copy.deepcopy(synthetic_3room_dict)
    pj["regions"] = []
    with pytest.raises(M6InvalidInputError):
        recommend(make_request(polygon_override=pj))


# ─────────────────────────────────────────────────────────────────────
# 5. duplicate room class — room_id 고유
# ─────────────────────────────────────────────────────────────────────


def test_duplicate_room_class_unique_room_ids(make_request):
    rec = recommend(make_request(n_nodes=3))
    room_ids_used = {n.room_id for n in rec.recommendations}
    # bedroom 2개 → 같은 class 라도 다른 room_id (region_0:bedroom:0, :1)
    bedroom_ids = {rid for rid in room_ids_used if "bedroom" in rid}
    if len(bedroom_ids) >= 2:
        assert "region_0:bedroom:0" in bedroom_ids
        assert "region_0:bedroom:1" in bedroom_ids


# ─────────────────────────────────────────────────────────────────────
# 6. N edge cases
# ─────────────────────────────────────────────────────────────────────


def test_n_one(make_request):
    rec = recommend(make_request(n_nodes=1))
    assert len(rec.recommendations) == 1
    assert rec.recommendations[0].rank == 1
    # N=1: link_diversity=1.0, min_spacing=1.0
    bd = rec.recommendations[0].score_breakdown
    assert bd["link_diversity"] == 1.0
    assert bd["obstacle_risk"] == 1.0  # spacing → obstacle_risk mapping


def test_n_two(make_request):
    rec = recommend(make_request(n_nodes=2))
    assert len(rec.recommendations) == 2
    # 둘 사이 거리 >= min_distance_m 기본값 1.5m
    p0 = rec.recommendations[0].position_m
    p1 = rec.recommendations[1].position_m
    d = ((p0[0] - p1[0]) ** 2 + (p0[1] - p1[1]) ** 2) ** 0.5
    assert d >= 1.5 - 1e-6


def test_min_distance_zero_disables_hard_reject(make_request):
    c = LayoutConstraint(min_distance_m=0.0)
    rec = recommend(make_request(n_nodes=3, constraint=c))
    assert len(rec.recommendations) == 3


# ─────────────────────────────────────────────────────────────────────
# 7. Constraint
# ─────────────────────────────────────────────────────────────────────


def test_constraint_must_exclude_conflict(make_request):
    c = LayoutConstraint(must_include_rooms=["bedroom"], exclude_rooms=["bedroom"])
    with pytest.raises(M6InvalidInputError, match="conflict"):
        recommend(make_request(n_nodes=3, constraint=c))


def test_constraint_must_unknown_class_rejected(make_request):
    c = LayoutConstraint(must_include_rooms=["lecture_room"])  # synthetic 에 없음
    with pytest.raises(M6InvalidInputError, match="must_include"):
        recommend(make_request(n_nodes=3, constraint=c))


def test_constraint_exclude_unknown_warns_but_proceeds(make_request):
    c = LayoutConstraint(exclude_rooms=["lecture_room"])
    rec = recommend(make_request(n_nodes=3, constraint=c))
    assert len(rec.recommendations) == 3
    assert any("exclude_rooms" in w for w in rec.warnings)


def test_constraint_exclude_all_rooms_rejected(make_request):
    c = LayoutConstraint(exclude_rooms=["living_room", "bedroom"])
    with pytest.raises(M6InvalidInputError, match="usable room 0"):
        recommend(make_request(n_nodes=3, constraint=c))


def test_constraint_must_include_forces_at_least_one(make_request):
    # 큰 living_room 만 우대되지 않도록 must=bedroom 강제
    c = LayoutConstraint(must_include_rooms=["bedroom"])
    rec = recommend(make_request(n_nodes=3, constraint=c))
    bedroom_count = sum(1 for n in rec.recommendations if "bedroom" in n.room_id)
    assert bedroom_count >= 1


def test_constraint_exclude_room_no_node_in_excluded(make_request):
    c = LayoutConstraint(exclude_rooms=["bedroom"])
    rec = recommend(make_request(n_nodes=3, constraint=c))
    for n in rec.recommendations:
        assert "bedroom" not in n.room_id
        assert "living_room" in n.room_id


def test_constraint_min_distance_enforced(make_request):
    c = LayoutConstraint(min_distance_m=2.0)
    rec = recommend(make_request(n_nodes=3, constraint=c))
    pos = [n.position_m for n in rec.recommendations]
    for i in range(len(pos)):
        for j in range(i + 1, len(pos)):
            d = ((pos[i][0] - pos[j][0]) ** 2 + (pos[i][1] - pos[j][1]) ** 2) ** 0.5
            assert d >= 2.0 - 1e-6


def test_constraint_prefer_wall_changes_mount_surface(make_request):
    c = LayoutConstraint(prefer_wall=True)
    rec = recommend(make_request(n_nodes=3, constraint=c))
    surfaces = {n.mount_surface for n in rec.recommendations}
    # prefer_wall 시 wall_corner / wall_center 만 등장
    assert surfaces.issubset({"wall_corner", "wall_center"})


def test_constraint_prefer_ceiling_changes_mount_surface(make_request):
    c = LayoutConstraint(prefer_ceiling=True)
    rec = recommend(make_request(n_nodes=3, constraint=c))
    surfaces = {n.mount_surface for n in rec.recommendations}
    assert surfaces.issubset({"ceiling_corner", "ceiling_center"})


# ─────────────────────────────────────────────────────────────────────
# 8. point-in-polygon
# ─────────────────────────────────────────────────────────────────────


def test_all_nodes_inside_room_polygon(make_request, synthetic_3room_dict):
    from ml.models.m6_layout.rule_based import _point_in_polygon
    import numpy as np

    rec = recommend(make_request(n_nodes=4))
    polygons = {
        f"region_0:{p['class_name']}:{i}": np.asarray(p["points"], dtype=np.float64)
        for class_name in {"living_room", "bedroom"}
        for i, p in enumerate(
            [pp for pp in synthetic_3room_dict["regions"][0]["polygons"]["SPA"]
             if pp["class_name"] == class_name]
        )
    }
    scale = synthetic_3room_dict["_m6"]["scale_m_per_px"]
    for n in rec.recommendations:
        x_px = n.position_m[0] / scale
        y_px = n.position_m[1] / scale
        poly = polygons[n.room_id]
        assert _point_in_polygon((x_px, y_px), poly), \
            f"node at {n.position_m} (px=({x_px}, {y_px})) outside polygon {n.room_id}"


# ─────────────────────────────────────────────────────────────────────
# 9. determinism
# ─────────────────────────────────────────────────────────────────────


def test_deterministic_repeated_calls(make_request):
    rec1 = recommend(make_request(n_nodes=3))
    rec2 = recommend(make_request(n_nodes=3))
    pos1 = [n.position_m for n in rec1.recommendations]
    pos2 = [n.position_m for n in rec2.recommendations]
    assert pos1 == pos2
    score1 = [n.total_score for n in rec1.recommendations]
    score2 = [n.total_score for n in rec2.recommendations]
    assert score1 == score2


# ─────────────────────────────────────────────────────────────────────
# 10. fallback / insufficient
# ─────────────────────────────────────────────────────────────────────


def test_fallback_for_large_n(make_request):
    # corner+centroid 만으로는 N 부족 → grid fallback 활성.
    # synthetic 도면 면적·spacing 조합에서 충분히 커버되는 N 선택.
    c = LayoutConstraint(min_distance_m=0.8)
    rec = recommend(make_request(n_nodes=12, constraint=c))
    assert len(rec.recommendations) == 12
    assert any("fallback" in w for w in rec.warnings)


def test_extreme_n_eventually_fails(make_request):
    # spacing 1.5m 강제 + N 매우 큼 → grid 24×24 까지도 부족
    c = LayoutConstraint(min_distance_m=1.5)
    with pytest.raises((M6InsufficientGeometryError, M6AlgorithmError)):
        recommend(make_request(n_nodes=200, constraint=c))


# ─────────────────────────────────────────────────────────────────────
# 11. usable=0 polygon
# ─────────────────────────────────────────────────────────────────────


def test_no_usable_polygon_raises(make_request, synthetic_3room_dict):
    pj = copy.deepcopy(synthetic_3room_dict)
    pj["regions"][0]["polygons"]["SPA"] = []
    with pytest.raises(M6InsufficientGeometryError):
        recommend(make_request(polygon_override=pj))


def test_polygon_with_too_few_vertices_skipped(make_request, synthetic_3room_dict):
    pj = copy.deepcopy(synthetic_3room_dict)
    # 한 polygon 을 꼭짓점 2개로 → 무효 처리, 나머지는 동작
    pj["regions"][0]["polygons"]["SPA"][2]["points"] = [[800, 450], [1050, 450]]
    rec = recommend(make_request(n_nodes=2, polygon_override=pj))
    assert len(rec.recommendations) == 2
    # 무효 polygon 의 room_id 는 출력에 없어야 함
    for n in rec.recommendations:
        assert "bedroom:1" not in n.room_id


# ─────────────────────────────────────────────────────────────────────
# 12. score_breakdown 매핑 확인 (handoff intent)
# ─────────────────────────────────────────────────────────────────────


def test_output_breakdown_keys_handoff_aligned():
    # 출력 키는 handoff intent 5종 (final_Design_DOC §2.6 SoT 매핑)
    assert OUTPUT_BREAKDOWN_KEYS == (
        "coverage",
        "link_diversity",
        "obstacle_risk",
        "install_practicality",
        "room_priority",
    )


def test_install_practicality_is_mean_of_corner_and_wall(make_request):
    # 매핑: install_practicality = mean(s_corner, s_wall) — 코드 검증
    from ml.models.m6_layout.rule_based import _build_output_breakdown

    bd = _build_output_breakdown(
        s_corner=0.8, s_wall=0.4, s_link=0.5, s_spacing=0.6, s_room=0.7
    )
    assert abs(bd["install_practicality"] - 0.6) < 1e-9
    assert bd["coverage"] == 0.7
    assert bd["room_priority"] == 0.7
    assert bd["link_diversity"] == 0.5
    assert bd["obstacle_risk"] == 0.6
