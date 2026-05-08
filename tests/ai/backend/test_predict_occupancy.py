"""POST /api/v1/predict/occupancy — 라우터 + mock predictor 통합."""

import pytest

from backend.services.predictors.mock_occupancy import MockOccupancyPredictor
from ml.datasets.schema_input import InferenceRequest
from ml.datasets.schema_output import OccupancyResult


def test_occupancy_200(client, inference_request_payload):
    res = client.post("/api/v1/predict/occupancy", json=inference_request_payload)
    assert res.status_code == 200
    body = res.json()
    OccupancyResult.model_validate(body)  # schema 정합
    assert body["request_id"] == inference_request_payload["request_id"]
    assert body["building_id"] == inference_request_payload["building_id"]
    assert body["household_id"] == inference_request_payload["household_id"]
    assert body["timestamp_ms"] == inference_request_payload["window_end_ms"]
    assert body["model_version"] == "mock-0.1.0"
    assert body["evidence"]["source"] == "mock"


def test_occupancy_invalid_frames_empty_returns_422(client, inference_request_payload):
    payload = {**inference_request_payload, "frames": []}
    res = client.post("/api/v1/predict/occupancy", json=payload)
    assert res.status_code == 422


def test_occupancy_invalid_mode_returns_422(client, inference_request_payload):
    payload = {**inference_request_payload, "mode": "invalid_mode"}
    res = client.post("/api/v1/predict/occupancy", json=payload)
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_mock_occupancy_deterministic_across_instances(inference_request_payload):
    """다른 predictor instance에서 동일 request_id → 동일 결과 (latency 제외)."""
    req = InferenceRequest.model_validate(inference_request_payload)
    a = await MockOccupancyPredictor().predict(req)
    b = await MockOccupancyPredictor().predict(req)
    assert a.verdict == b.verdict
    assert a.confidence == b.confidence
    assert a.evidence["deterministic_seed_int"] == b.evidence["deterministic_seed_int"]
    assert a.timestamp_ms == b.timestamp_ms == req.window_end_ms
    # latency는 결정성 제외 — 비교 X
