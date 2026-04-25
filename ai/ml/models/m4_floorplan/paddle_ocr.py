"""PaddleOCR 기반 후보 (한국어 lang='korean')."""
from __future__ import annotations

import time
from pathlib import Path

from .base import BBox, FloorplanOCR, OCRBox, OCRResult


class PaddleOCREngine:
    """PaddleOCR wrapper (CPU).

    첫 호출 시 모델 weight를 자동 다운로드한다 (~50MB). 이후 캐시 사용.
    """

    name: str = "paddleocr"

    def __init__(self, lang: str = "korean", use_angle_cls: bool = True):
        from paddleocr import PaddleOCR  # lazy import — 무거운 의존성

        self._ocr = PaddleOCR(use_angle_cls=use_angle_cls, lang=lang, show_log=False)

    def detect(self, image_path: str | Path) -> OCRResult:
        path = str(image_path)
        t0 = time.perf_counter()
        raw = self._ocr.ocr(path, cls=True)
        elapsed = (time.perf_counter() - t0) * 1000.0

        boxes: list[OCRBox] = []
        # PaddleOCR 2.x return: [[(box, (text, conf)), ...]]   (페이지 단위 nested)
        page = raw[0] if raw else None
        if page:
            for line in page:
                pts = line[0]
                bbox: BBox = (
                    (float(pts[0][0]), float(pts[0][1])),
                    (float(pts[1][0]), float(pts[1][1])),
                    (float(pts[2][0]), float(pts[2][1])),
                    (float(pts[3][0]), float(pts[3][1])),
                )
                text, conf = line[1]
                boxes.append(OCRBox(text=str(text), bbox=bbox, confidence=float(conf)))

        return OCRResult(boxes=boxes, elapsed_ms=elapsed, engine=self.name)


_: type[FloorplanOCR] = PaddleOCREngine  # Protocol 충족 정적 검증
