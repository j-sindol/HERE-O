"""5-4.1 CLI — 도면 이미지 → floorplan_metadata.json.

PaddleOCR optional. 미설치 시 친절한 에러 + `uv sync --extra ocr` 안내.

사용:
    cd ai
    uv run python -m ml.serve.extract_metadata \\
        --image "<path>/APT_FP_STR_007564746.PNG" \\
        --out outputs/floorplan_metadata.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .metadata_extractor import extract_metadata
from .ocr_paddleocr import PaddleOCRWrapper


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Floorplan OCR → metadata JSON")
    p.add_argument("--image", "-i", required=True, type=Path, help="입력 도면 이미지")
    p.add_argument(
        "--out",
        "-o",
        type=Path,
        default=Path("outputs/floorplan_metadata.json"),
        help="metadata JSON 저장 경로",
    )
    p.add_argument("--lang", default="korean", help="OCR 언어 (기본: korean)")
    p.add_argument("--use-gpu", action="store_true", help="GPU 사용 (PaddleOCR)")
    args = p.parse_args(argv)

    if not args.image.exists():
        print(f"[error] image not found: {args.image}")
        return 2

    wrapper = PaddleOCRWrapper(lang=args.lang, use_gpu=args.use_gpu)
    boxes = wrapper.extract(args.image)
    metadata = extract_metadata(boxes, file_stem=args.image.stem)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        metadata.model_dump_json(indent=2, exclude_none=False),
        encoding="utf-8",
    )

    summary = {
        "image": str(args.image),
        "output": str(args.out),
        "complex_name": metadata.complex_name,
        "drawing_title": metadata.drawing_title,
        "building_type": metadata.building_type,
        "unit_type": metadata.unit_type,
        "overall_confidence": round(metadata.overall_confidence, 4),
        "needs_review": metadata.needs_review,
        "ocr_box_count": len(metadata.raw_ocr_text),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
