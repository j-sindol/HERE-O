"""M5 Stage 1 — base 1차 생성.

기존 M4Pipeline 그대로 사용 (preview_pipeline + STR/SPA + PaddleOCR + label_from_ocr).
출력: floorplan_polygon_v2 dict.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

from ml.serve.ocr_worker.pipeline import M4Pipeline

log = logging.getLogger(__name__)


def run_stage1(
    image_path: Path,
    str_weight: Path | None = None,
    spa_weight: Path | None = None,
    enable_ocr: bool = True,
) -> dict:
    """도면 1장 → floorplan_polygon_v2 dict.

    weight 미지정 시 ~/data/models/STR_FP_test_model.pth / SPA_FP_test_model.pth.
    """
    log.info(f"[Stage 1] base 생성 시작: {image_path}")
    pipeline = M4Pipeline(
        str_model_path=str_weight,
        spa_model_path=spa_weight,
        enable_ocr=enable_ocr,
    )
    result = pipeline.process(image_path)
    log.info(
        f"[Stage 1] 완료 — schemaVersion={result.get('schemaVersion')} "
        f"zones={len(result.get('zones', []))}"
    )
    return result


def save_base(result: dict, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return out_path
