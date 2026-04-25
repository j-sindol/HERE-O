"""M4 floorplan OCR 테스트 fixtures.

자체 conftest — 루트 conftest 미수정 정책. 샘플 디렉토리 자동 탐지.
"""
from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def samples_dir() -> Path:
    """ai/ml/models/m4_floorplan/samples 디렉토리."""
    here = Path(__file__).resolve()
    # tests/ai/ml/models/m4_floorplan/conftest.py → repo root까지 5 단계 up
    repo_root = here.parents[5]
    return repo_root / "ai" / "ml" / "models" / "m4_floorplan" / "samples"


@pytest.fixture(scope="session")
def sample_image(samples_dir: Path) -> Path:
    """첫 번째 샘플 도면 — 없으면 skip."""
    candidates = [
        *sorted(samples_dir.glob("*.png")),
        *sorted(samples_dir.glob("*.PNG")),
        *sorted(samples_dir.glob("*.jpg")),
    ]
    if not candidates:
        pytest.skip(f"샘플 도면 없음: {samples_dir}")
    return candidates[0]
