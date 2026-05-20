"""OCR worker daemon entry point (5-10 / 5-12, S14P31A206-440 / S14P31A206-445).

실행:
    cd ai && uv run python -m ml.serve.ocr_worker.runner

5-12 변경: pika → STOMP over WSS, MongoDB INSERT 단계 제거 (polygon JSON 을
RMQ 메시지에 직접 담아 BE 가 자체 저장).

흐름 1건 (consumer callback 내부):
    1. OcrRequestMessage 검증 (consumer)
    2. ocr_request_to_floorplan adapter (5-11) → FloorplanRequest
    3. S3Client.download_temp(s3_image_key) → local PNG/JPG
    4. M4Pipeline.process(local_path) → polygon dict
    5. OcrResultProducer.publish(SUCCESS, polygon_json=polygon_dict)
    6. 예외 시 OcrResultProducer.publish(FAILED, error_code, error_message)
"""
from __future__ import annotations

import logging
import signal
import sys
import traceback

from ml.datasets import (
    OcrRequestMessage,
    ocr_request_to_floorplan,
)

from .config import WorkerConfig, load_config
from .consumer import OcrRequestConsumer
from .overlay_assets import build_overlay_assets
from .pipeline import (
    M4Pipeline,
    M5FloorPipeline,
    M5FusionFloorPipeline,
    PipelineInitError,
    PipelineProcessError,
)
from .producer import (
    OcrResultProducer,
    OcrResultPublishError,
    make_failed_result,
    make_success_result,
)
from .s3_client import S3Client, S3DownloadError, S3UploadError

log = logging.getLogger(__name__)


def _setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )


