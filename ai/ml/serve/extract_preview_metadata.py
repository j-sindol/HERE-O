"""5-4.3 CLI — Preview 이미지 → FloorplanPreviewResult JSON.

사용:
    cd ai
    uv run python -m ml.serve.extract_preview_metadata \\
        --image "<path>/APT_FP_STR_007564746.PNG" \\
        --out outputs/preview_result.json [--no-ocr] [--debug-overlay]

옵션:
    --no-ocr         PaddleOCR 미설치 환경 또는 빠른 검증 — OCR skip
    --debug-overlay  region bbox overlay PNG 생성 (gitignored, MR body 첨부용)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2

from .floorplan_converter import (
    DEFAULT_SPA_WEIGHT,
    DEFAULT_STR_WEIGHT,
    FloorplanConverter,
    imread_unicode,
    imwrite_unicode,
)
from .ocr_paddleocr import PaddleOCRWrapper
from .preview_pipeline import run_preview_pipeline
from .preview_schema import FloorplanPreviewResult


_OVERLAY_COLORS = [
    (0, 255, 0),     # green
    (255, 128, 0),   # orange
    (0, 128, 255),   # blue
    (255, 0, 255),   # magenta
    (255, 255, 0),   # yellow
    (128, 0, 255),   # purple
]


def render_debug_overlay(
    image_path: Path,
    result: FloorplanPreviewResult,
    out_path: Path,
) -> None:
    """region bbox + region_id 라벨을 원본 이미지에 그려 PNG 저장."""
    image_bgr = imread_unicode(image_path)
    if image_bgr is None:
        raise FileNotFoundError(f"Cannot read image for overlay: {image_path}")

    overlay = image_bgr.copy()
    for i, region in enumerate(result.regions):
        x_min, y_min, x_max, y_max = (int(c) for c in region.bbox)
        color = _OVERLAY_COLORS[i % len(_OVERLAY_COLORS)]
        cv2.rectangle(overlay, (x_min, y_min), (x_max, y_max), color, thickness=8)
        label = f"{region.region_id} ({region.metadata.unit_type})"
        cv2.putText(
            overlay,
            label,
            (x_min + 20, y_min + 60),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.5,
            color,
            thickness=4,
        )
    blended = cv2.addWeighted(image_bgr, 0.6, overlay, 0.4, 0)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    imwrite_unicode(str(out_path), blended)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Floorplan preview split → metadata + polygon JSON")
    p.add_argument("--image", "-i", required=True, type=Path)
    p.add_argument(
        "--out",
        "-o",
        type=Path,
        default=Path("outputs/preview_result.json"),
        help="FloorplanPreviewResult JSON 저장 경로",
    )
    p.add_argument("--str-model", type=Path, default=DEFAULT_STR_WEIGHT)
    p.add_argument("--spa-model", type=Path, default=DEFAULT_SPA_WEIGHT)
    p.add_argument("--no-ocr", action="store_true", help="OCR skip (PaddleOCR 미사용)")
    p.add_argument("--lang", default="korean", help="OCR 언어")
    p.add_argument(
        "--debug-overlay",
        action="store_true",
        help="region bbox overlay PNG 생성 (out 경로 옆 *_overlay.png, gitignored)",
    )
    args = p.parse_args(argv)

    if not args.image.exists():
        print(f"[error] image not found: {args.image}")
        return 2

    converter = FloorplanConverter(str_model_path=args.str_model, spa_model_path=args.spa_model)
    ocr_wrapper = None if args.no_ocr else PaddleOCRWrapper(lang=args.lang)

    result = run_preview_pipeline(args.image, converter, ocr_wrapper=ocr_wrapper)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(result.model_dump_json(indent=2, exclude_none=False), encoding="utf-8")

    if args.debug_overlay:
        overlay_path = args.out.with_name(args.out.stem + "_overlay.png")
        render_debug_overlay(args.image, result, overlay_path)
        print(f"[debug-overlay] -> {overlay_path}")

    summary = {
        "image": str(args.image),
        "output": str(args.out),
        "n_regions": len(result.regions),
        "is_multi_unit": result.is_multi_unit,
        "split_algorithm": result.split_algorithm,
        "regions_summary": [
            {
                "region_id": r.region_id,
                "bbox": [round(c, 1) for c in r.bbox],
                "building_type": r.metadata.building_type,
                "unit_type": r.metadata.unit_type,
                "needs_review": r.needs_review,
            }
            for r in result.regions
        ],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
