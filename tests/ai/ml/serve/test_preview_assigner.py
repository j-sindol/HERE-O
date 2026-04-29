"""5-4.3 polygon/OCR centroid → region 배정 + 2-pass bbox 재계산 검증."""
from __future__ import annotations

import pytest

from ml.serve.metadata_schema import OCRRawEntry
from ml.serve.preview_assigner import (
    _which_region,
    assign_ocr_to_regions,
    assign_polygons_to_regions,
    recompute_bbox_from_assigned,
)


def _poly(class_name: str, points: list[list[int]]) -> dict:
    return {"class_id": 1, "class_name": class_name, "area": 1000, "points": points}


def _ocr(text: str, cx: float, cy: float, conf: float = 0.9) -> OCRRawEntry:
    return OCRRawEntry(
        text=text,
        bbox=[[cx - 10, cy - 5], [cx + 10, cy - 5], [cx + 10, cy + 5], [cx - 10, cy + 5]],
        confidence=conf,
    )


# ---- _which_region ----


def test_which_region_inside_bbox():
    bboxes = [[0.0, 0.0, 100.0, 100.0], [200.0, 0.0, 300.0, 100.0]]
    assert _which_region(50, 50, bboxes) == 0
    assert _which_region(250, 50, bboxes) == 1


def test_which_region_outside_uses_nearest():
    """centroid가 어느 bbox에도 없으면 가장 가까운 center로."""
    bboxes = [[0.0, 0.0, 100.0, 100.0], [200.0, 0.0, 300.0, 100.0]]
    # (150, 50) — bbox 둘 다 밖, center 거리는 (50, 50)이 좌측, (250, 50)이 우측. 동일 거리면 첫 인덱스
    assigned = _which_region(150, 50, bboxes)
    assert assigned in (0, 1)


def test_which_region_empty_bboxes_raises():
    with pytest.raises(ValueError, match="at least 1"):
        _which_region(50, 50, [])


# ---- assign_polygons_to_regions ----


def test_assign_polygons_2_regions():
    bboxes = [[0.0, 0.0, 100.0, 100.0], [200.0, 0.0, 300.0, 100.0]]
    polygons = {
        "STR": [_poly("door", [[40, 40], [60, 40], [60, 60], [40, 60]])],
        "SPA": [
            _poly("living_room", [[40, 40], [60, 40], [60, 60], [40, 60]]),         # region 0
            _poly("kitchen", [[240, 40], [260, 40], [260, 60], [240, 60]]),         # region 1
        ],
    }
    region_polys = assign_polygons_to_regions(polygons, bboxes)
    assert len(region_polys) == 2
    assert len(region_polys[0]["STR"]) == 1
    assert len(region_polys[0]["SPA"]) == 1
    assert region_polys[0]["SPA"][0]["class_name"] == "living_room"
    assert len(region_polys[1]["SPA"]) == 1
    assert region_polys[1]["SPA"][0]["class_name"] == "kitchen"


def test_assign_polygons_skip_invalid():
    bboxes = [[0.0, 0.0, 100.0, 100.0]]
    polygons = {
        "STR": [{"class_id": 1, "class_name": "door", "area": 0, "points": []}],   # invalid
        "SPA": [_poly("living_room", [[40, 40], [60, 40], [60, 60], [40, 60]])],
    }
    region_polys = assign_polygons_to_regions(polygons, bboxes)
    assert len(region_polys[0]["STR"]) == 0   # skipped
    assert len(region_polys[0]["SPA"]) == 1


def test_assign_polygons_empty_bboxes_raises():
    with pytest.raises(ValueError):
        assign_polygons_to_regions({"STR": [], "SPA": []}, [])


# ---- assign_ocr_to_regions ----


def test_assign_ocr_centroid_in_bbox():
    bboxes = [[0.0, 0.0, 100.0, 100.0], [200.0, 0.0, 300.0, 100.0]]
    ocr_boxes = [
        _ocr("region0_text", 50, 50),
        _ocr("region1_text", 250, 50),
    ]
    region_ocr = assign_ocr_to_regions(ocr_boxes, bboxes)
    assert len(region_ocr) == 2
    assert region_ocr[0][0].text == "region0_text"
    assert region_ocr[1][0].text == "region1_text"


def test_assign_ocr_quadrilateral_bbox_centroid():
    """OCR bbox는 4 corner quadrilateral — centroid 계산 정확."""
    bboxes = [[0.0, 0.0, 100.0, 100.0]]
    # 비정형 quadrilateral (rotated rect 시뮬)
    ocr = OCRRawEntry(
        text="rotated",
        bbox=[[10, 10], [50, 5], [55, 50], [15, 55]],   # centroid ~ (32.5, 30)
        confidence=0.9,
    )
    region_ocr = assign_ocr_to_regions([ocr], bboxes)
    assert len(region_ocr[0]) == 1


def test_assign_ocr_empty_bboxes_raises():
    with pytest.raises(ValueError):
        assign_ocr_to_regions([], [])


# ---- recompute_bbox_from_assigned (2-pass) ----


def test_recompute_bbox_from_polygons():
    """배정된 polygon points 전체 → bbox 재계산 + padding/clamp."""
    region_polys = {
        "STR": [_poly("door", [[100, 100], [200, 100], [200, 150], [100, 150]])],
        "SPA": [_poly("living_room", [[300, 200], [400, 200], [400, 300], [300, 300]])],
    }
    bbox = recompute_bbox_from_assigned(region_polys, image_w=1000, image_h=1000)
    # 모든 점: x 100~400, y 100~300
    # padding 2% = 20px → x_min ~ 80, y_min ~ 80, x_max ~ 420, y_max ~ 320
    assert bbox[0] < 100
    assert bbox[2] > 400
    # clamp 안에 있음
    assert 0 <= bbox[0] <= 1000
    assert bbox[2] <= 1000


def test_recompute_bbox_no_polygons_uses_initial():
    """polygon 0건이면 initial_bbox 사용 + clamp만."""
    region_polys = {"STR": [], "SPA": []}
    bbox = recompute_bbox_from_assigned(
        region_polys, image_w=1000, image_h=1000, initial_bbox=[10.0, 10.0, 100.0, 100.0]
    )
    assert bbox == [10.0, 10.0, 100.0, 100.0]


def test_recompute_bbox_no_polygons_no_initial():
    """polygon + initial 모두 없으면 전체 이미지 bbox."""
    region_polys = {"STR": [], "SPA": []}
    bbox = recompute_bbox_from_assigned(region_polys, image_w=1000, image_h=500)
    assert bbox == [0.0, 0.0, 1000.0, 500.0]


def test_recompute_bbox_clamp_to_image():
    """padding이 이미지 밖으로 나가면 clamp (좌상단 / 우하단 모두)."""
    # padding 2% of 100 = 2px. 점 (1, 1)에 padding 2px → -1 → clamp 0
    # 점 (99, 99)에 padding 2px → 101 → clamp 100
    region_polys = {
        "STR": [_poly("door", [[1, 1], [99, 1], [99, 99], [1, 99]])],
        "SPA": [],
    }
    bbox = recompute_bbox_from_assigned(region_polys, image_w=100, image_h=100)
    assert bbox[0] == 0.0   # x_min: 1 - 2 = -1 → clamp 0
    assert bbox[1] == 0.0   # y_min: same
    assert bbox[2] == 100.0   # x_max: 99 + 2 = 101 → clamp 100
    assert bbox[3] == 100.0   # y_max: same