class OcrWorker:
    """consumer + producer + s3 + pipeline 를 묶는 facade.

    5-12: MongoWriter 제거 (polygon JSON 을 RMQ 메시지에 직접 담음).
    """

    def __init__(
        self,
        config: WorkerConfig,
        *,
        s3_client: S3Client | None = None,
        pipeline: M4Pipeline | None = None,
        home_pipeline: M4Pipeline | None = None,
        floor_pipeline: M5FloorPipeline | None = None,
        producer: OcrResultProducer | None = None,
    ) -> None:
        self.config = config
        self.s3 = s3_client or S3Client(config.s3)
        if pipeline is not None and home_pipeline is not None:
            raise ValueError("Use either pipeline or home_pipeline, not both")
        self.home_pipeline = home_pipeline or pipeline or M4Pipeline()
        self.floor_pipeline = floor_pipeline or M5FusionFloorPipeline()
        self.pipeline = self.home_pipeline  # backward-compatible alias
        self.producer = producer or OcrResultProducer(
            config.wss,
            max_attempts=config.worker.max_retries,
            retry_delay_sec=min(1.0, config.worker.reconnect_delay_sec),
        )
        self.consumer = OcrRequestConsumer(
            settings=config.wss,
            handler=self.handle,
            prefetch_count=config.worker.prefetch_count,
            reconnect_delay_sec=config.worker.reconnect_delay_sec,
        )

    def handle(self, msg: OcrRequestMessage) -> None:
        """1건 처리 + 결과 publish.

        실패 분류:
          - S3DownloadError → S3_DOWNLOAD_FAILED
          - PipelineInitError → PIPELINE_INIT_FAILED
          - PipelineProcessError → MODEL_INFERENCE_FAILED
          - 그 외 → INTERNAL_ERROR
        """
        floor_plan_id = msg.floor_plan_id
        log.info(
            "ocr handle start: floor_plan_id=%d category=%s s3_key=%s",
            floor_plan_id,
            msg.category,
            msg.s3_image_key,
        )
        try:
            fp = ocr_request_to_floorplan(
                msg,
                bucket=self.config.s3.bucket,
                region=self.config.s3.region,
            )
            log.debug("adapter ok: %s", fp.image_s3_url)

            with self.s3.download_temp(msg.s3_image_key) as local_path:
                log.info(
                    "image downloaded: %s (size=%d)",
                    local_path,
                    local_path.stat().st_size,
                )
                selected_pipeline = self._select_pipeline(msg.category)
                polygon_doc = selected_pipeline.process(local_path)
                overlay_meta = self._build_overlay_assets(
                    floor_plan_id=floor_plan_id,
                    category=msg.category,
                    local_path=local_path,
                    polygon_doc=polygon_doc,
                )

            # 5-12: polygon JSON 직접 publish (Mongo INSERT 없음)
            self.producer.publish(
                make_success_result(
                    floor_plan_id,
                    polygon_json=polygon_doc,
                    display_overlay_s3_key=overlay_meta["display_overlay_s3_key"],
                    zone_index_s3_key=overlay_meta["zone_index_s3_key"],
                    zone_index_map_s3_key=overlay_meta["zone_index_map_s3_key"],
                    zone_index_map=overlay_meta["zone_index_map"],
                )
            )
            log.info(
                "ocr handle SUCCESS: floor_plan_id=%d (polygon_json embedded)",
                floor_plan_id,
            )
        except S3DownloadError as exc:
            self._publish_failed(floor_plan_id, "S3_DOWNLOAD_FAILED", str(exc))
        except PipelineInitError as exc:
            self._publish_failed(floor_plan_id, "PIPELINE_INIT_FAILED", str(exc))
        except PipelineProcessError as exc:
            self._publish_failed(floor_plan_id, "MODEL_INFERENCE_FAILED", str(exc))
        except OcrResultPublishError as exc:
            log.exception(
                "ocr result publish failed after processing: "
                "floor_plan_id=%d category=%s",
                floor_plan_id,
                msg.category,
            )
            self._publish_failed(
                floor_plan_id,
                "RESULT_PUBLISH_FAILED",
                f"{type(exc).__name__}: {exc}",
            )
        except Exception as exc:  # noqa: BLE001
            log.exception(
                "unexpected error during OCR handling: floor_plan_id=%d category=%s",
                floor_plan_id,
                msg.category,
            )
            self._publish_failed(
                floor_plan_id,
                "INTERNAL_ERROR",
                f"{type(exc).__name__}: {exc}",
            )

    def _select_pipeline(self, category: str):
        if category == "FLOOR":
            return self.floor_pipeline
        if category == "HOME":
            return self.home_pipeline
        raise PipelineProcessError(f"unsupported OCR category: {category!r}")

    def _publish_failed(
        self, floor_plan_id: int, code: str, message: str
    ) -> None:
        log.error(
            "ocr handle FAILED: floor_plan_id=%d code=%s msg=%s",
            floor_plan_id,
            code,
            message,
        )
        try:
            self.producer.publish(
                make_failed_result(floor_plan_id, code, message)
            )
        except Exception:  # noqa: BLE001 — publish 자체 실패는 log 만
            log.exception(
                "FAILED publish 자체 실패: floor_plan_id=%d", floor_plan_id
            )

    def _build_overlay_assets(
        self,
        *,
        floor_plan_id: int,
        category: str,
        local_path,
        polygon_doc: dict,
    ) -> dict[str, object | None]:
        empty = {
            "display_overlay_s3_key": None,
            "zone_index_s3_key": None,
            "zone_index_map_s3_key": None,
            "zone_index_map": None,
        }
        if category != "FLOOR":
            return empty

        width = int(polygon_doc.get("width") or 0)
        height = int(polygon_doc.get("height") or 0)
        zones = polygon_doc.get("zones") or []
        if width <= 0 or height <= 0 or not isinstance(zones, list):
            return empty

        try:
            bundle = build_overlay_assets(
                width=width,
                height=height,
                zones=zones,
                out_dir=local_path.parent / "overlay_assets",
            )
            if bundle is None:
                return empty

            display_overlay_s3_key = f"floor_plans/{floor_plan_id}/display_overlay.png"
            zone_index_s3_key = f"floor_plans/{floor_plan_id}/zone_index.png"
            zone_index_map_s3_key = f"floor_plans/{floor_plan_id}/zone_index_map.json"
            self.s3.upload_file(
                bundle.display_overlay_path,
                display_overlay_s3_key,
                content_type="image/png",
            )
            self.s3.upload_file(
                bundle.zone_index_path,
                zone_index_s3_key,
                content_type="image/png",
            )
            self.s3.upload_file(
                bundle.zone_index_map_path,
                zone_index_map_s3_key,
                content_type="application/json",
            )
            return {
                "display_overlay_s3_key": display_overlay_s3_key,
                "zone_index_s3_key": zone_index_s3_key,
                "zone_index_map_s3_key": zone_index_map_s3_key,
                "zone_index_map": bundle.zone_index_map,
            }
        except (S3UploadError, RuntimeError, ValueError) as exc:
            log.warning(
                "overlay asset generation/upload skipped: floor_plan_id=%d cause=%s: %s",
                floor_plan_id,
                type(exc).__name__,
                exc,
            )
            return empty

    def start(self) -> None:
        """Blocking start. SIGTERM/SIGINT 시 graceful shutdown."""
        for sig in (signal.SIGTERM, signal.SIGINT):
            try:
                signal.signal(sig, self._on_signal)
            except (ValueError, OSError):
                # Windows / non-main thread 등에서 SIGTERM 미지원
                pass
        log.info("OcrWorker starting...")
        self.consumer.start()

    def _on_signal(self, signum: int, frame) -> None:
        log.info("signal received: %d. graceful shutdown.", signum)
        self.consumer.stop()
        self.producer.close()
        sys.exit(0)


def main() -> int:
    _setup_logging()
    log.info("loading config...")
    try:
        config = load_config()
    except SystemExit as exc:
        log.error("config error: %s", exc)
        return 2
    log.info(
        "config loaded: wss=wss://%s:%d%s s3=%s",
        config.wss.host,
        config.wss.port,
        config.wss.path,
        config.s3.bucket,
    )
    worker = OcrWorker(config)
    try:
        worker.start()
    except Exception:  # noqa: BLE001
        log.error("worker died unexpectedly:\n%s", traceback.format_exc())
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
