"""M4 OCR pipeline orchestrator (5-10 / S14P31A206-440).

기존 ml/serve/preview_pipeline.run_preview_pipeline 호출 wrapper.
무거운 모델 (FloorplanConverter, PaddleOCR) 은 lazy 1회 로드 후 재사용.

import 정책: M4 pipeline 모듈은 lazy import — torch/segmentation_models_pytorch
초기화 부담을 worker 시작 시점이 아니라 첫 처리 시점으로 미룸.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)


class PipelineInitError(Exception):
    """M4 모델 weight 미존재 / 로드 실패."""


class PipelineProcessError(Exception):
    """M4 inference 실패 — worker 가 catch 후 OcrResultMessage(FAILED) publish."""


class M4Pipeline:
    """Lazy-loaded FloorplanConverter + PaddleOCR wrapper.

    1회 인스턴스화 후 여러 메시지 처리 시 모델 재사용 (GPU 메모리 효율).
    """

    def __init__(
        self,
        str_model_path: str | Path | None = None,
        spa_model_path: str | Path | None = None,
        enable_ocr: bool = True,
    ) -> None:
        # FloorplanConverter (ml.serve.floorplan_converter) 와 정합된 인자명.
        # 구버전 호환을 위해 str_weight_path / spa_weight_path 도 alias 로 받음.
        self.str_model_path = str_model_path
        self.spa_model_path = spa_model_path
        self.enable_ocr = enable_ocr
        self._converter = None
        self._ocr_wrapper = None

    def _ensure_converter(self):
        """FloorplanConverter lazy load."""
        if self._converter is not None:
            return self._converter
        try:
            from ml.serve.floorplan_converter import FloorplanConverter
        except ImportError as exc:
            raise PipelineInitError(
                "FloorplanConverter import 실패. 의존성 확인: torch / "
                "segmentation_models_pytorch"
            ) from exc
        try:
            kwargs: dict[str, Any] = {}
            if self.str_model_path:
                kwargs["str_model_path"] = self.str_model_path
            if self.spa_model_path:
                kwargs["spa_model_path"] = self.spa_model_path
            self._converter = FloorplanConverter(**kwargs)
        except Exception as exc:  # noqa: BLE001
            raise PipelineInitError(
                f"FloorplanConverter 초기화 실패: {type(exc).__name__}: {exc}. "
                f"weight 파일 경로 확인 (5-3 환경 정합)."
            ) from exc
        log.info("M4 FloorplanConverter loaded.")
        return self._converter

    def _ensure_ocr(self):
        """PaddleOCR wrapper lazy load (enable_ocr=False 면 None)."""
        if not self.enable_ocr:
            return None
        if self._ocr_wrapper is not None:
            return self._ocr_wrapper
        try:
            from ml.serve.ocr_paddleocr import PaddleOCRWrapper
        except ImportError as exc:
            log.warning(
                "PaddleOCRWrapper import 실패: %s. OCR skip 상태로 진행.", exc
            )
            self.enable_ocr = False
            return None
        try:
            self._ocr_wrapper = PaddleOCRWrapper()
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "PaddleOCRWrapper 초기화 실패: %s. OCR skip 상태로 진행.", exc
            )
            self.enable_ocr = False
            return None
        log.info("M4 PaddleOCRWrapper loaded.")
        return self._ocr_wrapper

    def process(self, image_path: Path) -> dict:
        """도면 이미지 → preview pipeline 결과 dict.

        반환: FloorplanPreviewResult.model_dump() (Pydantic) — MongoDB 저장 가능.
        """
        try:
            from ml.serve.preview_pipeline import run_preview_pipeline
        except ImportError as exc:
            raise PipelineInitError(
                f"run_preview_pipeline import 실패: {exc}"
            ) from exc

        converter = self._ensure_converter()
        ocr_wrapper = self._ensure_ocr()

        try:
            result = run_preview_pipeline(
                image_path=image_path,
                converter=converter,
                ocr_wrapper=ocr_wrapper,
            )
        except Exception as exc:  # noqa: BLE001
            raise PipelineProcessError(
                f"run_preview_pipeline fail: image={image_path} "
                f"cause={type(exc).__name__}: {exc}"
            ) from exc

        # Pydantic v2 model_dump → dict (camelCase 변환은 mongo_writer 가 처리)
        try:
            return result.model_dump(mode="python")
        except AttributeError:
            # 혹시 dict 반환이면 그대로
            if isinstance(result, dict):
                return result
            raise
