"""Exception handler — InferenceException 직렬화 + 일반 예외 route-wrap."""

from backend.deps import get_occupancy_predictor
from backend.errors import InferenceException
from backend.main import app
from ml.datasets.schema_input import InferenceRequest
from ml.datasets.schema_output import InferenceError


class _RaiseInferenceExceptionPredictor:
    async def predict(self, req: InferenceRequest):
        raise InferenceException(
            InferenceError(
                request_id=req.request_id,
                timestamp_ms=req.window_end_ms,
                error_code="INSUFFICIENT_FRAMES",
                error_message="forced for test",
            )
        )


class _RaiseGenericPredictor:
    async def predict(self, req: InferenceRequest):
        raise RuntimeError("boom")


def test_inference_exception_returns_500_with_inference_error_body(
    client, inference_request_payload
):
    app.dependency_overrides[get_occupancy_predictor] = _RaiseInferenceExceptionPredictor
    res = client.post("/api/v1/predict/occupancy", json=inference_request_payload)
    assert res.status_code == 500
    body = res.json()
    assert body["error_code"] == "INSUFFICIENT_FRAMES"
    assert body["error_message"] == "forced for test"
    assert body["request_id"] == inference_request_payload["request_id"]
    assert body["timestamp_ms"] == inference_request_payload["window_end_ms"]


def test_generic_exception_route_wrapped_to_inference_error(
    client, inference_request_payload
):
    app.dependency_overrides[get_occupancy_predictor] = _RaiseGenericPredictor
    res = client.post("/api/v1/predict/occupancy", json=inference_request_payload)
    assert res.status_code == 500
    body = res.json()
    assert body["error_code"] == "MODEL_INFERENCE_FAILED"
    assert "boom" in body["error_message"]
    assert body["request_id"] == inference_request_payload["request_id"]
    assert body["timestamp_ms"] == inference_request_payload["window_end_ms"]
