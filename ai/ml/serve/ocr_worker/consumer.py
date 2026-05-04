"""RabbitMQ ocr.request consumer (5-10 / S14P31A206-440).

BE Spring AMQP Jackson SNAKE_CASE JSON 메시지 수신 → handler 위임.
실패 시 ack (재시도는 worker 내부에서 처리, RabbitMQ retry 사용 X) +
OcrResultMessage(FAILED) publish.
"""
from __future__ import annotations

import json
import logging
from typing import Callable

from ml.datasets import OcrRequestMessage

from .config import RabbitMqSettings

log = logging.getLogger(__name__)

MessageHandler = Callable[[OcrRequestMessage], None]


def _make_pika_connection(settings: RabbitMqSettings):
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


class OcrRequestConsumer:
    """ocr.request 큐 consumer.

    handler 가 메시지 처리. 처리 끝나면 항상 ack (실패도). 이유:
    - 실패 처리는 worker 내부에서 retry 후 FAILED publish 로 BE 에 전달
    - RabbitMQ requeue 사용 시 동일 문제로 무한 retry 위험
    """

    def __init__(
        self,
        settings: RabbitMqSettings,
        handler: MessageHandler,
        prefetch_count: int = 1,
        *,
        _channel=None,
    ) -> None:
        self.settings = settings
        self.handler = handler
        self.prefetch_count = prefetch_count
        self._connection = None
        self._channel = _channel
        self._running = False

    def _channel_lazy(self):
        if self._channel is not None:
            return self._channel
        self._connection = _make_pika_connection(self.settings)
        self._channel = self._connection.channel()
        self._channel.basic_qos(prefetch_count=self.prefetch_count)
        return self._channel

    def start(self) -> None:
        """Blocking — Ctrl+C / SIGTERM 까지 listen."""
        ch = self._channel_lazy()
        ch.basic_consume(
            queue=self.settings.ocr_request_queue,
            on_message_callback=self._on_message,
            auto_ack=False,
        )
        self._running = True
        log.info(
            "ocr.request consumer started: queue=%s prefetch=%d",
            self.settings.ocr_request_queue,
            self.prefetch_count,
        )
        try:
            ch.start_consuming()
        except KeyboardInterrupt:
            log.info("KeyboardInterrupt — graceful shutdown.")
            self.stop()

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        if self._channel is not None:
            try:
                self._channel.stop_consuming()
            except Exception:  # noqa: BLE001
                pass
        if self._connection is not None:
            try:
                self._connection.close()
            except Exception:  # noqa: BLE001
                pass
        log.info("consumer stopped.")

    def _on_message(self, channel, method, properties, body: bytes) -> None:
        """RabbitMQ callback — 메시지 1건 처리."""
        delivery_tag = method.delivery_tag
        try:
            msg = self._parse(body)
        except Exception as exc:  # noqa: BLE001
            log.error(
                "message parse fail (ack to drop): cause=%s body[:200]=%r",
                exc,
                body[:200],
            )
            channel.basic_ack(delivery_tag=delivery_tag)
            return

        try:
            self.handler(msg)
        except Exception as exc:  # noqa: BLE001 — handler 가 자체 처리 못 한 경우
            log.exception(
                "handler raised (ack to avoid requeue loop): floor_plan_id=%s cause=%s",
                getattr(msg, "floor_plan_id", "?"),
                exc,
            )
        finally:
            channel.basic_ack(delivery_tag=delivery_tag)

    @staticmethod
    def _parse(body: bytes) -> OcrRequestMessage:
        """JSON bytes → OcrRequestMessage Pydantic 검증."""
        payload = json.loads(body.decode("utf-8"))
        # BE 가 schema_version 안 보내므로 기본값 적용
        payload.setdefault("schema_version", "1.0.0")
        return OcrRequestMessage.model_validate(payload)
