"""PaddleOCR smoke test (가장 무거움 — 첫 호출 weight 다운로드 가능)."""
from __future__ import annotations

from pathlib import Path

import pytest

from ml.models.m4_floorplan.base import OCRResult


@pytest.fixture(scope="session")
def paddle_engine():
    from ml.models.m4_floorplan.paddle_ocr import PaddleOCREngine

    return PaddleOCREngine(lang="korean")


def test_engine_name(paddle_engine):
    assert paddle_engine.name == "paddleocr"


def test_detect_real_sample(paddle_engine, sample_image: Path):
    result = paddle_engine.detect(sample_image)
    assert isinstance(result, OCRResult)
    assert result.engine == "paddleocr"
    assert result.elapsed_ms > 0
    for box in result.boxes:
        assert 0.0 <= box.confidence <= 1.0
        assert len(box.bbox) == 4
