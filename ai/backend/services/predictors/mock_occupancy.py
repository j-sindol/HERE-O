"""Mock M1 재실 predictor — deterministic by request_id."""

import asyncio
import time

from ml.datasets.schema_input import InferenceRequest
from ml.datasets.schema_output import OccupancyResult

from ._seed import deterministic_int, seeded_rng

_VERDICT_CHOICES = ("present", "absent", "unknown")
_MODEL_VERSION = "mock-0.1.0"


class MockOccupancyPredictor:
    """OccupancyPredictor Protocol 구현 (mock).

    같은 request_id → 같은 verdict/confidence (sha256 기반).
    sleep 시간은 결정적 분포(rng.uniform), 실제 latency는 실측이라 비결정.
    """

    async def predict(self, req: InferenceRequest) -> OccupancyResult:
        rng = seeded_rng(req.request_id)
        sleep_sec = rng.uniform(0.005, 0.030)

        t0 = time.perf_counter()
        await asyncio.sleep(sleep_sec)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        verdict = rng.choice(_VERDICT_CHOICES)
        confidence = rng.uniform(0.5, 0.95)

        return OccupancyResult(
            request_id=req.request_id,
            building_id=req.building_id,
            household_id=req.household_id,
            timestamp_ms=req.window_end_ms,
            verdict=verdict,
            confidence=confidence,
            motion_state="still",
            motion_confidence=confidence,
            estimated_count_bucket="unknown",
            model_version=_MODEL_VERSION,
            inference_latency_ms=elapsed_ms,
            evidence={
                "source": "mock",
                "deterministic_seed_int": deterministic_int(req.request_id),
            },
        )
