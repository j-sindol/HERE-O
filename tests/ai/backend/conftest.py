"""TestClient + lru_cache / dependency_overrides 정리 autouse fixture.

각 테스트는 깨끗한 predictor singleton + override 상태에서 시작·종료해야 함.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.deps import (
    get_breath_predictor,
    get_location_predictor,
    get_occupancy_predictor,
)
from backend.main import app

_FIXTURES_DIR = Path(__file__).parent / "fixtures"


def _load_json(name: str) -> dict:
    with (_FIXTURES_DIR / name).open(encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(autouse=True)
def _clear_fastapi_state():
    get_occupancy_predictor.cache_clear()
    get_breath_predictor.cache_clear()
    get_location_predictor.cache_clear()
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()
    get_occupancy_predictor.cache_clear()
    get_breath_predictor.cache_clear()
    get_location_predictor.cache_clear()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def inference_request_payload() -> dict:
    return _load_json("inference_request_sample.json")


@pytest.fixture
def floorplan_payload() -> dict:
    return _load_json("floorplan_process_sample.json")
