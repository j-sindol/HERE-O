"""M4 OCR worker — RabbitMQ ocr.request consume → S3 GET → pipeline → Mongo INSERT → ocr.result publish.

5-10 (S14P31A206-440) — Epic-5 1차 MVP closure.

배포 위치: V100 70.12.130.101 device 7 (5-3 환경 활용).
의존성: floorplan-worker extra (pika + boto3 + pymongo + python-dotenv).

사용:
    cd ai && uv run python -m ml.serve.ocr_worker.runner

흐름:
    BE → RabbitMQ ocr.request (OcrRequestMessage)
        → consumer → adapter (5-11) → S3 GET → run_preview_pipeline (5-4.2)
        → MongoDB INSERT (camelCase) → producer → ocr.result (OcrResultMessage)
"""
from .config import WorkerConfig

__all__ = ["WorkerConfig"]
