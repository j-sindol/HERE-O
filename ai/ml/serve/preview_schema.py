"""5-4.3 Floorplan preview wrapper schema.

Preview 이미지 한 장 = 여러 region (sub-floorplan) 가능.
각 region은 5-4.1 FloorplanMetadata + STR/SPA polygon 세트를 보유.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, field_validator

from .metadata_schema import FloorplanMetadata


class FloorplanRegionResult(BaseModel):
    """단일 region (sub-floorplan) 결과.

    bbox는 [x_min, y_min, x_max, y_max] 이미지 좌표계.
    metadata는 region별 OCR로 재생성 (전체 이미지 metadata 복사 X).
    polygons는 {"STR": [...], "SPA": [...]} 형식.
    crop_path/crop_info는 1차 scope 외 (None) — 5-4.3 후속에서 crop 재추론 시 채움.
    """
    model_config = ConfigDict(extra="forbid")

    region_id: str
    bbox: list[float]
    metadata: FloorplanMetadata
    polygons: dict[str, list[dict]]
    needs_review: bool = False
    crop_path: Optional[str] = None
    crop_info: Optional[dict] = None

    @field_validator("bbox")
    @classmethod
    def _validate_bbox(cls, v: list[float]) -> list[float]:
        if len(v) != 4:
            raise ValueError(f"bbox must be [x_min, y_min, x_max, y_max], got {len(v)} values")
        x_min, y_min, x_max, y_max = v
        if x_max <= x_min or y_max <= y_min:
            raise ValueError(f"invalid bbox (x/y order): {v}")
        if any(c < 0 for c in v):
            raise ValueError(f"bbox coords must be non-negative: {v}")
        return v

    @field_validator("polygons")
    @classmethod
    def _validate_polygons_keys(cls, v: dict[str, list[dict]]) -> dict[str, list[dict]]:
        allowed = {"STR", "SPA"}
        if set(v.keys()) - allowed:
            raise ValueError(f"polygons keys must be subset of {allowed}, got {set(v.keys())}")
        return v


class FloorplanPreviewResult(BaseModel):
    """Preview 전체 결과 wrapper.

    is_multi_unit = (len(regions) >= 2). single-region fallback도 1개는 보장.
    split_algorithm은 사용된 알고리즘 라벨:
      - "anchor_living_room" / "anchor_kitchen" / "anchor_entrance" / "anchor_bathroom"
      - "whitespace_horizontal" / "whitespace_vertical"
      - "single_region" (최종 fallback)
    """
    model_config = ConfigDict(extra="forbid")

    source_image: str
    original_shape: list[int]
    is_multi_unit: bool
    regions: list[FloorplanRegionResult]
    split_algorithm: str

    @field_validator("regions")
    @classmethod
    def _validate_regions_non_empty(cls, v: list[FloorplanRegionResult]) -> list[FloorplanRegionResult]:
        if len(v) == 0:
            raise ValueError(
                "regions must have at least 1 entry (single-region fallback should ensure this)"
            )
        return v

    @field_validator("original_shape")
    @classmethod
    def _validate_shape(cls, v: list[int]) -> list[int]:
        if len(v) != 3:
            raise ValueError(f"original_shape must be [H, W, C], got {len(v)} values")
        return v
