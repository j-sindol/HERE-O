"""5-4.3 split 알고리즘 — 합성 polygon으로 anchor / whitespace / single 검증."""
from __future__ import annotations

from ml.serve.preview_split import (
    ANCHOR_PRIORITY,
    merge_overlapping_bboxes,
    refine_region_by_internal_whitespace,
    sort_bboxes_reading_order,
    split_by_anchor,
    split_by_whitespace,
    split_single_region,
)


def _spa_poly(class_name: str, cx: float, cy: float, half: float = 50.0) -> dict:
    """centroid (cx, cy) 주변 정사각형 polygon (4 corners)."""
    return {
        "class_id": 1,
        "class_name": class_name,
        "area": (2 * half) ** 2,
        "points": [
            [int(cx - half), int(cy - half)],
            [int(cx + half), int(cy - half)],
            [int(cx + half), int(cy + half)],
            [int(cx - half), int(cy + half)],
        ],
    }


# ---- split_by_anchor ----


def test_split_by_anchor_living_room_4_clusters():
    """4 거실 + 4 주방 → anchor=living_room, 4 cluster."""
    boxes = []
    centers = [(500, 500), (2500, 500), (500, 2500), (2500, 2500)]
    for cx, cy in centers:
        boxes.append(_spa_poly("living_room", cx, cy))
        boxes.append(_spa_poly("kitchen", cx + 200, cy + 200))
    result = split_by_anchor(boxes)
    assert result is not None
    bboxes, algo = result
    assert algo == "anchor_living_room"
    assert len(bboxes) == 4


def test_split_by_anchor_priority_kitchen_when_living_room_zero():
    """거실 0건 + 주방 3건 → anchor=kitchen."""
    boxes = [_spa_poly("kitchen", 500, 500), _spa_poly("kitchen", 2500, 500), _spa_poly("kitchen", 1500, 2500)]
    result = split_by_anchor(boxes)
    assert result is not None
    bboxes, algo = result
    assert algo == "anchor_kitchen"
    assert len(bboxes) == 3


def test_split_by_anchor_single_living_room_returns_none():
    """거실 1건만 (anchor count < min) → None (fallback로 진입)."""
    boxes = [_spa_poly("living_room", 500, 500), _spa_poly("kitchen", 700, 500)]
    result = split_by_anchor(boxes)
    assert result is None


def test_split_by_anchor_empty_returns_none():
    assert split_by_anchor([]) is None


def test_split_by_anchor_priority_order():
    """priority 순서: living_room → kitchen → entrance → bathroom."""
    assert ANCHOR_PRIORITY == ("living_room", "kitchen", "entrance", "bathroom")


# ---- split_by_whitespace ----


def test_split_by_whitespace_horizontal_gap():
    """가로 중앙 gap → 2 region 분할."""
    h, w = 1000, 2000
    polygons_left = [_spa_poly("kitchen", 250, 500, half=100)]
    polygons_right = [_spa_poly("bedroom", 1750, 500, half=100)]
    result = split_by_whitespace((h, w, 3), [], polygons_left + polygons_right)
    assert result is not None
    bboxes, algo = result
    assert algo == "whitespace_horizontal"
    assert len(bboxes) == 2


def test_split_by_whitespace_no_gap_returns_none():
    """전체 영역 채워진 polygon만 — gap 없음."""
    h, w = 500, 500
    big = _spa_poly("living_room", 250, 250, half=240)
    result = split_by_whitespace((h, w, 3), [], [big])
    assert result is None


def test_split_by_whitespace_empty_polygons_returns_none():
    result = split_by_whitespace((500, 500, 3), [], [])
    assert result is None


# ---- split_single_region ----


def test_split_single_region_full_image():
    bboxes, algo = split_single_region((1000, 2000, 3))
    assert algo == "single_region"
    assert bboxes == [[0.0, 0.0, 2000.0, 1000.0]]


# ---- sort_bboxes_reading_order ----


