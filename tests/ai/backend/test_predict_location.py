"""POST /api/v1/predict/location — `evidence` 필드 부재 검증 포함."""

import pytest

from backend.services.predictors.mock_location import MockLocationPredictor
from ml.datasets.schema_input import InferenceRequest
from ml.datasets.schema_output import LocationResult


def test_location_200(client, inference_request_payload):
    res = client.post("/api/v1/predict/location", json=inference_request_payload)
    assert res.status_code == 200
    body = res.json()
    LocationResult.model_validate(body)
    assert body["predicted_room_id"] in body["room_probabilities"]
    assert body["granularity_level"] == "room"
    assert body["timestamp_ms"] == inference_request_payload["window_end_ms"]
    # LocationResult는 extra="forbid" + evidence 필드 X — 응답에 없어야 함
    assert "evidence" not in body


def test_location_invalid_mode_returns_422(client, inference_request_payload):
    payload = {**inference_request_payload, "mode": "invalid_mode"}
    res = client.post("/api/v1/predict/location", json=payload)
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_mock_location_deterministic(inference_request_payload):
    req = InferenceRequest.model_validate(inference_request_payload)
    a = await MockLocationPredictor().predict(req)
    b = await MockLocationPredictor().predict(req)
    assert a.predicted_room_id == b.predicted_room_id
    assert a.room_probabilities == b.room_probabilities
    assert a.confidence == b.confidence
    assert a.timestamp_ms == b.timestamp_ms == req.window_end_ms
