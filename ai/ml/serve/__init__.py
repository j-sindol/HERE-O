"""HERE:O AI 서빙 모듈 — 도면 영역분할 polygon 변환 파이프라인 (5-1+ deliverable)."""
from .benchmark import (
    format_benchmark_report,
    run_full_benchmark,
    run_inference_benchmark,
)
from .floorplan_converter import (
    SPA_CLASS_NAMES,
    STR_CLASS_NAMES,
    FloorplanConverter,
)
from .labels import SPA_LABEL_KO, STR_LABEL_KO, annotate_polygons_ko, to_ko
from .polygon_utils import extract_polygons, render_mask_from_polygons
from .metadata_extractor import (
    compute_needs_review,
    compute_overall_confidence,
    extract_metadata,
)
from .metadata_schema import (
    REQUIRED_FIELDS,
    UNKNOWN_PLACEHOLDER,
    FloorplanMetadata,
    MetadataSource,
    OCRRawEntry,
)
from .preview_assigner import (
    assign_ocr_to_regions,
    assign_polygons_to_regions,
    recompute_bbox_from_assigned,
)
from .preview_pipeline import detect_split_bboxes, run_preview_pipeline
from .preview_schema import FloorplanPreviewResult, FloorplanRegionResult
from .preview_split import (
    ANCHOR_PRIORITY,
    diagnose_internal_whitespace,
    merge_overlapping_bboxes,
    refine_region_by_internal_whitespace,
    sort_bboxes_reading_order,
    split_by_anchor,
    split_by_whitespace,
    split_single_region,
)
from .refinement import refine_polygon, refine_polygons
from .verify_polygons import evaluate_sample, evaluate_set, report_to_markdown

__all__ = [
    "FloorplanConverter",
    "STR_CLASS_NAMES",
    "SPA_CLASS_NAMES",
    "STR_LABEL_KO",
    "SPA_LABEL_KO",
    "to_ko",
    "annotate_polygons_ko",
    "extract_polygons",
    "render_mask_from_polygons",
    "refine_polygon",
    "refine_polygons",
    "evaluate_sample",
    "evaluate_set",
    "report_to_markdown",
    "run_inference_benchmark",
    "run_full_benchmark",
    "format_benchmark_report",
    # 5-4.1 metadata OCR
    "FloorplanMetadata",
    "MetadataSource",
    "OCRRawEntry",
    "REQUIRED_FIELDS",
    "UNKNOWN_PLACEHOLDER",
    "extract_metadata",
    "compute_overall_confidence",
    "compute_needs_review",
    # 5-4.3 preview split
    "FloorplanPreviewResult",
    "FloorplanRegionResult",
    "ANCHOR_PRIORITY",
    "split_by_anchor",
    "split_by_whitespace",
    "split_single_region",
    "refine_region_by_internal_whitespace",
    "merge_overlapping_bboxes",
    "diagnose_internal_whitespace",
    "sort_bboxes_reading_order",
    "assign_polygons_to_regions",
    "assign_ocr_to_regions",
    "recompute_bbox_from_assigned",
    "detect_split_bboxes",
    "run_preview_pipeline",
]
