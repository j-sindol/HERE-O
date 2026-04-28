"""5-4.3 FloorplanPreviewResult / FloorplanRegionResult schema 검증."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from ml.serve.metadata_schema import FloorplanMetadata, MetadataSource
from ml.serve.preview_schema import FloorplanPreviewResult, FloorplanRegionResult


def _minimal_metadata(**overrides) -> FloorplanMetadata:
    base = {
        "complex_name": "래미안",
        "drawing_title": "84A 평면도",
        "building_type": "APT",
        "unit_type": "84A",
    }
    base.update(overrides)
    return FloorplanMetadata(**base)


def _minimal_region(**overrides) -> FloorplanRegionResult:
    base = {
        "region_id": "region_0",
        "bbox": [0.0, 0.0, 100.0, 100.0],
        "metadata": _minimal_metadata(),
        "polygons": {"STR": [], "SPA": []},
        "needs_review": False,
    }
    base.update(overrides)
    return FloorplanRegionResult(**base)


# ---- FloorplanRegionResult ----


def test_region_minimal_valid():
    r = _minimal_region()
    assert r.region_id == "region_0"
    assert r.crop_path is None
    assert r.crop_info is None


def test_region_bbox_must_have_4_values():
    with pytest.raises(ValidationError, match="bbox must be"):
        _minimal_region(bbox=[0.0, 0.0, 100.0])


def test_region_bbox_xy_order_invalid():
    with pytest.raises(ValidationError, match="invalid bbox"):
        _minimal_region(bbox=[100.0, 0.0, 50.0, 100.0])   # x_max < x_min


def test_region_bbox_negative_coord():
    with pytest.raises(ValidationError, match="non-negative"):
        _minimal_region(bbox=[-10.0, 0.0, 100.0, 100.0])


def test_region_polygons_keys_str_spa_only():
    with pytest.raises(ValidationError, match="polygons keys"):
        _minimal_region(polygons={"STR": [], "OBJ": []})


def test_region_extra_field_forbidden():
    with pytest.raises(ValidationError):
        FloorplanRegionResult(
            region_id="x", bbox=[0, 0, 10, 10],
            metadata=_minimal_metadata(),
            polygons={"STR": [], "SPA": []},
            unknown_field="boom",
        )


# ---- FloorplanPreviewResult ----


def test_preview_minimal_valid():
    pr = FloorplanPreviewResult(
        source_image="/path/to/x.png",
        original_shape=[3508, 4963, 3],
        is_multi_unit=False,
        regions=[_minimal_region()],
        split_algorithm="single_region",
    )
    assert pr.is_multi_unit is False
    assert len(pr.regions) == 1


def test_preview_regions_must_be_non_empty():
    with pytest.raises(ValidationError, match="at least 1 entry"):
        FloorplanPreviewResult(
            source_image="/x", original_shape=[3508, 4963, 3],
            is_multi_unit=False, regions=[], split_algorithm="single_region",
        )


def test_preview_original_shape_must_be_3():
    with pytest.raises(ValidationError, match="must be"):
        FloorplanPreviewResult(
            source_image="/x", original_shape=[3508, 4963],
            is_multi_unit=False, regions=[_minimal_region()],
            split_algorithm="single_region",
        )


def test_preview_json_roundtrip():
    pr = FloorplanPreviewResult(
        source_image="/x.png", original_shape=[3508, 4963, 3],
        is_multi_unit=True,
        regions=[_minimal_region(region_id="region_0"), _minimal_region(region_id="region_1")],
        split_algorithm="anchor_living_room",
    )
    json_str = pr.model_dump_json()
    pr2 = FloorplanPreviewResult.model_validate_json(json_str)
    assert pr2 == pr
    assert pr2.regions[1].metadata.source == MetadataSource.OCR


def test_preview_extra_field_forbidden():
    with pytest.raises(ValidationError):
        FloorplanPreviewResult(
            source_image="/x", original_shape=[3508, 4963, 3],
            is_multi_unit=False, regions=[_minimal_region()],
            split_algorithm="single_region",
            unknown="boom",
        )
