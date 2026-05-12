"""STOMP over WebSocket consumer (5-12 / S14P31A206-445).

5-10 의 pika (AMQP 5672 직접) 를 stomp.py + Web-STOMP (WSS via Nginx) 로 교체.
근거: nginx.conf line 85 — "GPU outbound가 80/443으로 제한되어 native AMQP(5672) 직접 연결 불가 → WSS로 통합".

BE 외부 노출 endpoint:
    wss://k14a206.p.ssafy.io/rabbitmq-ws/ → rabbitmq:15674

ack 정책 (5-10 정책 유지):
    handler 가 raise 해도 ack — RabbitMQ requeue 무한 loop 방지.
    실패는 worker 내부에서 OcrResultMessage(FAILED) publish 로 BE 통보.
"""
from __future__ import annotations


import re
import json
import logging
import time
from typing import Callable

from ml.datasets import OcrRequestMessage

from .config import WssSettings

log = logging.getLogger(__name__)


_OCR_REQUEST_FIELDS = {
    "floor_plan_id",
    "building_id",
    "category",
    "s3_image_key",
    "requested_at",
    "schema_version",
}


def _camel_to_snake(key: str) -> str:
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", key).lower()


def _normalize_ocr_request_payload(payload: dict) -> dict:
    """BE camelCase → snake_case + 모델 외 필드 drop.

    BE Kotlin Jackson 기본 직렬화가 camelCase 라 AI Pydantic 모델(snake_case)
    과 키 이름이 어긋남. 또 BE 가 s3ImageUrl 같이 모델에 없는 필드도 같이
    보내므로 알려진 필드만 keep.
    """
    out: dict = {}
    for raw_key, value in payload.items():
        snake_key = _camel_to_snake(raw_key)
        if snake_key in _OCR_REQUEST_FIELDS:
            out[snake_key] = value
    return out

MessageHandler = Callable[[OcrRequestMessage], None]


def _import_stomp():
    """stomp.py lazy import. floorplan-worker extra 미설치 시 명확 에러."""
    try:
        import stomp
        from stomp import WSStompConnection
    except ImportError as exc:
        raise SystemExit(
            "stomp.py 미설치. 다음 명령으로 의존성 설치:\n"
            "  cd ai && uv sync --extra floorplan-worker"
        ) from exc
    return stomp, WSStompConnection


def _make_wss_connection(settings: WssSettings):
    """stomp.WSStompConnection 생성 (CONNECT 미수행, 호출자가 connect).

    heartbeats=(60000, 60000): RabbitMQ Web-STOMP 1분 idle disconnect 회피.
    stomp.py 8.x 에서 heartbeats 는 Connection 생성자의 정식 kwarg —
    connect() 에 넘기면 STOMP CONNECT frame 의 keyword header 가 되어 무효.
    """
    _, WSStompConnection = _import_stomp()
    conn = WSStompConnection(
        host_and_ports=[(settings.host, settings.port)],
        ws_path=settings.path,
        vhost=settings.vhost,
        heartbeats=(60000, 60000),
    )
    if settings.use_ssl:
        conn.set_ssl(for_hosts=[(settings.host, settings.port)])
    return conn


class _OcrRequestListener:
    """stomp.ConnectionListener 호환 — on_message 만 구현."""

    def __init__(
        self,
        handler: MessageHandler,
        connection,
        subscription_id: str,
    ) -> None:
        self.handler = handler
        self.connection = connection
        self.subscription_id = subscription_id

    def on_message(self, frame) -> None:
        """STOMP MESSAGE frame 처리. headers + body."""
        message_id = frame.headers.get("message-id", "")
        try:
            payload = json.loads(
                frame.body.decode() if isinstance(frame.body, bytes) else frame.body
            )
        except Exception as exc:  # noqa: BLE001
            log.error(
                "STOMP message parse fail (ack to drop): cause=%s body[:200]=%r",
                exc,
                frame.body[:200] if frame.body else "",
            )
            self._safe_ack(message_id)
            return

        # BE 가 schema_version 안 보내므로 기본값 적용
        payload.setdefault("schema_version", "1.0.0")
        payload = _normalize_ocr_request_payload(payload)
        try:
            msg = OcrRequestMessage.model_validate(payload)
        except Exception as exc:  # noqa: BLE001
            log.error(
                "OcrRequestMessage validate fail (ack to drop): cause=%s payload=%r",
                exc,
                payload,
            )
            self._safe_ack(message_id)
            return

        try:
            self.handler(msg)
        except Exception as exc:  # noqa: BLE001
            log.exception(
                "handler raised (ack to avoid requeue loop): floor_plan_id=%s cause=%s",
                getattr(msg, "floor_plan_id", "?"),
                exc,
            )
        finally:
            self._safe_ack(message_id)

    def _safe_ack(self, message_id: str) -> None:
        """STOMP MESSAGE 에 대한 client-ack 전송.

        stomp.py 8.x 의 ``Connection12.ack(message_id, subscription=...)`` 시그니처
        에 맞춰 subscription 은 keyword 인자로 전달한다. 두 번째 positional
        로 subscription_id 를 넘기면 stomp.py 는 그것을 ``transaction`` 으로
        해석하여 잘못된 STOMP frame (transaction header) 을 방출 → BE/RMQ
        측에서 'Bad transaction' 응답이 발생할 수 있어 금지.

        라이브러리/Fake 가 ``subscription`` kwarg 를 모를 경우 (오래된 stomp.py
        나 시그니처가 다른 fake) ``TypeError`` 로 흘러 1-인자 fallback 을 시도.
        """
        if not message_id:
            return
        try:
            self.connection.ack(message_id, subscription=self.subscription_id)
        except TypeError:
            # subscription kwarg 미지원 (legacy stomp.py / 호환 fake) — 1-인자 fallback
            self.connection.ack(message_id)
        except Exception:  # noqa: BLE001
            log.exception("ack fail: message_id=%s", message_id)

    # stomp.ConnectionListener 의 다른 callback 들 (no-op)
    def on_error(self, frame) -> None:
        log.error("STOMP ERROR frame: %s", frame.body)

    def on_disconnected(self) -> None:
        log.warning("STOMP disconnected")

    def on_connected(self, frame) -> None:
        log.info("STOMP connected: server=%s", frame.headers.get("server", "?"))