def test_sort_bboxes_reading_order_2x2_grid():
    """2×2 grid: top-left, top-right, bottom-left, bottom-right."""
    bboxes = [
        [1500.0, 1500.0, 2000.0, 2000.0],   # bottom-right
        [0.0, 0.0, 500.0, 500.0],            # top-left
        [1500.0, 0.0, 2000.0, 500.0],        # top-right
        [0.0, 1500.0, 500.0, 2000.0],        # bottom-left
    ]
    indices = sort_bboxes_reading_order(bboxes, image_h=2000)
    # 정렬 후 reading order: top-left, top-right, bottom-left, bottom-right
    sorted_bboxes = [bboxes[i] for i in indices]
    assert sorted_bboxes[0] == [0.0, 0.0, 500.0, 500.0]
    assert sorted_bboxes[1] == [1500.0, 0.0, 2000.0, 500.0]
    assert sorted_bboxes[2] == [0.0, 1500.0, 500.0, 2000.0]
    assert sorted_bboxes[3] == [1500.0, 1500.0, 2000.0, 2000.0]


def test_sort_bboxes_reading_order_empty():
    assert sort_bboxes_reading_order([], image_h=1000) == []


def test_sort_bboxes_reading_order_single():
    indices = sort_bboxes_reading_order([[0.0, 0.0, 100.0, 100.0]], image_h=1000)
    assert indices == [0]


# ---- refine_region_by_internal_whitespace (post-refinement) ----


def _square_poly(class_name: str, cx: float, cy: float, half: float = 100.0) -> dict:
    return {
        "class_id": 1,
        "class_name": class_name,
        "area": (2 * half) ** 2,
        "points": [
            [int(cx - half), int(cy - half)],
            [int(cx + half), int(cy - half)],
            [int(cx + half), int(cy + half)],
            [int(cx - half), int(cy + half)],
        ],
    }


def test_refine_internal_whitespace_horizontal_split():
    """큰 bbox + 위/아래 polygon 분포 + 중간 수평 gap → 2 sub-bbox."""
    image_shape = (2000, 1000, 3)
    bbox = [0.0, 0.0, 1000.0, 2000.0]
    # 위 영역 (y 200~600), 아래 영역 (y 1400~1800), 중간 (y 600~1400) 빈 공간
    polys = [
        _square_poly("living_room", 500, 400, half=200),    # 위
        _square_poly("kitchen", 500, 1600, half=200),       # 아래
    ]
    sub = refine_region_by_internal_whitespace(bbox, polys, image_shape)
    assert len(sub) == 2
    upper, lower = sub
    # 위쪽 bbox는 y < 1000 안에 있어야 함, 아래쪽 bbox는 y > 1000 안
    assert upper[3] < lower[1]


def test_refine_internal_whitespace_no_split_dense():
    """전체 영역 dense polygon → 1 bbox 유지."""
    image_shape = (1000, 1000, 3)
    bbox = [0.0, 0.0, 1000.0, 1000.0]
    polys = [_square_poly("living_room", 500, 500, half=480)]
    sub = refine_region_by_internal_whitespace(bbox, polys, image_shape)
    assert len(sub) == 1
    assert sub[0] == bbox


def test_refine_internal_whitespace_one_side_empty():
    """gap은 있지만 한쪽에만 polygon → 분할 안 됨 (false split 방지)."""
    image_shape = (2000, 1000, 3)
    bbox = [0.0, 0.0, 1000.0, 2000.0]
    polys = [_square_poly("living_room", 500, 200, half=150)]   # 위쪽만
    sub = refine_region_by_internal_whitespace(bbox, polys, image_shape)
    assert len(sub) == 1


def test_refine_internal_whitespace_recursive_3way_with_max_depth_2():
    """1단계 분할 후 한쪽이 다시 분할 → 3 bbox (max_depth=2 명시 호출).

    default max_depth=1에서는 2-region까지만 허용 — 본 테스트는 max_depth 인자 override 검증.
    """
    image_shape = (3000, 1000, 3)
    bbox = [0.0, 0.0, 1000.0, 3000.0]
    # 3개 클러스터: y 200~500, 1100~1400, 2300~2600
    polys = [
        _square_poly("living_room", 500, 350, half=150),
        _square_poly("kitchen", 500, 1250, half=150),
        _square_poly("entrance", 500, 2450, half=150),
    ]
    sub = refine_region_by_internal_whitespace(bbox, polys, image_shape, max_depth=2)
    assert len(sub) == 3
    sub_sorted = sorted(sub, key=lambda b: b[1])
    assert sub_sorted[0][3] < sub_sorted[1][1]
    assert sub_sorted[1][3] < sub_sorted[2][1]


