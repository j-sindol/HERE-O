"""OpenCV+morphology smoke test (가장 가벼운 후보 — 기본 검증)."""
from __future__ import annotations

from pathlib import Path

import pytest

from ml.models.m4_floorplan.base import OCRResult
from ml.models.m4_floorplan.opencv_morph import OpenCVMorphEngine


def test_engine_name():
    assert OpenCVMorphEngine().name == "opencv_morph"


def test_detect_missing_file_returns_empty(tmp_path: Path):
    engine = OpenCVMorphEngine()
    result = engine.detect(tmp_path / "nonexistent.png")
    assert isinstance(result, OCRResult)
    assert result.boxes == []
    assert result.engine == "opencv_morph"


def test_detect_real_sample(sample_image: Path):
    engine = OpenCVMorphEngine()
    result = engine.detect(sample_image)
    assert result.engine == "opencv_morph"
    assert result.elapsed_ms > 0
    # 도면이라면 최소 몇 개의 contour는 검출되어야 함
    assert len(result.boxes) > 0
    # 텍스트 인식 미수행 → text 모두 빈 문자열
    assert all(b.text == "" for b in result.boxes)
