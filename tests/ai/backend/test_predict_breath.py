"""POST /api/v1/predict/breath."""

import pytest

from backend.services.predictors.mock_breath import MockBreathPredictor
from ml.datasets.schema_input import InferenceRequest
from ml.datasets.schema_output import BreathingResult


def test_breath_200(client, inference_request_payload):
    res = client.post("/api/v1/predict/breath", json=inference_request_payload)
    assert res.status_code == 200
    body = res.json()
    BreathingResult.model_validate(body)
    assert body["timestamp_ms"] == inference_request_payload["window_end_ms"]
    assert body["model_version"] == "mock-0.1.0"
    assert body["breathing_detected"] is True
    assert 0.0 < body["estimated_bpm"] <= 60.0


def test_breath_invalid_frames_empty_returns_422(client, inference_request_payload):
    payload = {**inference_request_payload, "frames": []}
    res = client.post("/api/v1/predict/breath", json=payload)
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_mock_breath_deterministic_across_instances(inference_request_payload):
    req = InferenceRequest.model_validate(inference_request_payload)
    a = await MockBreathPredictor().predict(req)
    b = await MockBreathPredictor().predict(req)
    assert a.estimated_bpm == b.estimated_bpm
    assert a.spectral_peak_hz == b.spectral_peak_hz
    assert a.confidence == b.confidence
    assert a.timestamp_ms == b.timestamp_ms == req.window_end_ms
