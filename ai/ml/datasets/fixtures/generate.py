"""Mock 시나리오 fixture (재)생성 스크립트.

매 호출 시 표준 파라미터(FIXTURE_SEED 등)로 4 JSON을 덮어쓴다. 재실행 시 동일 출력.

usage:
  cd ai && uv run python -m ml.datasets.fixtures.generate
"""

from __future__ import annotations

import json

from ml.datasets.fixtures import (
    FIXTURE_N_FRAMES,
    FIXTURE_SAMPLE_RATE_HZ,
    FIXTURE_SEED,
    FIXTURE_START_TIMESTAMP_MS,
    FIXTURE_SUBCARRIER_COUNT,
    fixture_path,
)
from ml.datasets.mock_generator import VALID_SCENARIOS, MockCSIGenerator


def regenerate_all() -> dict[str, int]:
    """4 시나리오 fixture를 모두 재생성. 각 파일의 파일 사이즈 반환."""
    sizes: dict[str, int] = {}
    for scenario in VALID_SCENARIOS:
        gen = MockCSIGenerator(
            subcarrier_count=FIXTURE_SUBCARRIER_COUNT,
            sample_rate_hz=FIXTURE_SAMPLE_RATE_HZ,
            seed=FIXTURE_SEED,
        )
        frames = gen.generate(
            scenario,
            n_frames=FIXTURE_N_FRAMES,
            start_timestamp_ms=FIXTURE_START_TIMESTAMP_MS,
        )
        payload = {
            "scenario": scenario,
            "seed": FIXTURE_SEED,
            "n_frames": FIXTURE_N_FRAMES,
            "sample_rate_hz": FIXTURE_SAMPLE_RATE_HZ,
            "subcarrier_count": FIXTURE_SUBCARRIER_COUNT,
            "start_timestamp_ms": FIXTURE_START_TIMESTAMP_MS,
            "frames": [f.model_dump(mode="json") for f in frames],
        }
        path = fixture_path(scenario)
        text = json.dumps(payload, ensure_ascii=False, indent=2)
        path.write_text(text, encoding="utf-8")
        sizes[scenario] = len(text)
    return sizes


def main() -> None:
    sizes = regenerate_all()
    print(f"Regenerated {len(sizes)} fixtures (seed={FIXTURE_SEED}, n_frames={FIXTURE_N_FRAMES}):")
    for scenario, size in sizes.items():
        path = fixture_path(scenario)
        print(f"  {scenario:10}  {size // 1024:4} KB  -> {path.name}")


if __name__ == "__main__":  # pragma: no cover
    main()
