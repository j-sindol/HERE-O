"""STOMP consumer/producer 테스트 (5-12 / S14P31A206-445).

stomp.py 실 연결 X — fake connection monkeypatch 로 흐름 검증.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from ml.datasets import OcrRequestMessage
import ml.serve.ocr_worker.consumer as consumer_module
import ml.serve.ocr_worker.producer as producer_module
from ml.serve.ocr_worker.config import WssSettings
from ml.serve.ocr_worker.consumer import OcrRequestConsumer, _OcrRequestListener
from ml.serve.ocr_worker.producer import (
    OcrResultProducer,
    make_failed_result,
    make_success_result,
)


@pytest.fixture
def wss_settings() -> WssSettings:
    return WssSettings(
        host="k14a206.p.ssafy.io",
        port=443,
        path="/rabbitmq-ws/",
        use_ssl=True,
        user="hereo",
        password="hereo",
        vhost="/",
        ocr_request_destination="/amq/queue/ocr.request",
        ocr_result_destination="/exchange/hereo.direct/ocr.result",
    )


# ---------- Fake stomp.WSStompConnection ----------


class FakeConnection:
    """stomp.WSStompConnection 대체 — connect/subscribe/send/ack 만 추적."""

    def __init__(self) -> None:
        self.connect_args: tuple | None = None
        self.subscriptions: list[dict] = []
        self.sent: list[dict] = []
        self.send_errors: list[Exception] = []
        self.acked: list[tuple[str, str]] = []
        self.disconnected = False
        self._connected = False
        self.listeners: dict[str, object] = {}

    def set_listener(self, name: str, listener) -> None:
        self.listeners[name] = listener

    def connect(self, user: str, password: str, wait: bool = True, host: str = "/") -> None:
        self.connect_args = (user, password, wait, host)
        self._connected = True

    def subscribe(self, *, destination: str, id: str, ack: str, headers: dict | None = None) -> None:
        self.subscriptions.append({
            "destination": destination, "id": id, "ack": ack,
            "headers": headers or {},
        })

    def send(self, *, destination: str, body: str, content_type: str | None = None, headers: dict | None = None) -> None:
        if self.send_errors:
            raise self.send_errors.pop(0)
        self.sent.append({
            "destination": destination, "body": body,
            "content_type": content_type, "headers": headers or {},
        })

    def ack(
        self,
        message_id: str,
        subscription_id: str | None = None,
        *,
        subscription: str | None = None,
    ) -> None:
        self.acked.append((message_id, subscription or subscription_id or ""))

    def disconnect(self) -> None:
        self.disconnected = True
        self._connected = False

    def is_connected(self) -> bool:
        return self._connected


# ---------- producer ----------


def test_producer_publishes_success_with_polygon(wss_settings: WssSettings) -> None:
    conn = FakeConnection()
    conn._connected = True  # 이미 연결된 상태로 가정
    producer = OcrResultProducer(wss_settings, _connection=conn)
    polygon = {"regions": [{"region_id": 0}], "is_multi_unit": False}
    producer.publish(make_success_result(42, polygon_json=polygon))

    assert len(conn.sent) == 1
    s = conn.sent[0]
    assert s["destination"] == "/exchange/hereo.direct/ocr.result"
    assert s["content_type"] == "application/json"
    payload = json.loads(s["body"])
    assert payload["floor_plan_id"] == 42
    assert payload["status"] == "SUCCESS"
    assert payload["polygon_json"] == polygon
    assert "schema_version" not in payload


def test_producer_publishes_failed(wss_settings: WssSettings) -> None:
    conn = FakeConnection()
    conn._connected = True
    producer = OcrResultProducer(wss_settings, _connection=conn)
    producer.publish(
        make_failed_result(42, "MODEL_INFERENCE_FAILED", "GPU OOM")
    )
    payload = json.loads(conn.sent[0]["body"])
    assert payload["status"] == "FAILED"
    assert payload["error_code"] == "MODEL_INFERENCE_FAILED"
    assert payload["error_message"] == "GPU OOM"


def test_producer_reconnects_and_retries_after_send_failure(
    wss_settings: WssSettings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stale = FakeConnection()
    stale._connected = True
    stale.send_errors.append(RuntimeError("stale websocket"))
    fresh = FakeConnection()

    def make_conn(settings: WssSettings) -> FakeConnection:
        assert settings == wss_settings
        return fresh

    monkeypatch.setattr(producer_module, "_make_wss_connection", make_conn)
    producer = OcrResultProducer(
        wss_settings,
        _connection=stale,
        publish_attempts=2,
        retry_delay_sec=0,
    )

    producer.publish(make_success_result(42, polygon_json={"regions": []}))

    assert stale.disconnected
    assert fresh.connect_args == ("hereo", "hereo", True, "/")
    assert len(fresh.sent) == 1
    assert json.loads(fresh.sent[0]["body"])["status"] == "SUCCESS"


def test_make_failed_result_truncates_long_message() -> None:
    long_msg = "x" * 600
    msg = make_failed_result(1, "INTERNAL_ERROR", long_msg)
    assert len(msg.error_message) == 500


def test_make_success_result_uses_utc_now() -> None:
    msg = make_success_result(1, polygon_json={"k": "v"})
    assert msg.computed_at.tzinfo is not None
    assert (datetime.now(timezone.utc) - msg.computed_at).total_seconds() < 5


def test_make_success_with_mongo_doc_id_compat() -> None:
    """5-10 backward 호환 — mongo_doc_id 도 그대로 받음."""
    msg = make_success_result(1, mongo_doc_id="65f1abc")
    assert msg.mongo_doc_id == "65f1abc"
    assert msg.polygon_json is None


def test_producer_close_disconnects(wss_settings: WssSettings) -> None:
    conn = FakeConnection()
    conn._connected = True
    producer = OcrResultProducer(wss_settings, _connection=conn)
    producer.close()
    assert conn.disconnected


# ---------- consumer (listener) ----------


def _be_payload() -> dict:
    """BE Spring AMQP 가 publish 할 법한 JSON (no schema_version)."""
    return {
        "floor_plan_id": 42,
        "building_id": 7,
        "s3_image_key": "floor_plans/42/plan.png",
        "requested_at": "2026-05-04T12:00:00+00:00",
    }


def _make_frame(body, message_id: str = "msg-1") -> SimpleNamespace:
    """STOMP MESSAGE frame — headers + body."""
    if isinstance(body, dict):
        body = json.dumps(body)
    return SimpleNamespace(
        headers={"message-id": message_id, "subscription": "ocr-worker-1"},
        body=body,
    )


def test_listener_parses_be_payload_and_dispatches(wss_settings: WssSettings) -> None:
    conn = FakeConnection()
    conn._connected = True
    received: list[OcrRequestMessage] = []

    def handler(msg: OcrRequestMessage) -> None:
        received.append(msg)

    listener = _OcrRequestListener(handler, conn, "ocr-worker-1")
    listener.on_message(_make_frame(_be_payload(), "m1"))

    assert len(received) == 1
    assert received[0].floor_plan_id == 42
    assert received[0].s3_image_key == "floor_plans/42/plan.png"
    assert ("m1", "ocr-worker-1") in conn.acked


def test_listener_invalid_json_acks_to_drop(wss_settings: WssSettings) -> None:
    conn = FakeConnection()
    conn._connected = True
    handler_called = []
    listener = _OcrRequestListener(
        lambda m: handler_called.append(m), conn, "ocr-worker-1"
    )
    listener.on_message(_make_frame("not-json{{{", "m2"))
    assert handler_called == []
    assert ("m2", "ocr-worker-1") in conn.acked


def test_listener_handler_exception_still_acks(wss_settings: WssSettings) -> None:
    conn = FakeConnection()
    conn._connected = True

    def bad_handler(msg: OcrRequestMessage) -> None:
        raise RuntimeError("simulated handler crash")

    listener = _OcrRequestListener(bad_handler, conn, "ocr-worker-1")
    listener.on_message(_make_frame(_be_payload(), "m3"))
    # 예외 발생해도 ack (requeue 무한 loop 방지)
    assert ("m3", "ocr-worker-1") in conn.acked


def test_listener_invalid_pydantic_acks_to_drop(wss_settings: WssSettings) -> None:
    """Pydantic 검증 실패도 parse fail 로 분류 → ack drop."""
    conn = FakeConnection()
    conn._connected = True
    handler_called = []
    listener = _OcrRequestListener(
        lambda m: handler_called.append(m), conn, "ocr-worker-1"
    )
    bad = {**_be_payload(), "floor_plan_id": -1}  # ge=1 violation
    listener.on_message(_make_frame(bad, "m4"))
    assert handler_called == []
    assert ("m4", "ocr-worker-1") in conn.acked


# ---------- OcrRequestConsumer (CONNECT + SUBSCRIBE) ----------


def test_consumer_connect_and_subscribe(wss_settings: WssSettings) -> None:
    """consumer.start 첫 진입 시 CONNECT + SUBSCRIBE 호출."""
    conn = FakeConnection()
    captured = {"running": False}

    def handler(msg) -> None:
        pass

    consumer = OcrRequestConsumer(
        wss_settings, handler, prefetch_count=2, _connection=conn
    )

    # start() 는 blocking — 별도 thread 또는 stop() 호출로 종료
    import threading
    def run():
        try:
            consumer.start()
        finally:
            captured["running"] = False

    t = threading.Thread(target=run, daemon=True)
    t.start()

    # subscribe 가 등록될 때까지 대기 (max 1s)
    import time
    for _ in range(20):
        if conn.subscriptions:
            break
        time.sleep(0.05)
    consumer.stop()

    # CONNECT 호출 확인
    assert conn.connect_args == ("hereo", "hereo", True, "/")
    # SUBSCRIBE 호출 확인
    assert len(conn.subscriptions) == 1
    sub = conn.subscriptions[0]
    assert sub["destination"] == "/amq/queue/ocr.request"
    assert sub["ack"] == "client"
    assert sub["headers"]["prefetch-count"] == "2"


def test_consumer_reconnects_after_disconnect(
    wss_settings: WssSettings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conns = [FakeConnection(), FakeConnection()]
    connect_count = {"n": 0}

    def make_conn(settings):
        conn = conns[connect_count["n"]]
        connect_count["n"] += 1
        return conn

    monkeypatch.setattr(consumer_module, "_make_wss_connection", make_conn)
    consumer = OcrRequestConsumer(
        wss_settings,
        lambda msg: None,
        reconnect_delay_sec=0.01,
    )

    import threading
    import time

    t = threading.Thread(target=consumer.start, daemon=True)
    t.start()

    for _ in range(20):
        if conns[0].subscriptions:
            break
        time.sleep(0.01)

    conns[0].disconnect()

    for _ in range(150):
        if conns[1].subscriptions:
            break
        time.sleep(0.01)

    consumer.stop()
    t.join(timeout=1)

    assert len(conns[0].subscriptions) == 1
    assert len(conns[1].subscriptions) == 1
    assert conns[1].subscriptions[0]["destination"] == "/amq/queue/ocr.request"
