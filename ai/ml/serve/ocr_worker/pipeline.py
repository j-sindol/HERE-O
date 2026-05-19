"""M4 OCR pipeline orchestrator (5-10 / S14P31A206-440).

기존 ml/serve/preview_pipeline.run_preview_pipeline 호출 wrapper.
무거운 모델 (FloorplanConverter, PaddleOCR) 은 lazy 1회 로드 후 재사용.

import 정책: M4 pipeline 모듈은 lazy import — torch/segmentation_models_pytorch
초기화 부담을 worker 시작 시점이 아니라 첫 처리 시점으로 미룸.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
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

        return self._to_polygon_json(result)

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
            out = preview_to_polygon_json(result)
            _attach_floorplan_drawing(out)
            return out

        # 2. dict fallback (기존 보존)
        if isinstance(result, dict):
            _attach_floorplan_drawing(result)
            return result

        # 3. 그 외 Pydantic-like — model_dump 시도
        try:
            out = result.model_dump(mode="python")
            _attach_floorplan_drawing(out)
            return out
        except AttributeError:
            raise


class M5FloorPipeline:
    """Geometry-first floor/building plan pipeline.

    HOME uses the legacy M4 pth pipeline. FLOOR uses M5 geometry mode so the
    worker does not depend on residential room classes for non-home drawings.
    """

    def __init__(
        self,
        *,
        geometry_detail: str | None = None,
        geometry_preprocess: str | None = None,
        geometry_ai_cleanup: str | None = None,
        geometry_ai_model: str | None = None,
        skip_ocr: bool | None = None,
    ) -> None:
        self.geometry_detail = geometry_detail or os.getenv(
            "M5_FLOOR_GEOMETRY_DETAIL",
            "auto",
        )
        self.geometry_preprocess = geometry_preprocess or os.getenv(
            "M5_FLOOR_GEOMETRY_PREPROCESS",
            "structural",
        )
        self.geometry_ai_cleanup = geometry_ai_cleanup or os.getenv(
            "M5_FLOOR_GEOMETRY_AI_CLEANUP",
            "none",
        )
        self.geometry_ai_model = geometry_ai_model or os.getenv(
            "M5_FLOOR_GEOMETRY_AI_MODEL",
            "gemini-2.5-flash",
        )
        self.skip_ocr = (
            not _env_bool("M5_FLOOR_ENABLE_OCR", default=False)
            if skip_ocr is None
            else skip_ocr
        )

    def process(self, image_path: Path) -> dict:
        """Run M5 geometry mode and return the same polygon_json envelope."""
        with tempfile.TemporaryDirectory(
            prefix="hereo-m5-floor-",
            ignore_cleanup_errors=True,
        ) as tmp:
            runs_dir = Path(tmp)
            argv = [
                "--mode",
                "geometry",
                "--image",
                str(image_path),
                "--runs-dir",
                str(runs_dir),
                "--geometry-detail",
                self.geometry_detail,
                "--geometry-preprocess",
                self.geometry_preprocess,
                "--geometry-ai-cleanup",
                self.geometry_ai_cleanup,
                "--geometry-ai-model",
                self.geometry_ai_model,
            ]
            if self.skip_ocr:
                argv.append("--skip-ocr")

            try:
                from ml.serve.m5.run_pipeline import main as run_m5_pipeline
            except ImportError as exc:
                raise PipelineInitError(
                    f"M5 floor pipeline import fail: {exc}"
                ) from exc

            try:
                exit_code = run_m5_pipeline(argv)
            except Exception as exc:  # noqa: BLE001
                raise PipelineProcessError(
                    f"M5 floor pipeline fail: image={image_path} "
                    f"cause={type(exc).__name__}: {exc}"
                ) from exc
            if exit_code != 0:
                raise PipelineProcessError(
                    f"M5 floor pipeline returned non-zero exit code={exit_code}"
                )

            run_dir = self._latest_run_dir(runs_dir)
            final_path = run_dir / "final.json"
            if not final_path.is_file():
                raise PipelineProcessError(
                    f"M5 floor pipeline did not create final.json: {final_path}"
                )
            raw_final = json.loads(final_path.read_text(encoding="utf-8"))
            return self._to_polygon_json(raw_final)

    @staticmethod
    def _latest_run_dir(runs_dir: Path) -> Path:
        run_dirs = [p for p in runs_dir.iterdir() if p.is_dir()]
        if not run_dirs:
            raise PipelineProcessError("M5 floor pipeline created no run directory")
        return max(run_dirs, key=lambda p: p.stat().st_mtime)

    @staticmethod
    def _to_polygon_json(raw_final: dict) -> dict:
        image_size = raw_final.get("image_size") or [None, None]
        width = image_size[0] if len(image_size) >= 1 else None
        height = image_size[1] if len(image_size) >= 2 else None

        zones = []
        for idx, zone in enumerate(raw_final.get("zones", [])):
            label_info = zone.get("label") or {}
            polygon_info = zone.get("polygon") or {}
            trace = label_info.get("trace") or {}
            zone_id = zone.get("zone_id") or f"floor_space_{idx}"
            zones.append(
                {
                    "id": zone_id,
                    "label": label_info.get("final") or "unknown",
                    "points": polygon_info.get("final") or [],
                    "source": polygon_info.get("source") or "m5_floor_geometry",
                    "confidence": trace.get("confidence", 0.7),
                    "rawClassName": "floor_space",
                    "rawClassId": None,
                    "regionId": zone_id,
                    "matchedText": trace.get("matched_text"),
                    "matchedAlias": trace.get("matched_alias"),
                }
            )

        raw_preview = {
            "source_image": raw_final.get("image_path"),
            "original_shape": [height, width, 3],
            "is_multi_unit": False,
            "split_algorithm": "m5_geometry_polygonizer",
            "regions": [
                {
                    "region_id": "floor_geometry_region",
                    "bbox": [0, 0, width or 0, height or 0],
                    "metadata": {},
                    "polygons": {
                        "STR": [],
                        "SPA": [
                            {
                                "class_id": zone.get("rawClassId"),
                                "class_name": zone.get("rawClassName"),
                                "class_name_ko": None,
                                "points": zone["points"],
                                "semantic_label": zone["label"],
                                "semantic_label_source": zone["source"],
                                "semantic_label_confidence": zone["confidence"],
                                "semantic_label_matched_text": zone.get("matchedText"),
                                "semantic_label_matched_alias": zone.get("matchedAlias"),
                                "source_zone_id": zone["id"],
                            }
                            for zone in zones
                        ],
                    },
                    "needs_review": any(z["label"] == "unknown" for z in zones),
                    "semantic_label": None,
                    "label_source": "unknown",
                    "label_matched_text": None,
                    "label_confidence": 0.0,
                }
            ],
        }

        return {
            "schemaVersion": "floorplan_polygon_v2",
            "pipelineCategory": "FLOOR",
            "width": width,
            "height": height,
            "zones": zones,
            "floorplanDrawing": _build_floorplan_drawing(
                zones,
                width,
                height,
                outline_polygon=raw_final.get("footprint_outline"),
            ),
            "rawPreview": raw_preview,
            "rawFloorPipeline": raw_final,
        }


def _env_bool(name: str, *, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _build_floorplan_drawing(
    zones: list[dict],
    width: int | None,
    height: int | None,
    *,
    outline_polygon: list | None = None,
) -> dict:
    from ml.serve.floorplan_drawing_adapter import build_floorplan_drawing_from_zones

    return build_floorplan_drawing_from_zones(
        zones,
        width=width,
        height=height,
        outline_polygon=outline_polygon,
    )


def _attach_floorplan_drawing(polygon_json: dict) -> None:
    if "floorplanDrawing" in polygon_json:
        return
    zones = polygon_json.get("zones")
    if not isinstance(zones, list):
        return
    polygon_json["floorplanDrawing"] = _build_floorplan_drawing(
        zones,
        polygon_json.get("width"),
        polygon_json.get("height"),
    )


class M5FusionFloorPipeline:
    """CPU-only floor plan pipeline using stage1c geometry + OpenCV zone fusion.

    Replaces run_m5_pipeline for FLOOR category. No GPU required.
    HOME category still uses M4Pipeline.

    v5 fixes applied in fuse_zones.py:
      - gap corridor protection (small supplements won't fill inter-zone corridors)
      - elevator residual fallback (large polygon residuals recover more area)
    """

    def process(self, image_path) -> dict:
        """Run fusion pipeline and return polygon_json envelope."""
        from pathlib import Path as _Path
        image_path = _Path(image_path)

        try:
            from ml.serve.m5.fuse_zones import FusedZone, fuse_zones, _to_rule_zone
            from ml.serve.m5.opencv_zone_extractor import ZoneCandidate, process_image
            from ml.serve.m5.stage1c_space_candidates import extract_space_candidates
        except ImportError as exc:
            raise PipelineInitError(
                f"M5FusionFloorPipeline import fail: {exc}"
            ) from exc

        # 1. stage1c rule-based zones
        try:
            rule_result = extract_space_candidates(image_path)
        except Exception as exc:  # noqa: BLE001
            raise PipelineProcessError(
                f"extract_space_candidates fail: image={image_path} "
                f"cause={type(exc).__name__}: {exc}"
            ) from exc

        image_size_wh = rule_result.get("image_size") or [None, None]
        w = image_size_wh[0] if len(image_size_wh) >= 1 else None
        h = image_size_wh[1] if len(image_size_wh) >= 2 else None
        if w is None or h is None:
            raise PipelineProcessError(
                f"extract_space_candidates returned no image_size: {image_path}"
            )

        rule_zones = [_to_rule_zone(z) for z in rule_result.get("zones", [])]

        # 2. OpenCV CV zones (debug PNGs written to tempdir, cleaned up automatically)
        with tempfile.TemporaryDirectory(
            prefix="hereo-m5-fusion-", ignore_cleanup_errors=True
        ) as tmp:
            try:
                exp_result = process_image(image_path, _Path(tmp))
            except Exception as exc:  # noqa: BLE001
                raise PipelineProcessError(
                    f"opencv process_image fail: image={image_path} "
                    f"cause={type(exc).__name__}: {exc}"
                ) from exc

        exp_zones: list[ZoneCandidate] = [
            ZoneCandidate(
                zone_id=str(item["zone_id"]),
                area=int(item["area"]),
                bbox=[int(v) for v in item["bbox"]],
                centroid=[float(item["centroid"][0]), float(item["centroid"][1])],
                polygon=[[int(p[0]), int(p[1])] for p in item["polygon"]],
                label=str(item.get("label") or "room_candidate"),
            )
            for item in exp_result.get("zones", [])
        ]

        # 3. Fuse
        try:
            fused_zones: list[FusedZone] = fuse_zones(rule_zones, exp_zones, (h, w))
        except Exception as exc:  # noqa: BLE001
            raise PipelineProcessError(
                f"fuse_zones fail: image={image_path} "
                f"cause={type(exc).__name__}: {exc}"
            ) from exc

        return self._to_polygon_json(fused_zones, w, h, rule_result, len(exp_zones))

    @staticmethod
    def _fused_zone_to_dict(zone) -> dict:
        return {
            "id": zone.zone_id,
            "label": zone.label,
            "points": zone.polygon,
            "source": zone.source,
            "confidence": 0.72,
            "rawClassName": zone.label,
            "rawClassId": None,
            "regionId": zone.zone_id,
            "matchedText": None,
            "matchedAlias": None,
        }

    def _to_polygon_json(
        self,
        fused_zones: list,
        width: int,
        height: int,
        rule_result: dict,
        exp_zone_count: int,
    ) -> dict:
        zones = [self._fused_zone_to_dict(z) for z in fused_zones]
        out: dict = {
            "schemaVersion": "floorplan_polygon_v2",
            "pipelineCategory": "FLOOR",
            "width": width,
            "height": height,
            "zones": zones,
            "rawFusionMeta": {
                "rule_zone_count": len(rule_result.get("zones", [])),
                "exp_zone_count": exp_zone_count,
                "fused_zone_count": len(fused_zones),
            },
        }
        _attach_floorplan_drawing(out)
        return out
