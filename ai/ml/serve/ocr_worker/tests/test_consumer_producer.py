"""RabbitMQ consumer/producer 테스트 (5-10 / S14P31A206-440).

실 pika 연결 X — channel monkeypatch 로 흐름 검증.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from ml.datasets import OcrRequestMessage
from ml.serve.ocr_worker.config import RabbitMqSettings
from ml.serve.ocr_worker.consumer import OcrRequestConsumer
from ml.serve.ocr_worker.producer import (
    OcrResultProducer,
    make_failed_result,
    make_success_result,
)


# ---------- helpers ----------


@pytest.fixture
def rabbit_settings() -> RabbitMqSettings:
    return RabbitMqSettings(
        host="localhost",
        port=5672,
        user="hereo",
        password="hereo",
        vhost="/",
        ocr_request_queue="ocr.request",
        ocr_result_exchange="hereo.direct",
        ocr_result_routing_key="ocr.result",
    )


# ---------- producer ----------


class FakeChannel:
    def __init__(self) -> None:
        self.published: list[dict] = []
        self.consume_callback = None

    def basic_publish(self, exchange, routing_key, body, properties=None):
        self.published.append(
            {
                "exchange": exchange,
                "routing_key": routing_key,
                "body": body,
                "content_type": getattr(properties, "content_type", None),
                "delivery_mode": getattr(properties, "delivery_mode", None),
            }
        )

    def basic_qos(self, prefetch_count: int) -> None:
        self.prefetch_count = prefetch_count

    def basic_consume(self, *, queue, on_message_callback, auto_ack):
        self.queue = queue
        self.consume_callback = on_message_callback
        self.auto_ack = auto_ack

    def basic_ack(self, delivery_tag):
        self.acked = delivery_tag

    def start_consuming(self):
        pass

    def stop_consuming(self):
        pass


def test_producer_publishes_success(rabbit_settings: RabbitMqSettings) -> None:
    ch = FakeChannel()
    producer = OcrResultProducer(rabbit_settings, _channel=ch)
    msg = make_success_result(floor_plan_id=42, mongo_doc_id="65f1abc")
    producer.publish(msg)

    assert len(ch.published) == 1
    pub = ch.published[0]
    assert pub["exchange"] == "hereo.direct"
    assert pub["routing_key"] == "ocr.result"
    assert pub["content_type"] == "application/json"
    assert pub["delivery_mode"] == 2
    payload = json.loads(pub["body"])
    assert payload["floor_plan_id"] == 42
    assert payload["status"] == "SUCCESS"
    assert payload["mongo_doc_id"] == "65f1abc"
    assert "schema_version" not in payload  # stripped


def test_producer_publishes_failed(rabbit_settings: RabbitMqSettings) -> None:
    ch = FakeChannel()
    producer = OcrResultProducer(rabbit_settings, _channel=ch)
    msg = make_failed_result(
        floor_plan_id=42,
        error_code="MODEL_INFERENCE_FAILED",
        error_message="GPU OOM",
    )
    producer.publish(msg)
    payload = json.loads(ch.published[0]["body"])
    assert payload["status"] == "FAILED"
    assert payload["error_code"] == "MODEL_INFERENCE_FAILED"
    assert payload["error_message"] == "GPU OOM"


def test_make_failed_result_truncates_long_message() -> None:
    long_msg = "x" * 600
    msg = make_failed_result(1, "INTERNAL_ERROR", long_msg)
    assert len(msg.error_message) == 500


# ---------- consumer ----------


def _be_payload() -> dict:
    """BE Spring AMQP 가 publish 할 법한 JSON (no schema_version)."""
    return {
        "floor_plan_id": 42,
        "building_id": 7,
        "s3_image_key": "floor_plans/42/plan.png",
        "requested_at": "2026-05-04T12:00:00+00:00",
    }


def test_consumer_parses_be_payload_and_dispatches(
    rabbit_settings: RabbitMqSettings,
) -> None:
    ch = FakeChannel()
    received: list[OcrRequestMessage] = []

    def handler(msg: OcrRequestMessage) -> None:
        received.append(msg)

    consumer = OcrRequestConsumer(rabbit_settings, handler, _channel=ch)
    consumer.start()  # registers callback (FakeChannel start_consuming is no-op)

    body = json.dumps(_be_payload()).encode("utf-8")
    method = SimpleNamespace(delivery_tag="tag-1")
    ch.consume_callback(ch, method, None, body)

    assert len(received) == 1
    assert received[0].floor_plan_id == 42
    assert received[0].s3_image_key == "floor_plans/42/plan.png"
    assert ch.acked == "tag-1"


def test_consumer_invalid_json_acks_to_drop(
    rabbit_settings: RabbitMqSettings,
) -> None:
    ch = FakeChannel()
    handler_called = []
    consumer = OcrRequestConsumer(
        rabbit_settings, lambda m: handler_called.append(m), _channel=ch
    )
    consumer.start()

    bad_body = b"not-json{{{"
    method = SimpleNamespace(delivery_tag="tag-2")
    ch.consume_callback(ch, method, None, bad_body)
    # Handler 미호출, 메시지 ack drop
    assert handler_called == []
    assert ch.acked == "tag-2"


def test_consumer_handler_exception_still_acks(
    rabbit_settings: RabbitMqSettings,
) -> None:
    ch = FakeChannel()

    def bad_handler(msg: OcrRequestMessage) -> None:
        raise RuntimeError("simulated handler crash")

    consumer = OcrRequestConsumer(rabbit_settings, bad_handler, _channel=ch)
    consumer.start()

    body = json.dumps(_be_payload()).encode("utf-8")
    method = SimpleNamespace(delivery_tag="tag-3")
    ch.consume_callback(ch, method, None, body)
    # 예외 발생해도 ack 진행 (requeue 무한 loop 방지)
    assert ch.acked == "tag-3"


def test_consumer_invalid_pydantic_acks_to_drop(
    rabbit_settings: RabbitMqSettings,
) -> None:
    """Pydantic 검증 실패도 parse fail 로 분류 → ack drop."""
    ch = FakeChannel()
    handler_called = []
    consumer = OcrRequestConsumer(
        rabbit_settings, lambda m: handler_called.append(m), _channel=ch
    )
    consumer.start()

    bad = {**_be_payload(), "floor_plan_id": -1}  # ge=1 violation
    body = json.dumps(bad).encode("utf-8")
    method = SimpleNamespace(delivery_tag="tag-4")
    ch.consume_callback(ch, method, None, body)
    assert handler_called == []
    assert ch.acked == "tag-4"


def test_make_success_result_uses_utc_now() -> None:
    msg = make_success_result(1, "doc")
    assert msg.computed_at.tzinfo is not None
    assert (datetime.now(timezone.utc) - msg.computed_at).total_seconds() < 5
