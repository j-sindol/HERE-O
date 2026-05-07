"""STOMP-over-WebSocket OCR request consumer.

The worker subscribes to RabbitMQ Web-STOMP and blocks like a normal queue
consumer. It does not poll. If the WebSocket/STOMP connection drops, the
consumer logs the reason as far as stomp.py exposes it and reconnects in-process.
"""
from __future__ import annotations

import json
import logging
import re
import time
from typing import Callable

from ml.datasets import OcrRequestMessage

from .config import WssSettings

log = logging.getLogger(__name__)

STOMP_HEARTBEAT_MS = 20_000


_OCR_REQUEST_FIELDS = {
    "floor_plan_id",
    "building_id",
    "s3_image_key",
    "requested_at",
    "schema_version",
}


def _camel_to_snake(key: str) -> str:
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", key).lower()


def _normalize_ocr_request_payload(payload: dict) -> dict:
    """Normalize BE camelCase payload to the AI Pydantic snake_case contract."""
    out: dict = {}
    for raw_key, value in payload.items():
        snake_key = _camel_to_snake(raw_key)
        if snake_key in _OCR_REQUEST_FIELDS:
            out[snake_key] = value
    return out


MessageHandler = Callable[[OcrRequestMessage], None]


def _import_stomp():
    """Lazy import so unit tests can run without the floorplan-worker extra."""
    try:
        import stomp
        from stomp import WSStompConnection
    except ImportError as exc:
        raise SystemExit(
            "stomp.py is not installed. Install worker dependencies:\n"
            "  cd ai && uv sync --extra floorplan-worker"
        ) from exc
    return stomp, WSStompConnection


def _make_wss_connection(settings: WssSettings):
    """Create a Web-STOMP connection with heartbeats below proxy idle timeout."""
    _, WSStompConnection = _import_stomp()
    conn = WSStompConnection(
        host_and_ports=[(settings.host, settings.port)],
        ws_path=settings.path,
        vhost=settings.vhost,
        heartbeats=(STOMP_HEARTBEAT_MS, STOMP_HEARTBEAT_MS),
    )
    if settings.use_ssl:
        conn.set_ssl(for_hosts=[(settings.host, settings.port)])
    return conn


class _OcrRequestListener:
    """stomp.py listener that validates, dispatches, and always acks."""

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
        if not message_id:
            return
        try:
            self.connection.ack(message_id, subscription=self.subscription_id)
        except TypeError:
            self.connection.ack(message_id)
        except Exception:  # noqa: BLE001
            log.exception("ack fail: message_id=%s", message_id)

    def on_error(self, frame) -> None:
        log.error(
            "STOMP ERROR frame: headers=%s body=%s",
            getattr(frame, "headers", {}),
            getattr(frame, "body", ""),
        )

    def on_disconnected(self) -> None:
        log.warning("STOMP disconnected: subscription_id=%s", self.subscription_id)

    def on_connected(self, frame) -> None:
        log.info("STOMP connected: server=%s", frame.headers.get("server", "?"))


class OcrRequestConsumer:
    """Long-running OCR request consumer.

    Empty queues do not cause sleeps or exits. The process remains subscribed.
    Transient Web-STOMP disconnects are handled by reconnecting in this class so
    the worker does not depend on an external shell loop.
    """

    SUBSCRIPTION_ID = "ocr-worker-1"

    def __init__(
        self,
        settings: WssSettings,
        handler: MessageHandler,
        prefetch_count: int = 1,
        *,
        _connection=None,
        reconnect_delay_sec: float = 3.0,
    ) -> None:
        self.settings = settings
        self.handler = handler
        self.prefetch_count = prefetch_count
        self._connection = _connection
        self.reconnect_delay_sec = reconnect_delay_sec
        self._running = False

    def _connection_lazy(self):
        if self._connection is None:
            self._connection = _make_wss_connection(self.settings)
        return self._connection

    def start(self) -> None:
        """Block forever until stop()/SIGTERM, reconnecting after drops."""
        self._running = True
        reconnects = 0

        while self._running:
            try:
                conn = self._connect_and_subscribe()
                reconnects = 0

                while self._running and self._is_connected(conn):
                    time.sleep(1)

                if self._running:
                    log.warning(
                        "STOMP connection lost: destination=%s reconnect_delay=%.1fs",
                        self.settings.ocr_request_destination,
                        self.reconnect_delay_sec,
                    )
            except KeyboardInterrupt:
                log.info("KeyboardInterrupt: graceful shutdown.")
                self._running = False
            except Exception as exc:  # noqa: BLE001
                reconnects += 1
                log.exception(
                    "STOMP consumer loop error: destination=%s reconnects=%d "
                    "delay=%.1fs cause=%s: %s",
                    self.settings.ocr_request_destination,
                    reconnects,
                    self.reconnect_delay_sec,
                    type(exc).__name__,
                    exc,
                )
            finally:
                self._close_connection()

            if self._running:
                time.sleep(self.reconnect_delay_sec)

        log.info("STOMP consumer stopped.")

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

    @staticmethod
    def _is_connected(conn) -> bool:
        try:
            return bool(conn.is_connected())
        except Exception:  # noqa: BLE001
            return False

    def stop(self) -> None:
        self._running = False
        self._close_connection()

    def _close_connection(self) -> None:
        if self._connection is None:
            return
        try:
            if self._is_connected(self._connection):
                self._connection.disconnect()
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "STOMP disconnect cleanup failed: cause=%s: %s",
                type(exc).__name__,
                exc,
            )
        finally:
            self._connection = None
