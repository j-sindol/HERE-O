"""PaddleOCR wrapper for Korean floorplan text extraction (5-4.1).

PaddleOCR/paddlepaddle은 optional dependency. 기본 dev/test 환경엔 미포함.
설치:
    cd ai
    uv sync --extra ocr            # 또는 pip install -e ".[ocr]"

모델 weight는 첫 호출 시 자동 다운로드 (~수십 MB, 캐시: ~/.paddleocr/).

import 실패 시 친절한 에러 메시지로 설치 절차 안내.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .floorplan_converter import imread_unicode
from .metadata_schema import OCRRawEntry


_PADDLE_INSTALL_HINT = (
    "PaddleOCR 미설치. 본 모듈은 optional dependency 'ocr' extra 필요.\n"
    "  설치: cd ai && uv sync --extra ocr\n"
    "  또는: pip install -e \".[ocr]\"\n"
    "  처음 호출 시 모델 weight 자동 다운로드 (~수십 MB, ~/.paddleocr/ 캐시)."
)


class PaddleOCRWrapper:
    """Lazy load + 한글 floorplan OCR.

    paddleocr.PaddleOCR 호출은 첫 OCR 시점에만 발생 (생성자 시점 X).
    모델 다운로드는 PaddleOCR 내부 책임.
    """

    def __init__(
        self,
        lang: str = "korean",
        use_gpu: bool = False,
        show_log: bool = False,
        **paddle_kwargs,
    ):
        self.lang = lang
        self.use_gpu = use_gpu
        self.show_log = show_log
        self._paddle_kwargs = paddle_kwargs
        self._ocr = None   # lazy

    @property
    def ocr(self):
        """Lazy 로드 — PaddleOCR import 실패 시 친절한 에러."""
        if self._ocr is None:
            try:
                from paddleocr import PaddleOCR  # type: ignore[import-not-found]
            except ImportError as e:
                raise ImportError(_PADDLE_INSTALL_HINT) from e
            self._ocr = PaddleOCR(
                lang=self.lang,
                use_gpu=self.use_gpu,
                show_log=self.show_log,
                **self._paddle_kwargs,
            )
        return self._ocr

    def extract(self, image_path: str | Path) -> list[OCRRawEntry]:
        """이미지 경로 → OCRRawEntry list.

        PaddleOCR 결과 형식 ([(bbox_quad, (text, conf)), ...]) → OCRRawEntry.
        """
        image_path = Path(image_path)
        if not image_path.exists():
            raise FileNotFoundError(f"OCR image not found: {image_path}")

        # 한글 path 안전 — bytes ndarray로 PaddleOCR 호출
        image_bgr = imread_unicode(image_path)
        if image_bgr is None:
            raise FileNotFoundError(f"Cannot read OCR image: {image_path}")

        result = self.ocr.ocr(image_bgr, cls=True)
        return _parse_paddle_result(result)


def _parse_paddle_result(result) -> list[OCRRawEntry]:
    """PaddleOCR raw result → OCRRawEntry list.

    PaddleOCR result format (v2.x):
        [
            [   # page 1
                [bbox_quad, (text, conf)],
                ...
            ],
            ...
        ]
    또는 v3+에서:
        [{"rec_texts": [...], "rec_scores": [...], "rec_polys": [...]}, ...]

    두 형식 모두 처리 (defensive).
    """
    entries: list[OCRRawEntry] = []
    if not result:
        return entries

    # v3+ dict 형식
    first = result[0] if result else None
    if isinstance(first, dict) and "rec_texts" in first:
        page = first
        texts = page.get("rec_texts", [])
        scores = page.get("rec_scores", [])
        polys = page.get("rec_polys", page.get("dt_polys", []))
        for text, score, poly in zip(texts, scores, polys):
            bbox = _normalize_bbox(poly)
            if bbox is None:
                continue
            entries.append(OCRRawEntry(text=str(text), bbox=bbox, confidence=float(score)))
        return entries

    # v2.x list-of-list 형식
    for page in result:
        if not page:
            continue
        for line in page:
            if line is None or len(line) < 2:
                continue
            bbox_quad = line[0]
            text_conf = line[1]
            if not (isinstance(text_conf, (list, tuple)) and len(text_conf) == 2):
                continue
            text, conf = text_conf
            bbox = _normalize_bbox(bbox_quad)
            if bbox is None:
                continue
            entries.append(OCRRawEntry(text=str(text), bbox=bbox, confidence=float(conf)))
    return entries


def _normalize_bbox(quad) -> list[list[float]] | None:
    """quad → [[x,y],[x,y],[x,y],[x,y]] (4점 검증). 형식 안 맞으면 None."""
    if isinstance(quad, np.ndarray):
        quad = quad.tolist()
    if not isinstance(quad, (list, tuple)) or len(quad) != 4:
        return None
    out: list[list[float]] = []
    for pt in quad:
        if not isinstance(pt, (list, tuple)) or len(pt) != 2:
            return None
        try:
            out.append([float(pt[0]), float(pt[1])])
        except (TypeError, ValueError):
            return None
    return out
