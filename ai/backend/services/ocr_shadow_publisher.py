"""Flagged RabbitMQ publisher for FastAPI OCR shadow smoke.

This uses the RabbitMQ management HTTP API so the FastAPI app can verify the
current BE -> MQ -> GPU message contract locally without adding an AMQP client
dependency to the serving runtime.
"""

from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


ENV_ENABLED = "HEREO_OCR_MQ_SHADOW_ENABLED"
ENV_MANAGEMENT_URL = "HEREO_RABBITMQ_MANAGEMENT_URL"
ENV_USER = "HEREO_RABBITMQ_USER"
ENV_PASSWORD = "HEREO_RABBITMQ_PASSWORD"
ENV_VHOST = "HEREO_RABBITMQ_VHOST"
ENV_EXCHANGE = "HEREO_OCR_MQ_EXCHANGE"
ENV_REQUEST_ROUTING_KEY = "HEREO_OCR_REQUEST_ROUTING_KEY"
ENV_TIMEOUT_SEC = "HEREO_OCR_MQ_TIMEOUT_SEC"


class OcrShadowPublishError(Exception):
    """Raised when an enabled shadow publish cannot reach RabbitMQ."""


@dataclass(frozen=True)
class OcrShadowPublishSettings:
    enabled: bool
    management_url: str
    user: str
    password: str
    vhost: str
    exchange: str
    request_routing_key: str
    timeout_sec: float


@dataclass(frozen=True)
class OcrShadowPublishResult:
    published: bool
    routed: bool | None
    publisher: str


def get_ocr_shadow_publish_settings() -> OcrShadowPublishSettings:
    """Load RabbitMQ shadow publish settings from environment."""
    return OcrShadowPublishSettings(
        enabled=_env_bool(ENV_ENABLED, default=False),
        management_url=os.environ.get(
            ENV_MANAGEMENT_URL,
            "http://localhost:15672",
        ).rstrip("/"),
        user=os.environ.get(ENV_USER) or os.environ.get("RABBITMQ_USER") or "hereo",
        password=(
            os.environ.get(ENV_PASSWORD)
            or os.environ.get("RABBITMQ_PASSWORD")
            or "hereo"
        ),
        vhost=os.environ.get(ENV_VHOST) or os.environ.get("RABBITMQ_VHOST") or "/",
        exchange=os.environ.get(ENV_EXCHANGE, "hereo.direct"),
        request_routing_key=os.environ.get(ENV_REQUEST_ROUTING_KEY, "ocr.request"),
        timeout_sec=float(os.environ.get(ENV_TIMEOUT_SEC, "3")),
    )


def publish_ocr_request_shadow(
    payload: dict[str, Any],
    *,
    settings: OcrShadowPublishSettings | None = None,
) -> OcrShadowPublishResult:
    """Publish an OCR request payload to RabbitMQ only when the flag is enabled."""
    settings = settings or get_ocr_shadow_publish_settings()
    if not settings.enabled:
        return OcrShadowPublishResult(
            published=False,
            routed=None,
            publisher="disabled",
        )

    routed = _publish_to_management_api(payload, settings)
    return OcrShadowPublishResult(
        published=True,
        routed=routed,
        publisher="rabbitmq_management",
    )


def _publish_to_management_api(
    payload: dict[str, Any],
    settings: OcrShadowPublishSettings,
) -> bool:
    url = (
        f"{settings.management_url}/api/exchanges/"
        f"{_quote_segment(settings.vhost)}/{_quote_segment(settings.exchange)}"
        "/publish"
    )
    body = {
        "properties": {
            "content_type": "application/json",
            "delivery_mode": 2,
        },
        "routing_key": settings.request_routing_key,
        "payload": json.dumps(payload, ensure_ascii=False),
        "payload_encoding": "string",
    }
    raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = Request(
        url,
        data=raw,
        method="POST",
        headers={
            "Authorization": _basic_auth(settings.user, settings.password),
            "Content-Type": "application/json",
        },
    )
    try:
        with urlopen(req, timeout=settings.timeout_sec) as res:
            response_body = res.read().decode("utf-8")
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise OcrShadowPublishError(
            f"RabbitMQ management publish failed: status={exc.code} body={detail}"
        ) from exc
    except URLError as exc:
        raise OcrShadowPublishError(
            f"RabbitMQ management publish failed: {exc.reason}"
        ) from exc
    except OSError as exc:
        raise OcrShadowPublishError(
            f"RabbitMQ management publish failed: {exc}"
        ) from exc

    try:
        data = json.loads(response_body)
    except json.JSONDecodeError as exc:
        raise OcrShadowPublishError(
            f"RabbitMQ management publish returned non-JSON: {response_body!r}"
        ) from exc
    return bool(data.get("routed"))


def _quote_segment(value: str) -> str:
    return quote(value, safe="")


def _basic_auth(user: str, password: str) -> str:
    token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
    return f"Basic {token}"


def _env_bool(name: str, *, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}