class OcrRequestConsumer:
    """ocr.request STOMP destination subscriber.

    handler 가 메시지 처리. 처리 끝나면 항상 ack (실패도) — 5-10 정책 유지.
    """

    SUBSCRIPTION_ID = "ocr-worker-1"

    def __init__(
        self,
        settings: WssSettings,
        handler: MessageHandler,
        prefetch_count: int = 1,
        reconnect_delay_sec: float = 3.0,
        *,
        _connection=None,
    ) -> None:
        self.settings = settings
        self.handler = handler
        self.prefetch_count = prefetch_count
        self.reconnect_delay_sec = reconnect_delay_sec
        self._connection = _connection  # 테스트 주입
        self._connection_injected = _connection is not None
        self._running = False

    def _connection_lazy(self):
        if self._connection is None:
            self._connection = _make_wss_connection(self.settings)
        return self._connection

    def _connect_and_subscribe(self):
        conn = self._connection_lazy()
        listener = _OcrRequestListener(
            handler=self.handler,
            connection=conn,
            subscription_id=self.SUBSCRIPTION_ID,
        )
        conn.set_listener("ocr.request", listener)

        conn.connect(
            self.settings.user,
            self.settings.password,
            wait=True,
            host=self.settings.vhost,
        )

        conn.subscribe(
            destination=self.settings.ocr_request_destination,
            id=self.SUBSCRIPTION_ID,
            ack="client",
            headers={"prefetch-count": str(self.prefetch_count)},
        )
        log.info(
            "STOMP consumer started: destination=%s prefetch=%d",
            self.settings.ocr_request_destination,
            self.prefetch_count,
        )
        return conn

    def _start_once(self) -> None:
        """Blocking — disconnect/SIGTERM 까지 listen."""
        conn = self._connection_lazy()
        listener = _OcrRequestListener(
            handler=self.handler,
            connection=conn,
            subscription_id=self.SUBSCRIPTION_ID,
        )
        conn.set_listener("ocr.request", listener)

        # CONNECT — RabbitMQ Web-STOMP 는 user/pass 필수
        # (heartbeats 는 _make_wss_connection 의 Connection 생성자에 설정됨)
        conn.connect(
            self.settings.user,
            self.settings.password,
            wait=True,
            host=self.settings.vhost,
        )

        # SUBSCRIBE — ack=client (수동 ack), prefetch 는 STOMP `prefetch-count` header
        conn.subscribe(
            destination=self.settings.ocr_request_destination,
            id=self.SUBSCRIPTION_ID,
            ack="client",
            headers={"prefetch-count": str(self.prefetch_count)},
        )
        self._running = True
        log.info(
            "STOMP consumer started: destination=%s prefetch=%d",
            self.settings.ocr_request_destination,
            self.prefetch_count,
        )

        # blocking — 외부에서 stop() 호출하거나 connection 끊기 전까지 무한 대기
        try:
            while self._running and self._is_connected(conn):
                time.sleep(1)
        except KeyboardInterrupt:
            log.info("KeyboardInterrupt — graceful shutdown.")
        finally:
            self.stop()

    def start(self) -> None:
        """Blocking listener with in-process reconnect on STOMP disconnect."""
        self._running = True
        try:
            while self._running:
                conn = None
                try:
                    conn = self._connect_and_subscribe()
                    while self._running and self._is_connected(conn):
                        time.sleep(1)
                    if self._running:
                        log.warning(
                            "STOMP connection lost; reconnecting in %.1fs",
                            self.reconnect_delay_sec,
                        )
                except KeyboardInterrupt:
                    log.info("KeyboardInterrupt: graceful shutdown.")
                    self._running = False
                    break
                except Exception as exc:  # noqa: BLE001
                    if self._running:
                        log.exception(
                            "STOMP consumer loop failed; reconnecting in %.1fs: %s",
                            self.reconnect_delay_sec,
                            exc,
                        )
                finally:
                    self._disconnect_current(conn)

                if self._running:
                    time.sleep(self.reconnect_delay_sec)
        except KeyboardInterrupt:
            log.info("KeyboardInterrupt: graceful shutdown.")
        finally:
            self._running = False
            self._disconnect_current(self._connection)
            log.info("STOMP consumer stopped.")

    @staticmethod
    def _is_connected(conn) -> bool:
        """stomp.py 8.x — is_connected() method."""
        try:
            return bool(conn.is_connected())
        except Exception:  # noqa: BLE001
            return False

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        self._disconnect_current(self._connection)

    def _disconnect_current(self, conn) -> None:
        if conn is not None:
            try:
                if self._is_connected(conn):
                    conn.disconnect()
            except Exception:  # noqa: BLE001
                pass
        if not self._connection_injected and conn is self._connection:
            self._connection = None
