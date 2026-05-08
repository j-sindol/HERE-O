"""Predict 엔드포인트 3종 — M1 occupancy / M2 breath / M3 location.

route-level wrap: predictor에서 발생한 generic exception을 `InferenceException`으로
감싸 도메인 에러 응답 contract 보존 (request context 유지).
"""

from fastapi import APIRouter, Depends

from ml.datasets.schema_input import InferenceRequest
from ml.datasets.schema_output import (
    BreathingResult,
    InferenceError,
    LocationResult,
    OccupancyResult,
)

from ...deps import (
    get_breath_predictor,
    get_location_predictor,
    get_occupancy_predictor,
)
from ...errors import InferenceException
from ...services.predictors.base import (
    BreathPredictor,
    LocationPredictor,
    OccupancyPredictor,
)

router = APIRouter(prefix="/api/v1/predict", tags=["predict"])


def _wrap_unexpected(req: InferenceRequest, exc: Exception) -> InferenceException:
    return InferenceException(
        InferenceError(
            request_id=req.request_id,
            timestamp_ms=req.window_end_ms,
            error_code="MODEL_INFERENCE_FAILED",
            error_message=str(exc),
        )
    )


@router.post("/occupancy", response_model=OccupancyResult)
async def predict_occupancy(
    req: InferenceRequest,
    predictor: OccupancyPredictor = Depends(get_occupancy_predictor),
) -> OccupancyResult:
    try:
        return await predictor.predict(req)
    except InferenceException:
        raise
    except Exception as exc:  # noqa: BLE001 — domain wrap
        raise _wrap_unexpected(req, exc) from exc


@router.post("/breath", response_model=BreathingResult)
async def predict_breath(
    req: InferenceRequest,
    predictor: BreathPredictor = Depends(get_breath_predictor),
) -> BreathingResult:
    try:
        return await predictor.predict(req)
    except InferenceException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise _wrap_unexpected(req, exc) from exc


@router.post("/location", response_model=LocationResult)
async def predict_location(
    req: InferenceRequest,
    predictor: LocationPredictor = Depends(get_location_predictor),
) -> LocationResult:
    try:
        return await predictor.predict(req)
    except InferenceException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise _wrap_unexpected(req, exc) from exc
