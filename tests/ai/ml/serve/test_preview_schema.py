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
    # 5-13 신규 필드 default
    assert r.semantic_label is None
    assert r.label_source == "unknown"
    assert r.label_matched_text is None
    assert r.label_confidence == 0.0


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


# ---- 5-13 semantic label 필드 (S14P31A206-490) ----


def test_region_semantic_label_accepts_string():
    r = _minimal_region(
        semantic_label="lecture_room",
        label_source="ocr_text_match",
        label_matched_text="강의장",
        label_confidence=0.86,
    )
    assert r.semantic_label == "lecture_room"
    assert r.label_source == "ocr_text_match"
    assert r.label_matched_text == "강의장"
    assert r.label_confidence == 0.86


def test_region_label_source_literal_only():
    with pytest.raises(ValidationError):
        _minimal_region(label_source="bogus_source")


def test_region_label_source_all_literals_valid():
    for src in ("ocr_text_match", "spa_model_fallback", "mixed", "unknown"):
        r = _minimal_region(label_source=src)
        assert r.label_source == src


def test_region_label_confidence_range():
    # 음수 거부
    with pytest.raises(ValidationError):
        _minimal_region(label_confidence=-0.1)
    # 1.0 초과 거부
    with pytest.raises(ValidationError):
        _minimal_region(label_confidence=1.1)
    # 경계값 허용
    assert _minimal_region(label_confidence=0.0).label_confidence == 0.0
    assert _minimal_region(label_confidence=1.0).label_confidence == 1.0


def test_preview_json_roundtrip_with_semantic_fields():
    pr = FloorplanPreviewResult(
        source_image="/x.png", original_shape=[709, 1289, 3],
        is_multi_unit=True,
        regions=[
            _minimal_region(
                region_id="region_0",
                semantic_label="lecture_room",
                label_source="ocr_text_match",
                label_matched_text="강의장 #1",
                label_confidence=0.86,
            ),
            _minimal_region(
                region_id="region_1",
                semantic_label="bedroom",
                label_source="spa_model_fallback",
                label_confidence=0.5,
            ),
        ],
        split_algorithm="anchor_living_room",
    )
    json_str = pr.model_dump_json()
    pr2 = FloorplanPreviewResult.model_validate_json(json_str)
    assert pr2 == pr
    assert pr2.regions[0].semantic_label == "lecture_room"
    assert pr2.regions[1].label_source == "spa_model_fallback"
    assert pr2.regions[1].label_matched_text is None
