"""metadata_schema.py 단위 테스트 — Pydantic validation."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from ml.serve.metadata_schema import (
    REQUIRED_FIELDS,
    UNKNOWN_PLACEHOLDER,
    FloorplanMetadata,
    MetadataSource,
    OCRRawEntry,
)


# ---- OCRRawEntry ----


def _valid_bbox() -> list[list[float]]:
    return [[0.0, 0.0], [10.0, 0.0], [10.0, 5.0], [0.0, 5.0]]


def test_ocr_raw_entry_valid():
    entry = OCRRawEntry(text="래미안", bbox=_valid_bbox(), confidence=0.92)
    assert entry.text == "래미안"
    assert entry.confidence == 0.92


def test_ocr_raw_entry_bbox_must_have_4_points():
    with pytest.raises(ValidationError, match="bbox must have 4 points"):
        OCRRawEntry(text="x", bbox=[[0, 0], [1, 1], [2, 2]], confidence=0.5)


def test_ocr_raw_entry_bbox_each_point_2_coords():
    bbox = [[0, 0], [1, 1], [2, 2, 3], [3, 3]]
    with pytest.raises(ValidationError, match="must have 2 coords"):
        OCRRawEntry(text="x", bbox=bbox, confidence=0.5)


def test_ocr_raw_entry_confidence_range():
    with pytest.raises(ValidationError):
        OCRRawEntry(text="x", bbox=_valid_bbox(), confidence=1.5)
    with pytest.raises(ValidationError):
        OCRRawEntry(text="x", bbox=_valid_bbox(), confidence=-0.1)


# ---- FloorplanMetadata ----


def _minimal_metadata(**overrides) -> FloorplanMetadata:
    base: dict = {
        "complex_name": "래미안",
        "drawing_title": "84A 평면도",
        "building_type": "APT",
        "unit_type": "84A",
    }
    base.update(overrides)
    return FloorplanMetadata(**base)


def test_metadata_minimal_required_fields():
    md = _minimal_metadata()
    assert md.complex_name == "래미안"
    assert md.area_sqm is None
    assert md.source == MetadataSource.OCR
    assert md.needs_review is False
    assert md.field_confidence == {}


def test_metadata_required_fields_constant():
    """REQUIRED_FIELDS와 schema 필수 필드 정합."""
    expected = {"complex_name", "drawing_title", "building_type", "unit_type"}
    assert set(REQUIRED_FIELDS) == expected


def test_metadata_unknown_placeholder_allowed():
    """UNKNOWN placeholder는 string field에 허용 (추출 실패 케이스)."""
    md = _minimal_metadata(complex_name=UNKNOWN_PLACEHOLDER)
    assert md.complex_name == UNKNOWN_PLACEHOLDER


def test_metadata_extra_field_forbidden():
    with pytest.raises(ValidationError):
        FloorplanMetadata(
            complex_name="x", drawing_title="x", building_type="APT", unit_type="84A",
            unknown_field="boom",
        )


def test_metadata_field_confidence_keys_must_be_schema_fields():
    with pytest.raises(ValidationError, match="not in schema fields"):
        _minimal_metadata(field_confidence={"bogus_field": 0.5})


def test_metadata_field_confidence_value_range():
    with pytest.raises(ValidationError, match="out of"):
        _minimal_metadata(field_confidence={"complex_name": 1.5})


def test_metadata_overall_confidence_range():
    with pytest.raises(ValidationError):
        _minimal_metadata(overall_confidence=1.2)


def test_metadata_source_enum_values():
    assert MetadataSource.OCR.value == "ocr"
    assert MetadataSource.OCR_LLM.value == "ocr_llm"
    assert MetadataSource.MANUAL.value == "manual"


def test_metadata_json_roundtrip():
    """Pydantic JSON 직렬화/역직렬화 정합."""
    md = _minimal_metadata(
        area_sqm=84.5,
        pyeong=25.5,
        field_confidence={"complex_name": 0.9, "unit_type": 0.8},
        overall_confidence=0.85,
        raw_ocr_text=[OCRRawEntry(text="x", bbox=_valid_bbox(), confidence=0.9)],
    )
    json_str = md.model_dump_json()
    md2 = FloorplanMetadata.model_validate_json(json_str)
    assert md2 == md


def test_metadata_raw_ocr_text_list():
    boxes = [
        OCRRawEntry(text="래미안", bbox=_valid_bbox(), confidence=0.95),
        OCRRawEntry(text="84A", bbox=_valid_bbox(), confidence=0.88),
    ]
    md = _minimal_metadata(raw_ocr_text=boxes)
    assert len(md.raw_ocr_text) == 2
