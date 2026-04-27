"""refinement.py 단위 테스트 — 합성 polygon dict 기반."""
from __future__ import annotations

from copy import deepcopy

from ml.serve.refinement import (
    DEFAULT_SKIP_CLASSES,
    refine_polygon,
    refine_polygons,
    simplify_dp,
    snap_to_grid,
)


# ---- simplify_dp ----


def test_simplify_dp_collapses_collinear_points():
    """직선 위 다수 점 → 양 끝 corner만 남음 (사각형 변에 추가 점 삽입한 케이스)."""
    rect_with_extras = [
        [0, 0], [25, 0], [50, 0], [75, 0], [100, 0],
        [100, 50], [100, 100],
        [50, 100], [0, 100], [0, 50],
    ]
    simplified = simplify_dp(rect_with_extras, epsilon_factor=0.002)
    assert len(simplified) == 4, f"사각형 4 corner만 남아야 함, 실제: {simplified}"


def test_simplify_dp_preserves_short_input():
    """4점 미만 입력은 그대로 반환."""
    pts = [[0, 0], [10, 0], [5, 10]]
    out = simplify_dp(pts)
    assert out == pts


# ---- snap_to_grid ----


def test_snap_to_grid_rounds_to_multiples():
    """grid=8 — 각 좌표가 8 배수로 반올림."""
    pts = [[10, 12], [17, 8], [3, 4]]
    snapped = snap_to_grid(pts, grid=8)
    # 10→8, 12→16, 17→16, 8→8, 3→0(round half-to-even), 4→0 or 8
    assert snapped[0] == [8, 16]
    assert snapped[1] == [16, 8]
    assert snapped[2][0] in (0, 8)  # half-to-even quirk 허용


def test_snap_to_grid_disabled_when_grid_le_1():
    pts = [[10, 12]]
    assert snap_to_grid(pts, grid=1) == pts


# ---- refine_polygon ----


def _make_polygon(points, *, class_id=4, class_name="living_room", area=0.0, **extras):
    base = {"class_id": class_id, "class_name": class_name, "area": area, "points": points}
    base.update(extras)
    return base


def test_refine_polygon_below_min_area_returns_none():
    """area 미달 → None."""
    tiny = _make_polygon([[0, 0], [10, 0], [10, 10], [0, 10]])
    assert refine_polygon(tiny, min_area=200) is None


def test_refine_polygon_recomputes_area_and_keeps_schema():
    """정상 polygon — schema 보존 + area 재계산. 좌표는 grid=8 정렬로 snap 변형 회피."""
    square = _make_polygon([[0, 0], [96, 0], [96, 96], [0, 96]], area=99999.0)
    out = refine_polygon(square, min_area=200)
    assert out is not None
    assert out["class_id"] == 4
    assert out["class_name"] == "living_room"
    assert set(out.keys()) == {"class_id", "class_name", "area", "points"}
    assert abs(out["area"] - 96 * 96) < 1.0  # refined 좌표 기준 재계산
    assert out["area"] != 99999.0  # 입력 area 무시


def test_refine_polygon_preserves_extra_keys():
    """class_name_ko 같은 추가 key 보존."""
    poly = _make_polygon(
        [[0, 0], [100, 0], [100, 100], [0, 100]],
        class_name_ko="거실",
        custom_meta={"source": "STR"},
    )
    out = refine_polygon(poly, min_area=200)
    assert out is not None
    assert out["class_name_ko"] == "거실"
    assert out["custom_meta"] == {"source": "STR"}


def test_refine_polygon_drops_holes_when_all_below_threshold():
    """outer 통과, hole 모두 작으면 → holes key 자체 제거."""
    poly = _make_polygon(
        [[0, 0], [200, 0], [200, 200], [0, 200]],
        holes=[
            [[50, 50], [55, 50], [55, 55], [50, 55]],   # area=25, 너무 작음
            [[80, 80], [85, 80], [85, 85], [80, 85]],   # area=25
        ],
    )
    out = refine_polygon(poly, min_area=200, hole_min_area=100)
    assert out is not None
    assert "holes" not in out, f"모든 hole이 임계 미달이면 holes key 제거: {out.get('holes')}"


