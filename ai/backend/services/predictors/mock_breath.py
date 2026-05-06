"""Mock M2 호흡 predictor — deterministic by request_id."""

import asyncio
import time

from ml.datasets.schema_input import InferenceRequest
from ml.datasets.schema_output import BreathingResult

from ._seed import deterministic_int, seeded_rng

_MODEL_VERSION = "mock-0.1.0"


class MockBreathPredictor:
    """BreathPredictor Protocol 구현 (mock).

    같은 request_id → 같은 응답. 정상 호흡 대역 (10~30 BPM, 0.1~0.5 Hz).
    """

    async def predict(self, req: InferenceRequest) -> BreathingResult:
        rng = seeded_rng(req.request_id)
        sleep_sec = rng.uniform(0.005, 0.030)

        t0 = time.perf_counter()
        await asyncio.sleep(sleep_sec)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        return BreathingResult(
            request_id=req.request_id,
            building_id=req.building_id,
            household_id=req.household_id,
            timestamp_ms=req.window_end_ms,
            breathing_detected=True,
            confidence=0.85,
            estimated_bpm=15.0,
            spectral_peak_hz=0.25,
            model_version=_MODEL_VERSION,
            inference_latency_ms=elapsed_ms,
            evidence={
                "source": "mock",
                "deterministic_seed_int": deterministic_int(req.request_id),
            },
        )
