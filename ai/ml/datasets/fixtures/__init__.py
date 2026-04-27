"""Mock CSI 세션 fixture (Task 2-5).

DoD:
  - 4 시나리오 fixture 1건씩 (empty / breathing / motion / env_noise)
  - 재현성: 동일 seed → 동일 출력 (테스트로 보장)

용도:
  - 모델 단위·통합 테스트 입력 (M1·M2·M3 학습 fixture 후보)
  - mock_generator의 회귀 감지 (실수로 분포 깨지면 fixture 비교에서 잡힘)

JSON 스키마 (각 파일 상위):
  {
    "scenario": "empty"|"breathing"|"motion"|"env_noise",
    "seed": 42,
    "n_frames": 100,
    "sample_rate_hz": 20.0,
    "subcarrier_count": 64,
    "start_timestamp_ms": 1700000000000,
    "frames": [<CSIFrame.model_dump()>, ...]
  }

재생성:
  uv run python -m ml.datasets.fixtures.generate
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ml.datasets.mock_generator import VALID_SCENARIOS, ScenarioType
from ml.datasets.schema_input import CSIFrame

FIXTURES_DIR = Path(__file__).parent

# fixture 생성 시 사용한 표준 파라미터 (재현성 정합)
FIXTURE_SEED = 42
FIXTURE_N_FRAMES = 100  # 5s @ 20Hz
FIXTURE_SAMPLE_RATE_HZ = 20.0
FIXTURE_SUBCARRIER_COUNT = 64
FIXTURE_START_TIMESTAMP_MS = 1_700_000_000_000


def fixture_path(scenario: ScenarioType) -> Path:
    return FIXTURES_DIR / f"{scenario}.json"


def load(scenario: ScenarioType) -> dict[str, Any]:
    """fixture JSON을 dict로 로드 (재검증 X — raw 보존)."""
    if scenario not in VALID_SCENARIOS:
        raise ValueError(f"scenario '{scenario}' invalid. {VALID_SCENARIOS}")
    path = fixture_path(scenario)
    if not path.exists():
        raise FileNotFoundError(
            f"fixture not found: {path}. "
            "Run `uv run python -m ml.datasets.fixtures.generate` to (re)generate."
        )
    return json.loads(path.read_text(encoding="utf-8"))


def load_frames(scenario: ScenarioType) -> list[CSIFrame]:
    """fixture 로드 후 CSIFrame 리스트로 검증·변환."""
    data = load(scenario)
    return [CSIFrame.model_validate(f) for f in data["frames"]]


__all__ = [
    "FIXTURE_SEED",
    "FIXTURE_N_FRAMES",
    "FIXTURE_SAMPLE_RATE_HZ",
    "FIXTURE_SUBCARRIER_COUNT",
    "FIXTURE_START_TIMESTAMP_MS",
    "FIXTURES_DIR",
    "fixture_path",
    "load",
    "load_frames",
]
