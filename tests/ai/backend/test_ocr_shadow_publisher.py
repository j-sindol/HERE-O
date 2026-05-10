"""RabbitMQ management publisher for OCR shadow smoke."""

import json
from urllib.error import HTTPError, URLError

import pytest

from backend.services import ocr_shadow_publisher as publisher
from backend.services.ocr_shadow_publisher import (
    OcrShadowPublishError,
    OcrShadowPublishSettings,
    publish_ocr_request_shadow,
)


def _settings(enabled: bool = True) -> OcrShadowPublishSettings:
    return OcrShadowPublishSettings(
        enabled=enabled,
        management_url="http://rabbitmq.local:15672",
        user="hereo",
        password="hereo",
        vhost="/",
        exchange="hereo.direct",
        request_routing_key="ocr.request",
        timeout_sec=1,
    )


def test_publish_disabled_returns_without_network():
    result = publish_ocr_request_shadow({"floor_plan_id": 1}, settings=_settings(False))
    assert result.published is False
    assert result.routed is None
    assert result.publisher == "disabled"


def test_publish_to_management_api_posts_expected_payload(monkeypatch):
    captured = {}

    class _Response:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        @staticmethod
        def read():
            return b'{"routed": true}'

    def fake_urlopen(req, timeout):
        captured["url"] = req.full_url
        captured["headers"] = dict(req.header_items())
        captured["body"] = json.loads(req.data.decode("utf-8"))
        captured["timeout"] = timeout
        return _Response()

    monkeypatch.setattr(publisher, "urlopen", fake_urlopen)

    result = publish_ocr_request_shadow(
        {"floor_plan_id": 42},
        settings=_settings(True),
    )

    assert result.published is True
    assert result.routed is True
    assert result.publisher == "rabbitmq_management"
    assert captured["url"] == (
        "http://rabbitmq.local:15672/api/exchanges/%2F/hereo.direct/publish"
    )
    assert captured["headers"]["Content-type"] == "application/json"
    assert captured["body"]["routing_key"] == "ocr.request"
    assert captured["body"]["payload"] == '{"floor_plan_id": 42}'
    assert captured["body"]["payload_encoding"] == "string"
    assert captured["timeout"] == 1


def test_publish_http_error_raises(monkeypatch):
    def fake_urlopen(_req, *, timeout):
        assert timeout == 1
        raise HTTPError(
            url="http://rabbitmq.local",
            code=404,
            msg="missing",
            hdrs=None,
            fp=None,
        )

    monkeypatch.setattr(publisher, "urlopen", fake_urlopen)

    with pytest.raises(OcrShadowPublishError, match="status=404"):
        publish_ocr_request_shadow({"floor_plan_id": 42}, settings=_settings(True))


def test_publish_url_error_raises(monkeypatch):
    def fake_urlopen(_req, *, timeout):
        assert timeout == 1
        raise URLError("connection refused")

    monkeypatch.setattr(publisher, "urlopen", fake_urlopen)

    with pytest.raises(OcrShadowPublishError, match="connection refused"):
        publish_ocr_request_shadow({"floor_plan_id": 42}, settings=_settings(True))
