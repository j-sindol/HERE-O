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
        """도면 이미지 → BE/FE/M6 polygon_json (5-13d).

        반환 shape (운영 contract = ``OcrResultMessage.polygon_json``):
          {
            "schemaVersion": "floorplan_polygon_v2",
            "width": <int>,
            "height": <int>,
            "zones": [
              {"id", "label", "points", "source", "confidence",
               "rawClassName", "rawClassId", "regionId",
               "matchedText", "matchedAlias"}, ...
            ],
            "rawPreview": <FloorplanPreviewResult.model_dump()>
          }

        FE/M6 는 top-level ``zones[]`` 만으로 소비 가능하고, AI trace/
        evidence/재가공 입력은 ``rawPreview`` 에 보존된다.

        SPA 모델 ``class_name`` / ``class_id`` 는 zone 의 ``rawClassName`` /
        ``rawClassId`` 로 그대로 전달되며 변형/덮어쓰기 X (5-13 일관 정책).

        producer/runner 메시지 contract 는 변경 없음 — payload shape 만
        본 어댑터 결과로 전환.

        Fallback 보존:
          - ``run_preview_pipeline`` 이 예외적으로 ``dict`` 를 반환하면
            그 dict 를 그대로 반환 (기존 동작과 동일).
          - ``FloorplanPreviewResult`` 인스턴스면 ``preview_to_polygon_json``
            을 통해 view 변환.
          - 그 외 ``model_dump`` 가 가능한 객체는 dict 로 캐스팅.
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

        polygon_json = self._to_polygon_json(result)

        # 5-18 (S14P31A206-516) — zones[].points 직선화 후처리.
        # rectifier import 실패 시 graceful — 그대로 반환 (정책: production 무영향).
        try:
            from ml.serve.polygon_rectifier import refine_polygon_json
        except ImportError as exc:   # pragma: no cover - dep import 실패는 환경 문제
            log.warning(
                "polygon_rectifier import 실패: %s. raw polygon_json fallback.", exc
            )
            return polygon_json
        return refine_polygon_json(polygon_json)

    @staticmethod
    def _to_polygon_json(result: Any) -> dict:
        """run_preview_pipeline 결과 → polygon_json dict (운영 contract).

        분기:
          1. ``FloorplanPreviewResult``           → preview_to_polygon_json view
          2. ``dict``                              → 그대로 (기존 fallback)
          3. ``model_dump`` 가능 (다른 Pydantic)   → model_dump dict
          4. 그 외                                  → AttributeError
        """
        # 1. FloorplanPreviewResult — adapter 호출
        try:
            from ml.serve.floorplan_zone_adapter import preview_to_polygon_json
            from ml.serve.preview_schema import FloorplanPreviewResult
        except ImportError as exc:   # pragma: no cover - import 실패 시 raw dump fallback
            log.warning(
                "floorplan_zone_adapter import 실패: %s. raw model_dump fallback.", exc
            )
            FloorplanPreviewResult = None  # type: ignore[assignment]
            preview_to_polygon_json = None  # type: ignore[assignment]

        if FloorplanPreviewResult is not None and isinstance(result, FloorplanPreviewResult):
            return preview_to_polygon_json(result)

        # 2. dict fallback (기존 보존)
        if isinstance(result, dict):
            return result

        # 3. 그 외 Pydantic-like — model_dump 시도
        try:
            return result.model_dump(mode="python")
        except AttributeError:
            raise
