"""FastAPI Dependency providers — predictor singleton factory.

4-2 phase switcher 도입 시 본 모듈의 함수 본문만 교체 → 라우터·테스트 무변경.
"""

from functools import lru_cache

from .services.predictors.base import (
    BreathPredictor,
    LocationPredictor,
    OccupancyPredictor,
)
from .services.predictors.mock_breath import MockBreathPredictor
from .services.predictors.mock_location import MockLocationPredictor
from .services.predictors.mock_occupancy import MockOccupancyPredictor


@lru_cache(maxsize=1)
def get_occupancy_predictor() -> OccupancyPredictor:
    return MockOccupancyPredictor()


@lru_cache(maxsize=1)
def get_breath_predictor() -> BreathPredictor:
    return MockBreathPredictor()


@lru_cache(maxsize=1)
def get_location_predictor() -> LocationPredictor:
    return MockLocationPredictor()
