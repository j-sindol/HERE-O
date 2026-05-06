"""M2 서빙 엔드포인트 테스트.

실행 방법:
    cd ai
    pytest serve/tests/test_m2_serve.py -v
"""

from __future__ import annotations

import math

import numpy as np
import pytest
from fastapi.testclient import TestClient

from serve.m2_serve import app

client = TestClient(app)

_SUBCARRIER_COUNT = 64
_N_FRAMES = 300


def _make_frame(i: int) -> dict:
    """재현 가능한 mock CSIFrame dict 생성."""
    rng = np.random.default_rng(i)
    return {
        "schema_version": "1.0.0",
        "building_id": "B001",
        "household_id": "H001",
        "node_id": 1,
        "link_id": "L001",
        "timestamp_ms": 1_000_000 + i * 100,
        "sequence_number": i,
        "subcarrier_count": _SUBCARRIER_COUNT,
        "amplitude": rng.uniform(0.5, 1.5, _SUBCARRIER_COUNT).tolist(),
        "phase": rng.uniform(-math.pi, math.pi, _SUBCARRIER_COUNT).tolist(),
        "channel": 6,
        "rssi_dbm": -60,
        "antenna_index": 0,
        "bandwidth_mhz": 20,
    }


# ---------- /m2/health ----------

def test_health_status_ok():
    resp = client.get("/m2/health")
    assert resp.status_code == 200


def test_health_fields():
    data = client.get("/m2/health").json()
    assert data["status"] == "ok"
    assert "model" in data
    assert "device" in data


def test_health_device_is_cpu():
    data = client.get("/m2/health").json()
    assert data["device"] == "cpu"


# ---------- /m2/predict ----------

@pytest.fixture(scope="module")
def predict_response():
    frames = [_make_frame(i) for i in range(_N_FRAMES)]
    return client.post("/m2/predict", json={"frames": frames})


def test_predict_status_ok(predict_response):
    assert predict_response.status_code == 200


def test_predict_breathing_detected_is_bool(predict_response):
    data = predict_response.json()
    assert isinstance(data["breathing_detected"], bool)


def test_predict_confidence_in_range(predict_response):
    data = predict_response.json()
    assert 0.0 <= data["confidence"] <= 1.0


def test_predict_required_fields_present(predict_response):
    data = predict_response.json()
    for field in ("request_id", "building_id", "household_id", "timestamp_ms",
                  "model_version", "inference_latency_ms"):
        assert field in data, f"필드 누락: {field}"


def test_predict_latency_non_negative(predict_response):
    data = predict_response.json()
    assert data["inference_latency_ms"] >= 0.0


def test_predict_building_household_propagated(predict_response):
    data = predict_response.json()
    assert data["building_id"] == "B001"
    assert data["household_id"] == "H001"


def test_predict_optional_bpm_type(predict_response):
    data = predict_response.json()
    bpm = data.get("estimated_bpm")
    if bpm is not None:
        assert isinstance(bpm, (int, float))
        assert bpm >= 0.0


def test_predict_optional_spectral_peak_type(predict_response):
    data = predict_response.json()
    hz = data.get("spectral_peak_hz")
    if hz is not None:
        assert isinstance(hz, (int, float))
        assert hz >= 0.0


# ---------- 입력 유효성 ----------

def test_predict_too_few_frames_returns_422():
    frames = [_make_frame(i) for i in range(10)]
    resp = client.post("/m2/predict", json={"frames": frames})
    assert resp.status_code == 422


def test_predict_too_many_frames_returns_422():
    frames = [_make_frame(i) for i in range(301)]
    resp = client.post("/m2/predict", json={"frames": frames})
    assert resp.status_code == 422


def test_predict_empty_body_returns_422():
    resp = client.post("/m2/predict", json={})
    assert resp.status_code == 422
