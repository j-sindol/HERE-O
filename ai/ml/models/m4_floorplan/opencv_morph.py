"""OpenCV + morphology 기반 텍스트 영역 후보 검출 (Fallback).

순수 OCR 엔진은 아니다 — 이진화 + 모폴로지 + 연결성분 분석으로
텍스트 후보 ROI(bounding box)만 산출한다. 텍스트 인식 미수행 (text='').
PaddleOCR / EasyOCR과 비교해 라이트(no-DL) 후보로 활용.
"""
from __future__ import annotations

import time
from pathlib import Path

import cv2

from .base import BBox, FloorplanOCR, OCRBox, OCRResult


class OpenCVMorphEngine:
    """이진화 → dilate → contour → bbox 산출."""

    name: str = "opencv_morph"

    def __init__(
        self,
        kernel_size: tuple[int, int] = (3, 3),
        dilate_iters: int = 2,
        min_area: int = 50,
        max_area: int = 50_000,
    ):
        self.kernel_size = kernel_size
        self.dilate_iters = dilate_iters
        self.min_area = min_area
        self.max_area = max_area

    def detect(self, image_path: str | Path) -> OCRResult:
        path = str(image_path)
        t0 = time.perf_counter()

        img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
        if img is None:
            elapsed = (time.perf_counter() - t0) * 1000.0
            return OCRResult(boxes=[], elapsed_ms=elapsed, engine=self.name)

        _, binary = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, self.kernel_size)
        dilated = cv2.dilate(binary, kernel, iterations=self.dilate_iters)
        contours, _hier = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        boxes: list[OCRBox] = []
        for c in contours:
            area = cv2.contourArea(c)
            if not (self.min_area <= area <= self.max_area):
                continue
            x, y, w, h = cv2.boundingRect(c)
            bbox: BBox = (
                (float(x), float(y)),
                (float(x + w), float(y)),
                (float(x + w), float(y + h)),
                (float(x), float(y + h)),
            )
            boxes.append(OCRBox(text="", bbox=bbox, confidence=1.0))

        elapsed = (time.perf_counter() - t0) * 1000.0
        return OCRResult(boxes=boxes, elapsed_ms=elapsed, engine=self.name)


_: type[FloorplanOCR] = OpenCVMorphEngine
