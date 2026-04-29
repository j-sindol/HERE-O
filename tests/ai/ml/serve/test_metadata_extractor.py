"""metadata_extractor.py 단위 테스트 — Mock OCRRawEntry 합성, PaddleOCR 무관."""
from __future__ import annotations

from ml.serve.metadata_extractor import (
    DEFAULT_NEEDS_REVIEW_FIELD,
    DEFAULT_NEEDS_REVIEW_OVERALL,
    compute_needs_review,
    compute_overall_confidence,
    extract_metadata,
)
from ml.serve.metadata_schema import (
    REQUIRED_FIELDS,
    UNKNOWN_PLACEHOLDER,
    MetadataSource,
    OCRRawEntry,
)


def _box(text: str, conf: float = 0.9) -> OCRRawEntry:
    return OCRRawEntry(
        text=text,
        bbox=[[0.0, 0.0], [10.0, 0.0], [10.0, 5.0], [0.0, 5.0]],
        confidence=conf,
    )


# ---- compute_overall_confidence ----


def test_overall_confidence_full_required():
    fc = {k: 0.9 for k in REQUIRED_FIELDS}
    assert compute_overall_confidence(fc) == 0.9


def test_overall_confidence_missing_treated_as_zero():
    fc = {"complex_name": 1.0, "drawing_title": 1.0}   # building_type, unit_type 누락
    expected = (1.0 + 1.0 + 0.0 + 0.0) / 4
    assert compute_overall_confidence(fc) == expected


def test_overall_confidence_empty():
    assert compute_overall_confidence({}) == 0.0


# ---- compute_needs_review ----


def test_needs_review_overall_below_threshold():
    md = {k: "x" for k in REQUIRED_FIELDS}
    fc = {k: 0.6 for k in REQUIRED_FIELDS}
    assert compute_needs_review(md, fc, overall_confidence=0.6) is True


def test_needs_review_unknown_required():
    md = {**{k: "x" for k in REQUIRED_FIELDS}, "complex_name": UNKNOWN_PLACEHOLDER}
    fc = {k: 0.95 for k in REQUIRED_FIELDS}
    assert compute_needs_review(md, fc, overall_confidence=0.95) is True


def test_needs_review_field_below_threshold():
    md = {k: "x" for k in REQUIRED_FIELDS}
    fc = {**{k: 0.95 for k in REQUIRED_FIELDS}, "unit_type": 0.3}
    assert compute_needs_review(md, fc, overall_confidence=0.85) is True


def test_needs_review_all_pass():
    md = {k: "x" for k in REQUIRED_FIELDS}
    fc = {k: 0.9 for k in REQUIRED_FIELDS}
    assert compute_needs_review(md, fc, overall_confidence=0.9) is False


# ---- extract_metadata — happy path ----


def test_extract_metadata_typical_apt():
    boxes = [
        _box("래미안 청계", 0.95),
        _box("84A 평면도", 0.92),
        _box("84A형", 0.88),
        _box("83.99 m²", 0.85),
        _box("25.4평", 0.82),
    ]
    md = extract_metadata(boxes, file_stem="APT_FP_STR_007564746")
    assert md.building_type == "APT"   # 파일명 fallback
    assert md.unit_type == "84A"
    assert md.area_sqm == 83.99
    assert md.pyeong == 25.4
    assert md.source == MetadataSource.OCR
    assert len(md.raw_ocr_text) == 5
    # 식별 후보 2 — confidence 최고 2건이 complex/title
    assert md.complex_name in {"래미안 청계", "84A 평면도", "84A형"}


def test_extract_metadata_deh_filename_fallback():
    boxes = [_box("주택 도면", 0.9), _box("99형", 0.88)]
    md = extract_metadata(boxes, file_stem="DEH_FP_STR_189546632")
    assert md.building_type == "DEH"


