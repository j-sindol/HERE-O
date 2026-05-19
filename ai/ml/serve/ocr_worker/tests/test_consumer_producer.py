"""STOMP consumer/producer 테스트 (5-12 / S14P31A206-445).

stomp.py 실 연결 X — fake connection monkeypatch 로 흐름 검증.
"""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from ml.datasets import OcrRequestMessage
from ml.serve.ocr_worker.config import WssSettings
from ml.serve.ocr_worker.consumer import OcrRequestConsumer, _OcrRequestListener
from ml.serve.ocr_worker.producer import (
    OcrResultProducer,
    OcrResultPublishError,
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
        ocr_request_destination="/queue/ocr.request",
        ocr_result_destination="/exchange/hereo.direct/ocr.result",
    )


# ---------- Fake stomp.WSStompConnection ----------


class FakeConnection:
    """stomp.WSStompConnection 대체 — connect/subscribe/send/ack 만 추적."""

    def __init__(self) -> None:
        self.connect_args: tuple | None = None
        self.connect_count = 0
        self.subscriptions: list[dict] = []
        self.sent: list[dict] = []
        self.acked: list[tuple[str, str]] = []
        self.disconnected = False
        self._connected = False
        self.listeners: dict[str, object] = {}

    def set_listener(self, name: str, listener) -> None:
        self.listeners[name] = listener

    def connect(
        self,
        user: str,
        password: str,
        wait: bool = True,
        host: str = "/",
    ) -> None:
        self.connect_count += 1
        self.connect_args = (user, password, wait, host)
        self._connected = True

    def subscribe(
        self,
        *,
        destination: str,
        id: str,
        ack: str,
        headers: dict | None = None,
    ) -> None:
        self.subscriptions.append(
            {
                "destination": destination,
                "id": id,
                "ack": ack,
                "headers": headers or {},
            }
        )

    def send(
        self,
        *,
        destination: str,
        body: str,
        content_type: str | None = None,
        headers: dict | None = None,
    ) -> None:
        self.sent.append(
            {
                "destination": destination,
                "body": body,
                "content_type": content_type,
                "headers": headers or {},
            }
        )

    def ack(self, message_id: str, *, subscription: str | None = None) -> None:
        # stomp.py 8.x 시그니처 정합 — subscription 은 keyword only.
        # 두 번째 positional 인자는 stomp.py 에서 ``transaction`` 으로 해석되어
        # 'Bad transaction' STOMP frame 이 송출되는 회귀를 방지하기 위함.
        # 기존 검증 패턴 ``("m1", "ocr-worker-1") in conn.acked`` 가 그대로
        # 통과하도록 (message_id, subscription) 튜플을 보존한다.
        self.acked.append((message_id, subscription))

    def disconnect(self) -> None:
        self.disconnected = True
        self._connected = False

    def is_connected(self) -> bool:
        return self._connected


class FlakyDisconnectConnection(FakeConnection):
    """Disconnects once so consumer.start must reconnect and resubscribe."""

    def __init__(self) -> None:
        super().__init__()
        self._checks_since_connect = 0

    def connect(
        self,
        user: str,
        password: str,
        wait: bool = True,
        host: str = "/",
    ) -> None:
        super().connect(user, password, wait=wait, host=host)
        self._checks_since_connect = 0

    def is_connected(self) -> bool:
        self._checks_since_connect += 1
        if self.connect_count == 1 and self._checks_since_connect >= 2:
            self._connected = False
        return self._connected


class SendFailConnection(FakeConnection):
    """Raises during SEND to simulate stale producer STOMP connection."""

    def __init__(self, exc: Exception | None = None) -> None:
        super().__init__()
        self.exc = exc or RuntimeError("stale websocket")

    def send(
        self,
        *,
        destination: str,
        body: str,
        content_type: str | None = None,
        headers: dict | None = None,
    ) -> None:
        raise self.exc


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


def test_producer_publishes_success_with_overlay_metadata(wss_settings: WssSettings) -> None:
    conn = FakeConnection()
    conn._connected = True
    producer = OcrResultProducer(wss_settings, _connection=conn)

    producer.publish(
        make_success_result(
            42,
            polygon_json={"zones": []},
            display_overlay_s3_key="floor_plans/42/display_overlay.png",
            zone_index_s3_key="floor_plans/42/zone_index.png",
            zone_index_map_s3_key="floor_plans/42/zone_index_map.json",
            zone_index_map={"0,0,1": "zone_00"},
        )
    )

    payload = json.loads(conn.sent[0]["body"])
    assert payload["display_overlay_s3_key"] == "floor_plans/42/display_overlay.png"
    assert payload["zone_index_s3_key"] == "floor_plans/42/zone_index.png"
    assert payload["zone_index_map_s3_key"] == "floor_plans/42/zone_index_map.json"
    assert payload["zone_index_map"] == {"0,0,1": "zone_00"}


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


