"""EasyOCR 기반 후보 (langs=['ko','en'])."""
from __future__ import annotations

import time
from pathlib import Path

from .base import BBox, FloorplanOCR, OCRBox, OCRResult


class EasyOCREngine:
    """EasyOCR wrapper (CPU).

    첫 인스턴스 생성 시 PyTorch 모델 다운로드 (~64MB).
    """

    name: str = "easyocr"

    def __init__(self, langs: list[str] | None = None, gpu: bool = False):
        import easyocr  # lazy import — torch 의존

        self._reader = easyocr.Reader(langs or ["ko", "en"], gpu=gpu, verbose=False)

    def detect(self, image_path: str | Path) -> OCRResult:
        path = str(image_path)
        t0 = time.perf_counter()
        raw = self._reader.readtext(path)
        elapsed = (time.perf_counter() - t0) * 1000.0

        boxes: list[OCRBox] = []
        # EasyOCR return: [(bbox_4pts, text, conf), ...]
        for bbox_pts, text, conf in raw:
            bbox: BBox = (
                (float(bbox_pts[0][0]), float(bbox_pts[0][1])),
                (float(bbox_pts[1][0]), float(bbox_pts[1][1])),
                (float(bbox_pts[2][0]), float(bbox_pts[2][1])),
                (float(bbox_pts[3][0]), float(bbox_pts[3][1])),
            )
            boxes.append(OCRBox(text=str(text), bbox=bbox, confidence=float(conf)))

        return OCRResult(boxes=boxes, elapsed_ms=elapsed, engine=self.name)


_: type[FloorplanOCR] = EasyOCREngine
