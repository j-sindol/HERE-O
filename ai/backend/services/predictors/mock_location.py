"""Mock M3 위치 predictor — deterministic by request_id.

`LocationResult`는 `evidence` 필드 미존재 (DTO `extra="forbid"`) → 추가 X.
"""

import asyncio
import time

from ml.datasets.schema_input import InferenceRequest
from ml.datasets.schema_output import LocationResult

from ._seed import seeded_rng

_MODEL_VERSION = "mock-0.1.0"


class MockLocationPredictor:
    """LocationPredictor Protocol 구현 (mock). granularity_level="room"."""

    async def predict(self, req: InferenceRequest) -> LocationResult:
        rng = seeded_rng(req.request_id)
        sleep_sec = rng.uniform(0.005, 0.030)

        t0 = time.perf_counter()
        await asyncio.sleep(sleep_sec)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        return LocationResult(
            request_id=req.request_id,
            building_id=req.building_id,
            household_id=req.household_id,
            timestamp_ms=req.window_end_ms,
            predicted_room_id="room_1",
            confidence=0.6,
            room_probabilities={"room_1": 0.6, "room_2": 0.3, "room_3": 0.1},
            granularity_level="room",
            model_version=_MODEL_VERSION,
            inference_latency_ms=elapsed_ms,
        )