def test_producer_reconnects_and_retries_send_failure(
    wss_settings: WssSettings,
) -> None:
    first = SendFailConnection()
    second = FakeConnection()
    connections = [first, second]

    def factory(settings: WssSettings):
        return connections.pop(0)

    producer = OcrResultProducer(
        wss_settings,
        max_attempts=2,
        retry_delay_sec=0,
        _connection_factory=factory,
        _sleep=lambda _: None,
    )

    producer.publish(make_success_result(42, polygon_json={"ok": True}))

    assert first.connect_count == 1
    assert first.disconnected is True
    assert second.connect_count == 1
    assert len(second.sent) == 1
    payload = json.loads(second.sent[0]["body"])
    assert payload["floor_plan_id"] == 42
    assert payload["status"] == "SUCCESS"


def test_producer_raises_after_publish_retries_exhausted(
    wss_settings: WssSettings,
) -> None:
    created: list[SendFailConnection] = []

    def factory(settings: WssSettings):
        conn = SendFailConnection()
        created.append(conn)
        return conn

    producer = OcrResultProducer(
        wss_settings,
        max_attempts=2,
        retry_delay_sec=0,
        _connection_factory=factory,
        _sleep=lambda _: None,
    )

    with pytest.raises(OcrResultPublishError, match="after 2 attempt"):
        producer.publish(make_failed_result(42, "INTERNAL_ERROR", "boom"))

    assert len(created) == 2
    assert all(conn.disconnected for conn in created)


# ---------- consumer (listener) ----------


def _be_payload() -> dict:
    """BE Spring AMQP 가 publish 할 법한 JSON (no schema_version)."""
    return {
        "floor_plan_id": 42,
        "building_id": 7,
        "category": "FLOOR",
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
    assert received[0].category == "FLOOR"
    assert received[0].s3_image_key == "floor_plans/42/plan.png"
    assert ("m1", "ocr-worker-1") in conn.acked


def test_listener_accepts_home_category(wss_settings: WssSettings) -> None:
    conn = FakeConnection()
    conn._connected = True
    received: list[OcrRequestMessage] = []
    listener = _OcrRequestListener(lambda m: received.append(m), conn, "ocr-worker-1")
    listener.on_message(_make_frame(_be_payload() | {"category": "HOME"}, "m1h"))

    assert len(received) == 1
    assert received[0].category == "HOME"
    assert ("m1h", "ocr-worker-1") in conn.acked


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


def test_listener_missing_category_acks_to_drop(wss_settings: WssSettings) -> None:
    conn = FakeConnection()
    conn._connected = True
    handler_called = []
    listener = _OcrRequestListener(
        lambda m: handler_called.append(m), conn, "ocr-worker-1"
    )
    bad = _be_payload()
    bad.pop("category")
    listener.on_message(_make_frame(bad, "m5"))
    assert handler_called == []
    assert ("m5", "ocr-worker-1") in conn.acked


def test_listener_invalid_category_acks_to_drop(wss_settings: WssSettings) -> None:
    conn = FakeConnection()
    conn._connected = True
    handler_called = []
    listener = _OcrRequestListener(
        lambda m: handler_called.append(m), conn, "ocr-worker-1"
    )
    listener.on_message(
        _make_frame(_be_payload() | {"category": "OFFICE"}, "m6")
    )
    assert handler_called == []
    assert ("m6", "ocr-worker-1") in conn.acked


# ---------- OcrRequestConsumer (CONNECT + SUBSCRIBE) ----------


def test_consumer_connect_and_subscribe(wss_settings: WssSettings) -> None:
    """consumer.start 첫 진입 시 CONNECT + SUBSCRIBE 호출."""
    conn = FakeConnection()

    def handler(msg) -> None:
        pass

    consumer = OcrRequestConsumer(
        wss_settings, handler, prefetch_count=2, _connection=conn
    )

    # start() 는 blocking — 별도 thread 또는 stop() 호출로 종료
    def run():
        consumer.start()

    t = threading.Thread(target=run, daemon=True)
    t.start()

    # subscribe 가 등록될 때까지 대기 (max 1s)
    for _ in range(20):
        if conn.subscriptions:
            break
        time.sleep(0.05)
    consumer.stop()
    t.join(timeout=1)

    # CONNECT 호출 확인
    assert conn.connect_args == ("hereo", "hereo", True, "/")
    # SUBSCRIBE 호출 확인
    assert len(conn.subscriptions) == 1
    sub = conn.subscriptions[0]
    assert sub["destination"] == "/queue/ocr.request"
    assert sub["ack"] == "client"
    assert sub["headers"]["prefetch-count"] == "2"


def test_consumer_reconnects_and_resubscribes_on_disconnect(
    wss_settings: WssSettings,
) -> None:
    conn = FlakyDisconnectConnection()
    consumer = OcrRequestConsumer(
        wss_settings,
        lambda msg: None,
        prefetch_count=2,
        reconnect_delay_sec=0.01,
        _connection=conn,
    )

    t = threading.Thread(target=consumer.start, daemon=True)
    t.start()
    for _ in range(100):
        if conn.connect_count >= 2 and len(conn.subscriptions) >= 2:
            break
        time.sleep(0.02)
    consumer.stop()
    t.join(timeout=1)

    assert conn.connect_count >= 2
    assert len(conn.subscriptions) >= 2
    first, second = conn.subscriptions[:2]
    assert first["destination"] == "/queue/ocr.request"
    assert second["destination"] == "/queue/ocr.request"
    assert first["ack"] == "client"
    assert second["ack"] == "client"
