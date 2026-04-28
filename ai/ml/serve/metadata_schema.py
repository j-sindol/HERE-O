"""5-4.1 도면 메타데이터 schema (Pydantic v2).

12 필드 + source enum:
  필수 4    : complex_name, drawing_title, building_type, unit_type
  선택 3    : area_sqm, pyeong, household_or_unit_id
  Confidence 2: field_confidence (dict), overall_confidence
  메타 3    : needs_review, source, raw_ocr_text

source enum 값:
  - "ocr"     : PaddleOCR 추출만 사용 (5-4.1 본 task)
  - "ocr_llm" : OCR + LLM 정규화 보조 (5-4.2 후속 — 본 task scope 외)
  - "manual"  : 사용자 수동 입력/보정

OCRRawEntry는 PaddleOCR 출력 1건의 정형화. bbox는 quadrilateral (4점 × 2좌표).
"""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


REQUIRED_FIELDS: tuple[str, ...] = (
    "complex_name",
    "drawing_title",
    "building_type",
    "unit_type",
)
"""overall_confidence 계산 + needs_review 판정에 사용되는 필수 식별 필드."""

UNKNOWN_PLACEHOLDER = "UNKNOWN"


class MetadataSource(str, Enum):
    """metadata 생성 출처."""
    OCR = "ocr"
    OCR_LLM = "ocr_llm"
    MANUAL = "manual"


class OCRRawEntry(BaseModel):
    """PaddleOCR 출력 1건 정형화.

    bbox: 4점 quadrilateral. 각 점은 [x, y] float.
    confidence: 0~1 범위.
    """
    model_config = ConfigDict(extra="forbid")

    text: str
    bbox: list[list[float]]
    confidence: float = Field(..., ge=0.0, le=1.0)

    @field_validator("bbox")
    @classmethod
    def _validate_bbox(cls, v: list[list[float]]) -> list[list[float]]:
        if len(v) != 4:
            raise ValueError(f"bbox must have 4 points, got {len(v)}")
        for i, point in enumerate(v):
            if len(point) != 2:
                raise ValueError(f"bbox[{i}] must have 2 coords [x, y], got {len(point)}")
            for j, coord in enumerate(point):
                if not isinstance(coord, (int, float)):
                    raise ValueError(f"bbox[{i}][{j}] must be numeric, got {type(coord)}")
        return v


class FloorplanMetadata(BaseModel):
    """도면 1장 metadata schema (필수/선택 포함 12개 필드 + source enum).

    overall_confidence 계산 정책:
        REQUIRED_FIELDS의 평균 (각 필드 weight 동일).
        누락 또는 추출 실패 필드(`UNKNOWN`)의 confidence는 0.0으로 간주.
        식: mean(field_confidence.get(k, 0.0) for k in REQUIRED_FIELDS)

    needs_review 트리거:
        - overall_confidence < threshold (기본 0.7)
        - OR REQUIRED_FIELDS 중 어느 하나라도 `UNKNOWN` placeholder
        - OR REQUIRED_FIELDS 중 어느 하나의 confidence < 0.5
        구체 정책은 metadata_extractor.compute_needs_review 참조.
    """
    model_config = ConfigDict(extra="forbid")

    # 식별 필수 4
    complex_name: str
    drawing_title: str
    building_type: str
    unit_type: str

    # 식별 선택 3
    area_sqm: Optional[float] = None
    pyeong: Optional[float] = None
    household_or_unit_id: Optional[str] = None

    # Confidence 2
    field_confidence: dict[str, float] = Field(default_factory=dict)
    overall_confidence: float = Field(default=0.0, ge=0.0, le=1.0)

    # 메타 3
    needs_review: bool = False
    source: MetadataSource = MetadataSource.OCR
    raw_ocr_text: list[OCRRawEntry] = Field(default_factory=list)

    @field_validator("field_confidence")
    @classmethod
    def _validate_field_confidence(cls, v: dict[str, float]) -> dict[str, float]:
        """field_confidence 값은 0~1, 키는 schema 필드명만 허용."""
        allowed_keys = {
            "complex_name", "drawing_title", "building_type", "unit_type",
            "area_sqm", "pyeong", "household_or_unit_id",
        }
        for key, conf in v.items():
            if key not in allowed_keys:
                raise ValueError(
                    f"field_confidence key '{key}' not in schema fields {allowed_keys}"
                )
            if not 0.0 <= conf <= 1.0:
                raise ValueError(f"field_confidence['{key}']={conf} out of [0,1]")
        return v
