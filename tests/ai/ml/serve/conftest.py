"""ai/ml/serve smoke 테스트 fixtures.

자체 conftest — 루트 conftest 미수정 정책.

모델 weight + sample 도면이 환경에 없으면 자동 skip.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from ml.serve.floorplan_converter import DEFAULT_SPA_WEIGHT, DEFAULT_STR_WEIGHT


# 사용자 SSAFY 환경 기준 sample 도면 경로
DEFAULT_SAMPLE_DIR = Path("C:/Users/SSAFY/Downloads/건축 도면 데이터/extracted/sample")
DEFAULT_SAMPLE_NAME = "APT_FP_STR_013947302.PNG"


@pytest.fixture(scope="session")
def str_model_path() -> Path:
    if not DEFAULT_STR_WEIGHT.exists():
        pytest.skip(f"STR weight not found: {DEFAULT_STR_WEIGHT}")
    return DEFAULT_STR_WEIGHT


@pytest.fixture(scope="session")
def spa_model_path() -> Path:
    if not DEFAULT_SPA_WEIGHT.exists():
        pytest.skip(f"SPA weight not found: {DEFAULT_SPA_WEIGHT}")
    return DEFAULT_SPA_WEIGHT


@pytest.fixture(scope="session")
def sample_image_path() -> Path:
    """대표 sample 도면 — APT_FP_STR_013947302.PNG (이전 프로토타입 검증된 도면)."""
    candidates = [
        DEFAULT_SAMPLE_DIR / DEFAULT_SAMPLE_NAME,
        DEFAULT_SAMPLE_DIR / "APT_FP_STR_007564746.PNG",
        DEFAULT_SAMPLE_DIR / "APT_FP_STR_014442174.PNG",
    ]
    for path in candidates:
        if path.exists():
            return path
    pytest.skip(f"No sample images in {DEFAULT_SAMPLE_DIR}")


@pytest.fixture(scope="session")
def converter(str_model_path: Path, spa_model_path: Path):
    """세션 단위 FloorplanConverter — 모델 1회 로드."""
    from ml.serve.floorplan_converter import FloorplanConverter

    return FloorplanConverter(str_model_path=str_model_path, spa_model_path=spa_model_path)
