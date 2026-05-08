"""FastAPI Dependency providers — predictor singleton via serving contract loader.

흐름:
    BundleSpec(model_name, registry_root) → ml.serve.model_loader.load_bundle
        ├─ artifact 존재 + real_loader 주입(4-2) → 실 predictor
        └─ artifact 부재 or real_loader 미주입 → mock predictor (fallback)

4-2 swap point:
    `_REAL_LOADER` 를 None 외 콜러블로 교체 → real bundle 로드.
    deps.py 외 layer 무변경.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Optional, Tuple

from ml.serve.model_loader import (
    BundleSpec,
    LoadResult,
    RealLoader,
    get_default_registry_root,
    load_bundle,
)

from .services.predictors.base import (
    BreathPredictor,
    LocationPredictor,
    OccupancyPredictor,
)
from .services.predictors.mock_breath import MockBreathPredictor
from .services.predictors.mock_location import MockLocationPredictor
from .services.predictors.mock_occupancy import MockOccupancyPredictor

# Registry 디렉토리명 (manifest.json 위치).
MODEL_NAME_OCCUPANCY = "m1_occupancy"
MODEL_NAME_BREATH = "m2_breath"
MODEL_NAME_LOCATION = "m3_location"

_MOCK_VERSION = "mock-0.1.0"

# model_name → mock predictor class.
_MOCK_PREDICTOR_CLS: dict[str, type] = {
    MODEL_NAME_OCCUPANCY: MockOccupancyPredictor,
    MODEL_NAME_BREATH: MockBreathPredictor,
    MODEL_NAME_LOCATION: MockLocationPredictor,
}

# 4-2 swap point: real bundle 로더 주입. 4-1 = None → 모든 호출이 mock fallback.
_REAL_LOADER: Optional[RealLoader] = None


def _mock_factory(spec: BundleSpec, _note: str) -> Tuple[object, str]:
    """`load_bundle` fallback_factory — model_name 별 mock predictor instance + 버전."""
    cls = _MOCK_PREDICTOR_CLS[spec.model_name]
    return cls(), _MOCK_VERSION


def _build_spec(model_name: str) -> BundleSpec:
    return BundleSpec(model_name=model_name, registry_root=get_default_registry_root())


def _load(model_name: str) -> LoadResult:
    return load_bundle(
        _build_spec(model_name),
        fallback_factory=_mock_factory,
        real_loader=_REAL_LOADER,
    )


@lru_cache(maxsize=1)
def get_occupancy_predictor() -> OccupancyPredictor:
    return _load(MODEL_NAME_OCCUPANCY).bundle


@lru_cache(maxsize=1)
def get_breath_predictor() -> BreathPredictor:
    return _load(MODEL_NAME_BREATH).bundle


@lru_cache(maxsize=1)
def get_location_predictor() -> LocationPredictor:
    return _load(MODEL_NAME_LOCATION).bundle
