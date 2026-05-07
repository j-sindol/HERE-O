"""5-4.3 Full preview pipeline — STR/SPA inference + OCR + split + assign + region metadata.

Flow:
1. FloorplanConverter.convert (5-4) → STR/SPA polygons
2. PaddleOCR (5-4.1, optional) → OCR boxes (skip if wrapper=None)
3. split_by_anchor → fallback split_by_whitespace → 최종 split_single_region
4. polygon/OCR centroid → region 배정
5. 2-pass — assigned polygon 기준 bbox 재계산 + padding/clamp
6. region별 metadata 재생성 (region OCR + file_stem fallback)
7. region_id deterministic sort (top-to-bottom, left-to-right)
8. FloorplanPreviewResult 조립
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from .floorplan_converter import FloorplanConverter
from .metadata_extractor import extract_metadata
from .metadata_schema import OCRRawEntry
from .ocr_paddleocr import PaddleOCRWrapper
from .postprocess.label_from_ocr import (
    annotate_spa_polygons_from_ocr,
    select_region_summary_label,
)
from .postprocess.ocr_text_classify import AliasMap, load_alias_map
from .preview_assigner import (
    assign_ocr_to_regions,
    assign_polygons_to_regions,
    recompute_bbox_from_assigned,
)
from .preview_schema import FloorplanPreviewResult, FloorplanRegionResult
from .preview_split import (
    merge_overlapping_bboxes,
    refine_region_by_internal_whitespace,
    sort_bboxes_reading_order,
    split_by_anchor,
    split_by_whitespace,
    split_single_region,
)


# 5-13: alias 사전 module-level cache (yaml 1회 로드).
# 파일 부재 시 AliasMap.empty() 반환 → 모든 polygon 이 spa_model_fallback 으로 흡수 (회귀 0).
DEFAULT_ALIAS_YAML = Path(__file__).resolve().parent.parent / "configs" / "spa_label_aliases.yaml"
_DEFAULT_ALIAS_MAP: AliasMap | None = None


def _get_default_alias_map() -> AliasMap:
    global _DEFAULT_ALIAS_MAP
    if _DEFAULT_ALIAS_MAP is None:
        _DEFAULT_ALIAS_MAP = load_alias_map(DEFAULT_ALIAS_YAML)
    return _DEFAULT_ALIAS_MAP


def detect_split_bboxes(
    image_shape: tuple[int, int, int] | tuple[int, int],
    str_polygons: list[dict],
    spa_polygons: list[dict],
) -> tuple[list[list[float]], str]:
    """알고리즘 A → C → single_region 순서로 시도."""
    a_result = split_by_anchor(spa_polygons)
    if a_result is not None:
        return a_result
    c_result = split_by_whitespace(image_shape, str_polygons, spa_polygons)
    if c_result is not None:
        return c_result
    return split_single_region(image_shape)


def run_preview_pipeline(
    image_path: str | Path,
    converter: FloorplanConverter,
    ocr_wrapper: Optional[PaddleOCRWrapper] = None,
    *,
    alias_map: Optional[AliasMap] = None,
) -> FloorplanPreviewResult:
    """E2E pipeline.

    OCR wrapper가 None이면 OCR 단계 skip → 모든 region needs_review=True
    (file_stem fallback만으로 building_type, 그 외 UNKNOWN).

    5-13: alias_map=None 이면 module default(`ai/ml/configs/spa_label_aliases.yaml`) 사용.
          파일 부재 시 empty 사전 → 모든 region label_source="spa_model_fallback" 또는 "unknown".
    """
    image_path = Path(image_path)
    if alias_map is None:
        alias_map = _get_default_alias_map()

    # 1. STR/SPA inference (5-4)
    convert_result = converter.convert(image_path)
    original_shape = convert_result["original_shape"]
    image_h, image_w = original_shape[0], original_shape[1]
    str_polygons = convert_result["STR"]["polygons"]
    spa_polygons = convert_result["SPA"]["polygons"]

    # 2. OCR (optional)
    ocr_boxes: list[OCRRawEntry] = []
    if ocr_wrapper is not None:
        try:
            ocr_boxes = ocr_wrapper.extract(image_path)
        except Exception:  # noqa: BLE001 - OCR 실패 graceful (needs_review로 흡수)
            ocr_boxes = []

    # 3. Split (A → C → single)
    initial_bboxes, algorithm = detect_split_bboxes(
        original_shape,
        str_polygons,
        spa_polygons,
    )

    # 4. Polygon/OCR 배정 (1차 bbox 기반)
    polygons_dict = {"STR": str_polygons, "SPA": spa_polygons}
    region_polygons_list = assign_polygons_to_regions(polygons_dict, initial_bboxes)

    # 4.5 Internal whitespace post-refinement — region bbox 내부 큰 gap 추가 분할
    refined_split_bboxes: list[list[float]] = []
    for bbox, region_polys in zip(initial_bboxes, region_polygons_list):
        flat_polys = list(region_polys.get("STR", [])) + list(region_polys.get("SPA", []))
        sub_bboxes = refine_region_by_internal_whitespace(
            bbox, flat_polys, original_shape
        )
        refined_split_bboxes.extend(sub_bboxes)

    # 4.6 over-split 보정 — bbox 간 IoU >= 0.30 이면 union으로 merge
    merged_bboxes = merge_overlapping_bboxes(refined_split_bboxes)

    # 4.7 polygon/OCR 재배정 — split + merge 동시 발생 시 길이 동일이되 좌표가 바뀐 케이스 보호
    region_polygons_list = assign_polygons_to_regions(polygons_dict, merged_bboxes)
    region_ocr_list = assign_ocr_to_regions(ocr_boxes, merged_bboxes)
    initial_bboxes = merged_bboxes

    # 5. 2-pass — assigned polygon 기준 bbox 재계산 + padding/clamp
    refined_bboxes = [
        recompute_bbox_from_assigned(region_polys, image_w, image_h, initial_bbox=init_bb)
        for region_polys, init_bb in zip(region_polygons_list, initial_bboxes)
    ]

    # 6. region_id deterministic sort (top-to-bottom, left-to-right)
    sort_indices = sort_bboxes_reading_order(refined_bboxes, image_h)

    # 7. region별 metadata 재생성 + 5-13 OCR semantic label + FloorplanRegionResult 조립
    file_stem = image_path.stem
    regions: list[FloorplanRegionResult] = []
    for new_idx, old_idx in enumerate(sort_indices):
        region_ocr = region_ocr_list[old_idx]
        region_polys = region_polygons_list[old_idx]
        bbox = refined_bboxes[old_idx]
        metadata = extract_metadata(region_ocr, file_stem=file_stem)

        # 5-13: SPA polygon-level semantic label + region summary label.
        annotated_spa = annotate_spa_polygons_from_ocr(
            region_polys.get("SPA", []),
            region_ocr,
            alias_map,
        )
        region_summary = select_region_summary_label(annotated_spa, region_ocr)

        regions.append(
            FloorplanRegionResult(
                region_id=f"region_{new_idx}",
                bbox=bbox,
                metadata=metadata,
                polygons={
                    "STR": region_polys.get("STR", []),
                    "SPA": annotated_spa,
                },
                needs_review=metadata.needs_review or region_summary.needs_review,
                semantic_label=region_summary.semantic_label,
                label_source=region_summary.source,
                label_matched_text=region_summary.matched_text,
                label_confidence=region_summary.confidence,
            )
        )

    return FloorplanPreviewResult(
        source_image=str(image_path),
        original_shape=list(original_shape),
        is_multi_unit=len(regions) >= 2,
        regions=regions,
        split_algorithm=algorithm,
    )
