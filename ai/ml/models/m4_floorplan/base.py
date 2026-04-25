"""도면 OCR 엔진 공통 인터페이스 (Protocol)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable


BBox = tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]]


@dataclass(frozen=True)
class OCRBox:
    """검출된 텍스트 단위 — 4점 bbox + 텍스트 + 신뢰도.

    text가 빈 문자열인 경우는 텍스트 인식 미수행 (영역 검출만 — OpenCV+morph 등).
    """

    text: str
    bbox: BBox
    confidence: float


@dataclass(frozen=True)
class OCRResult:
    """단일 이미지 OCR 결과 — 박스 리스트 + 처리 시간 + 엔진 식별자."""

    boxes: list[OCRBox] = field(default_factory=list)
    elapsed_ms: float = 0.0
    engine: str = ""


@runtime_checkable
class FloorplanOCR(Protocol):
    """도면 OCR 엔진 공통 Protocol.

    각 후보 엔진은 ``name`` 속성과 ``detect(image_path)`` 메서드만 구현하면 된다.
    """

    name: str

    def detect(self, image_path: str | Path) -> OCRResult:
        """도면 이미지 경로 → OCR 결과."""
        ...
