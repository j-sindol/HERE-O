"""STOMP over WebSocket producer (5-12 / S14P31A206-445).

5-10 의 pika (AMQP 5672 직접) 를 stomp.py + Web-STOMP (WSS via Nginx) 로 교체.

5-12 합의: polygon JSON 을 RMQ 메시지에 직접 담아 BE 가 자체 저장 (Mongo INSERT 우회).
make_success_result() 헬퍼는 polygon_json 인자를 받아 OcrResultMessage 에 포함.
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from typing import Any, Callable

from ml.datasets import OcrResultMessage

from .config import WssSettings

log = logging.getLogger(__name__)


def _import_stomp():
    """stomp.py lazy import."""
    try:
        from stomp import WSStompConnection
    except ImportError as exc:
        raise SystemExit(
            "stomp.py 미설치. 다음 명령으로 의존성 설치:\n"
            "  cd ai && uv sync --extra floorplan-worker"
        ) from exc
    return WSStompConnection


def _make_wss_connection(settings: WssSettings):
    """heartbeats=(60000, 60000) 는 stomp.py 8.x Connection 생성자의 정식 kwarg —
    connect() 에 넘기면 무효. idle disconnect 회피."""
    WSStompConnection = _import_stomp()
    conn = WSStompConnection(
        host_and_ports=[(settings.host, settings.port)],
        ws_path=settings.path,
        vhost=settings.vhost,
        heartbeats=(60000, 60000),
    )
    if settings.use_ssl:
        conn.set_ssl(for_hosts=[(settings.host, settings.port)])
    return conn


class OcrResultPublishError(Exception):
    pass


class OcrResultProducer:
    """ocr.result STOMP destination publisher."""

    def __init__(
        self,
        settings: WssSettings,
        *,
        max_attempts: int = 3,
        retry_delay_sec: float = 0.5,
        _connection=None,
        _connection_factory: Callable[[WssSettings], Any] | None = None,
        _sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings
        self.max_attempts = max(1, max_attempts)
        self.retry_delay_sec = max(0.0, retry_delay_sec)
        self._connection = _connection
        self._connection_factory = _connection_factory or _make_wss_connection
        self._sleep = _sleep

    def _connection_lazy(self):
        if self._connection is not None:
            return self._connection
        conn = self._connection_factory(self.settings)
        # (heartbeats 는 _make_wss_connection 의 Connection 생성자에 설정됨)
        conn.connect(
            self.settings.user,
            self.settings.password,
            wait=True,
            host=self.settings.vhost,
        )
        self._connection = conn
        return self._connection

    def _drop_connection(self) -> None:
        if self._connection is None:
            return
        try:
            if self._connection.is_connected():
                self._connection.disconnect()
        except Exception:  # noqa: BLE001
            pass
        self._connection = None

    def publish(self, message: OcrResultMessage) -> None:
        """OcrResultMessage → JSON → STOMP SEND.

        BE Spring AMQP Jackson SNAKE_CASE 정합:
        - field 이름 snake_case (Pydantic 기본)
        - datetime ISO 8601
        """
        body = self._serialize(message)
        last_exc: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                conn = self._connection_lazy()
                conn.send(
                    destination=self.settings.ocr_result_destination,
                    body=body,
                    content_type="application/json",
                    headers={"persistent": "true"},
                )
                log.info(
                    "ocr.result publish ok: floor_plan_id=%d status=%s "
                    "attempt=%d/%d (polygon_json=%s, mongo_doc_id=%s)",
                    message.floor_plan_id,
                    message.status,
                    attempt,
                    self.max_attempts,
                    "set" if message.polygon_json else "none",
                    message.mongo_doc_id or "none",
                )
                return
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                self._drop_connection()
                if attempt >= self.max_attempts:
                    break
                log.warning(
                    "ocr.result publish failed; retrying: floor_plan_id=%d "
                    "status=%s destination=%s attempt=%d/%d cause=%s: %s",
                    message.floor_plan_id,
                    message.status,
                    self.settings.ocr_result_destination,
                    attempt,
                    self.max_attempts,
                    type(exc).__name__,
                    exc,
                )
                if self.retry_delay_sec:
                    self._sleep(self.retry_delay_sec)
        assert last_exc is not None
        raise OcrResultPublishError(
            f"STOMP publish fail after {self.max_attempts} attempt(s): "
            f"floor_plan_id={message.floor_plan_id} status={message.status!r} "
            f"destination={self.settings.ocr_result_destination!r} "
            f"cause={type(last_exc).__name__}: {last_exc}"
        ) from last_exc

    @staticmethod
    def _serialize(message: OcrResultMessage) -> str:
        """Pydantic model_dump → JSON. datetime ISO 변환. schema_version 제거."""
        data: dict[str, Any] = message.model_dump(mode="json")
        data.pop("schema_version", None)
        return json.dumps(data, ensure_ascii=False)

    def close(self) -> None:
        self._drop_connection()


def make_failed_result(
    floor_plan_id: int,
    error_code: str,
    error_message: str,
) -> OcrResultMessage:
    """편의 헬퍼 — FAILED 결과 생성."""
    return OcrResultMessage(
        floor_plan_id=floor_plan_id,
        status="FAILED",
        error_code=error_code,
        error_message=error_message[:500],  # BE log 폭주 방지
        computed_at=datetime.now(timezone.utc),
    )


def make_success_result(
    floor_plan_id: int,
    polygon_json: dict | None = None,
    display_overlay_s3_key: str | None = None,
    zone_index_s3_key: str | None = None,
    zone_index_map_s3_key: str | None = None,
    zone_index_map: dict[str, str] | None = None,
    mongo_doc_id: str | None = None,
) -> OcrResultMessage:
    """편의 헬퍼 — SUCCESS 결과 생성.

    5-12 부터 polygon_json 을 메시지에 직접 담음. 향후 BE 측 polygon 저장 API
    결정 시 mongo_doc_id 로 전환 가능 (호환성 유지).

    Args:
        floor_plan_id: BE 식별자
        polygon_json: M4 pipeline 결과 dict (5-12 기본 path)
        mongo_doc_id: 5-10 호환 — BE polygon 저장 API 결정 시 사용 (현재 unused)
    """
    return OcrResultMessage(
        floor_plan_id=floor_plan_id,
        status="SUCCESS",
        polygon_json=polygon_json,
        display_overlay_s3_key=display_overlay_s3_key,
        zone_index_s3_key=zone_index_s3_key,
        zone_index_map_s3_key=zone_index_map_s3_key,
        zone_index_map=zone_index_map,
        mongo_doc_id=mongo_doc_id,
        computed_at=datetime.now(timezone.utc),
    )