def test_refine_internal_whitespace_default_max_depth_1_limits_split():
    """default max_depth=1이면 3개 클러스터여도 최대 2-region까지만."""
    image_shape = (3000, 1000, 3)
    bbox = [0.0, 0.0, 1000.0, 3000.0]
    polys = [
        _square_poly("living_room", 500, 350, half=150),
        _square_poly("kitchen", 500, 1250, half=150),
        _square_poly("entrance", 500, 2450, half=150),
    ]
    sub = refine_region_by_internal_whitespace(bbox, polys, image_shape)   # default
    assert len(sub) <= 2


def test_refine_internal_whitespace_min_subbbox_area_rejects_thin_split():
    """polygon이 거의 한쪽에 몰려 sub-bbox 한쪽이 너무 좁으면 분할 거부."""
    image_shape = (2000, 1000, 3)
    bbox = [0.0, 0.0, 1000.0, 2000.0]
    # 위 polygon 80x80 작은 것 (top thin slice) + 아래 큰 polygon
    # 위 sub-bbox 면적 비율이 20% 미만이 되도록 thin slice
    polys = [
        _square_poly("living_room", 500, 100, half=80),   # 위 thin
        _square_poly("kitchen", 500, 1500, half=400),     # 아래 large
    ]
    sub = refine_region_by_internal_whitespace(
        bbox, polys, image_shape, min_subbbox_area_ratio=0.30
    )
    # 위 sub-bbox는 면적 비율이 30% 미만이라 거부 → 1 bbox 유지
    assert len(sub) == 1


def test_refine_internal_whitespace_max_depth_zero_returns_input():
    """max_depth=0이면 분할 안 함."""
    bbox = [0.0, 0.0, 1000.0, 2000.0]
    polys = [
        _square_poly("living_room", 500, 400, half=200),
        _square_poly("kitchen", 500, 1600, half=200),
    ]
    sub = refine_region_by_internal_whitespace(bbox, polys, (2000, 1000, 3), max_depth=0)
    assert len(sub) == 1


def test_refine_internal_whitespace_empty_polygons():
    """polygon 0건이면 [bbox] 그대로 반환."""
    bbox = [0.0, 0.0, 1000.0, 1000.0]
    sub = refine_region_by_internal_whitespace(bbox, [], (1000, 1000, 3))
    assert sub == [bbox]


# ---- merge_overlapping_bboxes ----


def test_merge_overlapping_bboxes_high_iou_merges():
    """IoU >= 0.30 인 두 bbox는 union으로 merge."""
    a = [0.0, 0.0, 100.0, 100.0]
    b = [50.0, 0.0, 150.0, 100.0]   # overlap 50x100=5000, union 15000, IoU 0.33
    out = merge_overlapping_bboxes([a, b])
    assert len(out) == 1
    assert out[0] == [0.0, 0.0, 150.0, 100.0]


def test_merge_overlapping_bboxes_low_iou_keeps_separate():
    """IoU < 0.30 이면 그대로 유지."""
    a = [0.0, 0.0, 100.0, 100.0]
    b = [200.0, 0.0, 300.0, 100.0]   # overlap 0
    out = merge_overlapping_bboxes([a, b])
    assert len(out) == 2


def test_merge_overlapping_bboxes_chain_transitive():
    """A-B 겹침 + B-C 겹침이면 A,B,C 모두 1개로 union (transitive)."""
    a = [0.0, 0.0, 100.0, 100.0]
    b = [50.0, 0.0, 150.0, 100.0]    # A와 IoU 0.33
    c = [120.0, 0.0, 200.0, 100.0]   # B와 IoU = (30*100)/(100*100+80*100-30*100) = 3000/15000 = 0.20 → 미달
    # → c는 b와 IoU 0.20 < 0.30 이라 별도 region. 검증.
    out = merge_overlapping_bboxes([a, b, c])
    # A+B merge → 1 region [0,0,150,100]. C 단독 → 2 region.
    assert len(out) == 2


def test_merge_overlapping_bboxes_single_passthrough():
    out = merge_overlapping_bboxes([[0.0, 0.0, 100.0, 100.0]])
    assert out == [[0.0, 0.0, 100.0, 100.0]]


def test_merge_overlapping_bboxes_empty():
    assert merge_overlapping_bboxes([]) == []
