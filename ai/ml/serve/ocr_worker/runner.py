"""OCR worker daemon entry point (5-10 / S14P31A206-440).

실행:
    cd ai && uv run python -m ml.serve.ocr_worker.runner

흐름 1건 (consumer callback 내부):
    1. OcrRequestMessage 검증 (consumer)
    2. ocr_request_to_floorplan adapter (5-11) → FloorplanRequest
    3. S3Client.download_temp(s3_image_key) → local PNG/JPG
    4. M4Pipeline.process(local_path) → polygon dict
    5. MongoWriter.insert_polygon(polygon) → mongo_doc_id
    6. OcrResultProducer.publish(SUCCESS, mongo_doc_id)
    7. 예외 시 OcrResultProducer.publish(FAILED, error_code, error_message)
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
from .mongo_writer import MongoInsertError, MongoWriter
from .pipeline import M4Pipeline, PipelineInitError, PipelineProcessError
from .producer import OcrResultProducer, make_failed_result, make_success_result
from .s3_client import S3Client, S3DownloadError

log = logging.getLogger(__name__)


def _setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )


class OcrWorker:
    """consumer + producer + s3 + mongo + pipeline 를 묶는 facade."""

    def __init__(
        self,
        config: WorkerConfig,
        *,
        s3_client: S3Client | None = None,
        mongo_writer: MongoWriter | None = None,
        pipeline: M4Pipeline | None = None,
        producer: OcrResultProducer | None = None,
    ) -> None:
        self.config = config
        self.s3 = s3_client or S3Client(config.s3)
        self.mongo = mongo_writer or MongoWriter(config.mongo)
        self.pipeline = pipeline or M4Pipeline()
        self.producer = producer or OcrResultProducer(config.rabbitmq)
        self.consumer = OcrRequestConsumer(
            settings=config.rabbitmq,
            handler=self.handle,
            prefetch_count=config.worker.prefetch_count,
        )

    def handle(self, msg: OcrRequestMessage) -> None:
        """1건 처리 + 결과 publish.

        실패 분류:
          - S3DownloadError → S3_DOWNLOAD_FAILED
          - PipelineInitError → PIPELINE_INIT_FAILED
          - PipelineProcessError → MODEL_INFERENCE_FAILED
          - MongoInsertError → MONGO_INSERT_FAILED
          - 그 외 → INTERNAL_ERROR
        """
        floor_plan_id = msg.floor_plan_id
        log.info(
            "ocr handle start: floor_plan_id=%d s3_key=%s",
            floor_plan_id,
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
                polygon_doc = self.pipeline.process(local_path)

            mongo_doc_id = self.mongo.insert_polygon(polygon_doc)
            self.producer.publish(make_success_result(floor_plan_id, mongo_doc_id))
            log.info(
                "ocr handle SUCCESS: floor_plan_id=%d mongo_doc_id=%s",
                floor_plan_id,
                mongo_doc_id,
            )
        except S3DownloadError as exc:
            self._publish_failed(floor_plan_id, "S3_DOWNLOAD_FAILED", str(exc))
        except PipelineInitError as exc:
            self._publish_failed(floor_plan_id, "PIPELINE_INIT_FAILED", str(exc))
        except PipelineProcessError as exc:
            self._publish_failed(floor_plan_id, "MODEL_INFERENCE_FAILED", str(exc))
        except MongoInsertError as exc:
            self._publish_failed(floor_plan_id, "MONGO_INSERT_FAILED", str(exc))
        except Exception as exc:  # noqa: BLE001
            log.exception("unexpected error: floor_plan_id=%d", floor_plan_id)
            self._publish_failed(
                floor_plan_id,
                "INTERNAL_ERROR",
                f"{type(exc).__name__}: {exc}",
            )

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
        self.mongo.close()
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
        "config loaded: rabbitmq=%s:%d s3=%s mongo=%s:%d",
        config.rabbitmq.host,
        config.rabbitmq.port,
        config.s3.bucket,
        config.mongo.host,
        config.mongo.port,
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
