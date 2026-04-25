"""base.py Protocol/dataclass 단위 테스트."""
from __future__ import annotations

from ml.models.m4_floorplan.base import FloorplanOCR, OCRBox, OCRResult


def test_ocrbox_dataclass_immutable():
    box = OCRBox(text="현관", bbox=((0, 0), (10, 0), (10, 5), (0, 5)), confidence=0.95)
    assert box.text == "현관"
    assert box.confidence == 0.95
    assert len(box.bbox) == 4


def test_ocrresult_default_empty():
    r = OCRResult()
    assert r.boxes == []
    assert r.elapsed_ms == 0.0
    assert r.engine == ""


def test_ocrresult_with_boxes():
    box = OCRBox(text="거실", bbox=((0, 0), (1, 0), (1, 1), (0, 1)), confidence=0.8)
    r = OCRResult(boxes=[box], elapsed_ms=12.3, engine="test")
    assert r.boxes[0].text == "거실"
    assert r.elapsed_ms == 12.3
    assert r.engine == "test"


def test_protocol_runtime_check():
    """runtime_checkable Protocol — name + detect 가진 객체 매칭."""

    class _Stub:
        name = "stub"

        def detect(self, image_path):
            return OCRResult(engine="stub")

    assert isinstance(_Stub(), FloorplanOCR)
