"""M4 도면 OCR 후보 비교 모듈.

후보 3종 — PaddleOCR / EasyOCR / OpenCV+morphology — 의 정확도·처리시간 벤치마크.
"""
# Windows shm.dll WinError 127 회피 — paddle 먼저 import되면 torch DLL(OpenMP/MKL)
# 환경이 깨짐. torch를 패키지 import 시점에 먼저 로드해 DLL search path 선점.
try:  # pragma: no cover - 환경별 import 트리거
    import torch  # noqa: F401
except ImportError:
    pass

from .base import FloorplanOCR, OCRBox, OCRResult

__all__ = ["FloorplanOCR", "OCRBox", "OCRResult"]