def test_extract_metadata_unknown_when_filename_no_match():
    """파일명 prefix 매칭 안되면 building_type=UNKNOWN."""
    boxes = [_box("text1", 0.9), _box("text2", 0.85)]
    md = extract_metadata(boxes, file_stem="random_filename_xyz")
    assert md.building_type == UNKNOWN_PLACEHOLDER
    assert md.needs_review is True


def test_extract_metadata_unit_type_two_letter_suffix():
    """`14PA형`, `84AB형` 같은 2자 알파벳 suffix unit_type 추출.

    실측 evidence (APT_FP_STR_014442174) — '14PA형단위세대'가 OCR 인식되었으나
    이전 regex `[A-Za-z]?`는 1자만 허용해 매칭 실패. 2자 허용으로 보강.
    """
    boxes = [_box("14PA형 단위세대", 0.85)]
    md = extract_metadata(boxes, file_stem="APT_FP_STR_014442174")
    assert md.unit_type == "14PA"

    boxes2 = [_box("84AB형", 0.9)]
    md2 = extract_metadata(boxes2, file_stem="APT_FP_STR_001")
    assert md2.unit_type == "84AB"


def test_extract_metadata_unit_type_failure_unknown():
    """unit_type OCR 실패 → UNKNOWN + needs_review (raise X)."""
    boxes = [_box("래미안", 0.95)]   # unit_type 패턴 없음
    md = extract_metadata(boxes, file_stem="APT_FP_STR_001")
    assert md.unit_type == UNKNOWN_PLACEHOLDER
    assert md.needs_review is True
    # 실패해도 UNKNOWN으로 schema 채워짐 (raise 없음)


def test_extract_metadata_drawing_title_filename_fallback():
    """drawing_title 후보 부족 시 file_stem 사용."""
    boxes = [_box("complex 후보 1", 0.95)]   # 1건만 → drawing_title은 fallback
    md = extract_metadata(boxes, file_stem="APT_FP_STR_001")
    assert md.drawing_title == "APT_FP_STR_001"
    assert md.field_confidence.get("drawing_title", 0.0) == 0.5


def test_extract_metadata_all_empty_boxes():
    """OCR 결과 0건 — 모든 필수 UNKNOWN, needs_review=True."""
    md = extract_metadata([], file_stem="random")
    for k in REQUIRED_FIELDS:
        assert getattr(md, k) == UNKNOWN_PLACEHOLDER or getattr(md, k) == "random"
    assert md.needs_review is True
    assert md.overall_confidence < DEFAULT_NEEDS_REVIEW_OVERALL


# ---- field_confidence keys = schema 필드명 ----


def test_extract_metadata_field_confidence_keys_match_schema():
    """field_confidence 키는 schema 필수/선택 필드명만 포함."""
    boxes = [
        _box("래미안", 0.95),
        _box("84A", 0.88),
        _box("99 m²", 0.8),
        _box("30평", 0.75),
    ]
    md = extract_metadata(boxes, file_stem="APT_FP_STR_001")
    allowed = {
        "complex_name", "drawing_title", "building_type", "unit_type",
        "area_sqm", "pyeong", "household_or_unit_id",
    }
    assert set(md.field_confidence.keys()) <= allowed


def test_extract_metadata_overall_confidence_within_range():
    boxes = [_box("text", 0.9)] * 5
    md = extract_metadata(boxes, file_stem="APT_FP_STR_001")
    assert 0.0 <= md.overall_confidence <= 1.0


def test_extract_metadata_thresholds_override():
    """needs_review 임계 override 동작 — strict는 임계 높아 무조건 review."""
    boxes = [_box("래미안", 0.95), _box("84A형", 0.95)]
    md_strict = extract_metadata(boxes, file_stem="APT_FP_STR_001", overall_threshold=0.99)
    assert md_strict.needs_review is True


def test_default_thresholds_constants():
    assert DEFAULT_NEEDS_REVIEW_OVERALL == 0.7
    assert DEFAULT_NEEDS_REVIEW_FIELD == 0.5
