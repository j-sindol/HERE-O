"""EasyOCR smoke test (느림 — Reader 초기화 + 첫 모델 로드 ~수초).

세션 단위로 Reader 캐싱하여 다회 호출 시 초기화 오버헤드 제거.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from ml.models.m4_floorplan.base import OCRResult


@pytest.fixture(scope="session")
def easy_engine():
    from ml.models.m4_floorplan.easy_ocr import EasyOCREngine

    return EasyOCREngine(langs=["ko", "en"], gpu=False)


def test_engine_name(easy_engine):
    assert easy_engine.name == "easyocr"


def test_detect_real_sample(easy_engine, sample_image: Path):
    result = easy_engine.detect(sample_image)
    assert isinstance(result, OCRResult)
    assert result.engine == "easyocr"
    assert result.elapsed_ms > 0
    # 박스 0개일 수도 있으나 (도면 글자 적은 경우) 호출 자체는 성공해야 함
    for box in result.boxes:
        assert 0.0 <= box.confidence <= 1.0
        assert len(box.bbox) == 4
