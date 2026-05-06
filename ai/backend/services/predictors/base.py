"""Predictor Protocol — 4-2 mock → real swap 시 인터페이스 보존."""

from typing import Protocol, runtime_checkable

from ml.datasets.schema_input import InferenceRequest
from ml.datasets.schema_output import (
    BreathingResult,
    LocationResult,
    OccupancyResult,
)


@runtime_checkable
class OccupancyPredictor(Protocol):
    async def predict(self, req: InferenceRequest) -> OccupancyResult: ...


@runtime_checkable
class BreathPredictor(Protocol):
    async def predict(self, req: InferenceRequest) -> BreathingResult: ...


@runtime_checkable
class LocationPredictor(Protocol):
    async def predict(self, req: InferenceRequest) -> LocationResult: ...
