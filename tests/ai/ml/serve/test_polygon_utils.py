"""polygon_utils 단위 테스트 (모델 의존성 없음, 빠름)."""
from __future__ import annotations

import numpy as np

from ml.serve.polygon_utils import (
    contour_to_orthogonal_polygon,
    extract_polygons,
    remove_collinear_points,
    remove_consecutive_duplicates,
    render_mask_from_polygons,
    smooth_mask,
)


def test_remove_consecutive_duplicates_basic():
    points = [(0, 0), (0, 0), (1, 0), (1, 0), (1, 1)]
    assert remove_consecutive_duplicates(points) == [[0, 0], [1, 0], [1, 1]]


def test_remove_consecutive_duplicates_closes_loop():
    """첫·마지막 점이 같으면 마지막을 제거 (orthogonal polygon은 closed)."""
    points = [(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)]
    assert remove_consecutive_duplicates(points) == [[0, 0], [1, 0], [1, 1], [0, 1]]


def test_remove_collinear_points():
    """직선 위의 중간 점 제거."""
    points = [[0, 0], [5, 0], [10, 0], [10, 10], [0, 10]]
    result = remove_collinear_points(points)
    # [5, 0]은 [0, 0]과 [10, 0] 사이 직선상 → 제거
    assert [5, 0] not in result
    assert len(result) == 4


def test_remove_collinear_points_too_few():
    """3 미만이면 그대로 반환."""
    points = [[0, 0], [1, 1]]
    assert remove_collinear_points(points) == points


def test_smooth_mask_no_morphology_change_for_clean_input():
    """깨끗한 사각형 mask는 dilation/erosion으로 거의 동일하게 유지."""
    mask = np.zeros((100, 100), dtype=np.uint8)
    mask[20:80, 20:80] = 5
    smoothed = smooth_mask(mask, cls_id=5, kernel_size=3)
    # dilation+erosion은 사각형 그대로 유지 (kernel 작음)
    assert smoothed.shape == mask.shape
    assert smoothed[40, 40] == 1


def test_extract_polygons_simple_rectangle():
    """단일 사각형 mask → 1개 polygon 추출."""
    mask = np.zeros((100, 100), dtype=np.uint8)
    mask[20:80, 20:80] = 1  # 60x60 = 3600 area > min_area 200
    class_names = {1: "test_room"}
    polygons = extract_polygons(mask, class_names, min_area=100)
    assert len(polygons) == 1
    assert polygons[0]["class_name"] == "test_room"
    assert polygons[0]["class_id"] == 1
    assert len(polygons[0]["points"]) >= 3


def test_extract_polygons_below_min_area_skipped():
    """min_area 미달 영역은 제외."""
    mask = np.zeros((100, 100), dtype=np.uint8)
    mask[10:15, 10:15] = 1  # 5x5 = 25 area
    polygons = extract_polygons(mask, {1: "tiny"}, min_area=200)
    assert polygons == []


def test_render_mask_from_polygons_roundtrip():
    """polygon → mask 렌더링이 입력과 같은 class_id 결과 생성."""
    polygons = [
        {
            "class_id": 1,
            "class_name": "room",
            "area": 100.0,
            "points": [[10, 10], [50, 10], [50, 50], [10, 50]],
        }
    ]
    mask = render_mask_from_polygons(polygons, height=100, width=100)
    assert mask.shape == (100, 100)
    assert mask[30, 30] == 1
    assert mask[5, 5] == 0


def test_contour_to_orthogonal_polygon_empty():
    """빈 contour 입력 → 빈 결과."""
    contour = np.array([]).reshape(0, 1, 2).astype(np.int32)
    assert contour_to_orthogonal_polygon(contour) == []