def test_refine_polygon_keeps_large_holes():
    """outer 통과, 큰 hole은 유지."""
    poly = _make_polygon(
        [[0, 0], [400, 0], [400, 400], [0, 400]],
        holes=[
            [[100, 100], [200, 100], [200, 200], [100, 200]],  # area=10000
        ],
    )
    out = refine_polygon(poly, min_area=200, hole_min_area=100)
    assert out is not None
    assert "holes" in out
    assert len(out["holes"]) == 1


def test_refine_polygon_non_destructive():
    """원본 dict 비파괴."""
    poly = _make_polygon(
        [[0, 0], [100, 0], [100, 100], [0, 100]],
        holes=[[[20, 20], [30, 20], [30, 30], [20, 30]]],
    )
    snapshot = deepcopy(poly)
    _ = refine_polygon(poly, min_area=200)
    assert poly == snapshot, "원본 polygon dict가 mutate됨"


# ---- refine_polygons (batch) ----


def test_refine_polygons_dynamic_min_area_filters_small():
    """이미지 4000×4000 → image_area=16M → dynamic min_area = max(200, 16M*0.00005=800) = 800.
    256px² polygon은 필터, 960px² polygon은 통과. (좌표는 grid=8 정렬)
    """
    polygons = [
        _make_polygon([[0, 0], [16, 0], [16, 16], [0, 16]]),    # area=256
        _make_polygon([[0, 0], [40, 0], [40, 24], [0, 24]]),    # area=960
    ]
    out = refine_polygons(
        polygons,
        image_height=4000,
        image_width=4000,
        min_area_abs=200,
        min_area_rel=0.00005,
    )
    assert len(out) == 1
    assert out[0]["area"] >= 800


def test_refine_polygons_skips_wall_by_default():
    """wall 클래스는 default skip_classes에 포함 → raw 그대로 pass-through.

    근거: 5-1 extract가 RETR_CCOMP + holes로 처리한 wall을 DP/grid가 손상시킴
    (실측 IoU 회귀 0.9610 → 0.6471). 안전한 default는 wall pass-through.
    """
    assert "wall" in DEFAULT_SKIP_CLASSES

    wall_poly = _make_polygon(
        [[0, 0], [100, 0], [100, 100], [0, 100]],   # grid-non-aligned (100→96 snap 회피)
        class_id=3, class_name="wall", area=10000.0,
    )
    door_poly = _make_polygon(
        [[10, 10], [90, 10], [90, 30], [10, 30]],
        class_id=1, class_name="door", area=1600.0,
    )

    out = refine_polygons([wall_poly, door_poly], image_height=200, image_width=200)

    # wall: 좌표/area 변경 없이 pass-through (refine 미적용)
    wall_out = next(p for p in out if p["class_name"] == "wall")
    assert wall_out["points"] == wall_poly["points"], "wall이 refine되어 좌표가 변경됨"
    assert wall_out["area"] == 10000.0, "wall area가 재계산되어 변경됨"

    # door: refine 적용됨 — area는 refined 좌표 기준 재계산
    door_out = next(p for p in out if p["class_name"] == "door")
    # door는 grid=8 snap으로 [10,10]→[8,8], [90,10]→[88,8] 등 좌표 이동
    assert door_out["points"] != door_poly["points"], "door는 refine되어 좌표 변경되어야 함"


def test_refine_polygons_skip_classes_override():
    """skip_classes 명시 override — wall도 refine 적용 가능."""
    wall_poly = _make_polygon(
        [[0, 0], [100, 0], [100, 100], [0, 100]],
        class_id=3, class_name="wall", area=10000.0,
    )
    out = refine_polygons(
        [wall_poly], image_height=200, image_width=200,
        skip_classes=frozenset(),   # empty → 모두 refine
    )
    assert len(out) == 1
    assert out[0]["points"] != wall_poly["points"], "skip 비활성 시 wall도 refine 적용"


def test_refine_polygons_uses_absolute_floor_for_small_images():
    """작은 이미지(100×100, image_area=10000 × 0.00005=0.5) → min_area_abs(200) 우선."""
    polygons = [
        _make_polygon([[0, 0], [10, 0], [10, 10], [0, 10]]),   # area=100, 200 미만
        _make_polygon([[0, 0], [20, 0], [20, 20], [0, 20]]),   # area=400, 200 이상
    ]
    out = refine_polygons(
        polygons,
        image_height=100,
        image_width=100,
        min_area_abs=200,
        min_area_rel=0.00005,
    )
    assert len(out) == 1
    assert out[0]["area"] >= 200
