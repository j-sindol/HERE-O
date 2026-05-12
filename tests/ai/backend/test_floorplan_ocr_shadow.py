"""FastAPI shadow endpoints for the current OCR MQ contract."""

from backend.api.v1 import floorplan as floorplan_api
from backend.services.ocr_shadow_publisher import (
    OcrShadowPublishError,
    OcrShadowPublishResult,
)


def _ocr_request_payload() -> dict:
    return {
        "floor_plan_id": 42,
        "building_id": 7,
        "category": "FLOOR",
        "s3_image_key": "floor_plans/42/plan.png",
        "s3_image_url": (
            "https://example.s3.ap-northeast-2.amazonaws.com/"
            "floor_plans/42/plan.png"
        ),
        "requested_at": "2026-05-06T12:34:56+00:00",
    }


def test_floorplan_ocr_request_accepts_mq_snake_case(client):
    res = client.post("/api/v1/floorplan/ocr/request", json=_ocr_request_payload())
    assert res.status_code == 202

    body = res.json()
    assert body["accepted"] is True
    assert body["floor_plan_id"] == 42
    assert body["building_id"] == 7
    assert body["request_id"] == "42"
    assert body["transport"] == "fastapi_shadow"
    assert body["mq_request_routing_key"] == "ocr.request"
    assert body["mq_result_routing_key"] == "ocr.result"
    assert body["published"] is False
    assert body["routed"] is None
    assert body["publisher"] == "disabled"
    assert "no production OCR enqueue" in body["note"]


def test_floorplan_ocr_request_accepts_be_camel_case(client):
    payload = {
        "floorPlanId": 42,
        "buildingId": 7,
        "category": "HOME",
        "s3ImageKey": "floor_plans/42/plan.png",
        "s3ImageUrl": "https://example.test/floor_plans/42/plan.png",
        "requestedAt": "2026-05-06T12:34:56+00:00",
    }

    res = client.post("/api/v1/floorplan/ocr/request", json=payload)
    assert res.status_code == 202
    assert res.json()["floor_plan_id"] == 42


def test_floorplan_ocr_request_publishes_when_shadow_enabled(
    client,
    monkeypatch,
):
    captured = {}

    def fake_publish(payload):
        captured["payload"] = payload
        return OcrShadowPublishResult(
            published=True,
            routed=True,
            publisher="rabbitmq_management",
        )

    monkeypatch.setattr(floorplan_api, "publish_ocr_request_shadow", fake_publish)

    res = client.post("/api/v1/floorplan/ocr/request", json=_ocr_request_payload())
    assert res.status_code == 202

    body = res.json()
    assert body["published"] is True
    assert body["routed"] is True
    assert body["publisher"] == "rabbitmq_management"
    assert captured["payload"] == {
        "floor_plan_id": 42,
        "building_id": 7,
        "category": "FLOOR",
        "s3_image_key": "floor_plans/42/plan.png",
        "s3_image_url": _ocr_request_payload()["s3_image_url"],
        "requested_at": "2026-05-06T12:34:56+00:00",
    }


def test_floorplan_ocr_request_publish_failure_returns_502(
    client,
    monkeypatch,
):
    def fake_publish(_payload):
        raise OcrShadowPublishError("simulated RabbitMQ failure")

    monkeypatch.setattr(floorplan_api, "publish_ocr_request_shadow", fake_publish)

    res = client.post("/api/v1/floorplan/ocr/request", json=_ocr_request_payload())
    assert res.status_code == 502
    assert res.json()["detail"]["error_code"] == "OCR_MQ_SHADOW_PUBLISH_FAILED"


def test_floorplan_ocr_request_missing_required_returns_422(client):
    payload = _ocr_request_payload()
    payload.pop("s3_image_key")
    res = client.post("/api/v1/floorplan/ocr/request", json=payload)
    assert res.status_code == 422


def test_floorplan_ocr_request_missing_category_returns_422(client):
    payload = _ocr_request_payload()
    payload.pop("category")
    res = client.post("/api/v1/floorplan/ocr/request", json=payload)
    assert res.status_code == 422


def test_floorplan_ocr_request_invalid_category_returns_422(client):
    payload = _ocr_request_payload() | {"category": "OFFICE"}
    res = client.post("/api/v1/floorplan/ocr/request", json=payload)
    assert res.status_code == 422


def test_floorplan_ocr_result_validate_success_with_polygon_json(client):
    payload = {
        "floor_plan_id": 42,
        "status": "SUCCESS",
        "polygon_json": {
            "schemaVersion": "floorplan_polygon_v2",
            "width": 100,
            "height": 80,
            "zones": [],
            "rawPreview": {},
        },
        "computed_at": "2026-05-06T12:35:10+00:00",
    }

    res = client.post("/api/v1/floorplan/ocr/result/validate", json=payload)
    assert res.status_code == 200

    body = res.json()
    assert body["valid"] is True
    assert body["floor_plan_id"] == 42
    assert body["status"] == "SUCCESS"
    assert body["has_polygon_json"] is True
    assert body["has_mongo_doc_id"] is False
    assert body["contract"] == "OcrResultMessage"
    assert "no BE MongoDB write" in body["note"]


def test_floorplan_ocr_result_validate_accepts_camel_case(client):
    payload = {
        "floorPlanId": 42,
        "status": "FAILED",
        "errorCode": "MODEL_INFERENCE_FAILED",
        "errorMessage": "GPU OOM",
        "computedAt": "2026-05-06T12:35:10+00:00",
    }

    res = client.post("/api/v1/floorplan/ocr/result/validate", json=payload)
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "FAILED"
    assert body["error_code"] == "MODEL_INFERENCE_FAILED"
    assert body["has_polygon_json"] is False


def test_floorplan_ocr_result_success_without_payload_returns_422(client):
    payload = {
        "floor_plan_id": 42,
        "status": "SUCCESS",
        "computed_at": "2026-05-06T12:35:10+00:00",
    }

    res = client.post("/api/v1/floorplan/ocr/result/validate", json=payload)
    assert res.status_code == 422


def test_floorplan_ocr_result_failed_without_error_code_returns_422(client):
    payload = {
        "floor_plan_id": 42,
        "status": "FAILED",
        "computed_at": "2026-05-06T12:35:10+00:00",
    }

    res = client.post("/api/v1/floorplan/ocr/result/validate", json=payload)
    assert res.status_code == 422
