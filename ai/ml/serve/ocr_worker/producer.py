"""RabbitMQ ocr.result publisher (5-10 / S14P31A206-440).

AI worker → BE 결과 메시지 publish. BE Spring AMQP Jackson SNAKE_CASE 정합.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from ml.datasets import OcrResultMessage

from .config import RabbitMqSettings

log = logging.getLogger(__name__)


def _make_pika_connection(settings: RabbitMqSettings):
    """pika BlockingConnection lazy import + 생성."""
    import pika

    creds = pika.PlainCredentials(settings.user, settings.password)
    params = pika.ConnectionParameters(
        host=settings.host,
        port=settings.port,
        virtual_host=settings.vhost,
        credentials=creds,
        heartbeat=600,
        blocked_connection_timeout=300,
    )
    return pika.BlockingConnection(params)


class OcrResultPublishError(Exception):
    pass


class OcrResultProducer:
    """ocr.result exchange + routing key 로 publish."""

    def __init__(self, settings: RabbitMqSettings, *, _channel=None) -> None:
        self.settings = settings
        self._connection = None
        self._channel = _channel  # 테스트용 주입

    def _channel_lazy(self):
        if self._channel is not None:
            return self._channel
        self._connection = _make_pika_connection(self.settings)
        self._channel = self._connection.channel()
        return self._channel

    def publish(self, message: OcrResultMessage) -> None:
        """OcrResultMessage → JSON → publish.

        BE Jackson SNAKE_CASE + JavaTimeModule 정합:
        - field 이름 snake_case (Pydantic 기본)
        - datetime ISO 8601 with timezone
        """
        import pika

        body = self._serialize(message)
        try:
            ch = self._channel_lazy()
            ch.basic_publish(
                exchange=self.settings.ocr_result_exchange,
                routing_key=self.settings.ocr_result_routing_key,
                body=body,
                properties=pika.BasicProperties(
                    content_type="application/json",
                    delivery_mode=2,  # persistent
                ),
            )
        except Exception as exc:  # noqa: BLE001 — pika 다양 예외
            raise OcrResultPublishError(
                f"publish fail: exchange={self.settings.ocr_result_exchange!r} "
                f"rk={self.settings.ocr_result_routing_key!r} "
                f"cause={type(exc).__name__}: {exc}"
            ) from exc
        log.info(
            "ocr.result publish ok: floor_plan_id=%d status=%s",
            message.floor_plan_id,
            message.status,
        )

    @staticmethod
    def _serialize(message: OcrResultMessage) -> bytes:
        """Pydantic model_dump → JSON bytes. datetime ISO 변환."""
        data: dict[str, Any] = message.model_dump(mode="json")
        # schema_version 은 BE 가 모르는 필드 — 제거 (BE Jackson FAIL_ON_UNKNOWN
        # 가 default true 일 수 있음. 안전 위해 stripping).
        data.pop("schema_version", None)
        return json.dumps(data, ensure_ascii=False).encode("utf-8")

    def close(self) -> None:
        if self._connection is not None:
            try:
                self._connection.close()
            except Exception:  # noqa: BLE001
                pass
            self._connection = None
            self._channel = None


def make_failed_result(
    floor_plan_id: int,
    error_code: str,
    error_message: str,
) -> OcrResultMessage:
    """편의 헬퍼 — FAILED 결과 생성 (computed_at = now UTC)."""
    return OcrResultMessage(
        floor_plan_id=floor_plan_id,
        status="FAILED",
        error_code=error_code,
        error_message=error_message[:500],  # BE log 폭주 방지
        computed_at=datetime.now(timezone.utc),
    )


def make_success_result(
    floor_plan_id: int,
    mongo_doc_id: str,
) -> OcrResultMessage:
    """편의 헬퍼 — SUCCESS 결과 생성."""
    return OcrResultMessage(
        floor_plan_id=floor_plan_id,
        status="SUCCESS",
        mongo_doc_id=mongo_doc_id,
        computed_at=datetime.now(timezone.utc),
    )
