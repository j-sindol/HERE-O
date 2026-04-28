"""ai/ml/serve smoke 테스트 fixtures.

자체 conftest — 루트 conftest 미수정 정책.

모델 weight + sample 도면이 환경에 없으면 자동 skip.

환경변수 (5-4 E2E 보강):
    HEREO_FP_SAMPLE_DIR        sample 도면 디렉토리 (기본: C:/Users/SSAFY/Downloads/...)
    HEREO_FP_MAX_E2E_SAMPLES   E2E 다중 sample 테스트 시 최대 처리 개수 (기본: 10)
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from ml.serve.floorplan_converter import DEFAULT_SPA_WEIGHT, DEFAULT_STR_WEIGHT


# 사용자 SSAFY 환경 기준 sample 도면 경로 (env 미설정 시 default)
DEFAULT_SAMPLE_DIR = Path(
    os.environ.get(
        "HEREO_FP_SAMPLE_DIR",
        "C:/Users/SSAFY/Downloads/건축 도면 데이터/extracted/sample",
    )
)
DEFAULT_SAMPLE_NAME = "APT_FP_STR_013947302.PNG"
DEFAULT_MAX_E2E_SAMPLES = int(os.environ.get("HEREO_FP_MAX_E2E_SAMPLES", "10"))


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


@pytest.fixture(scope="session")
def available_samples() -> list[Path]:
    """5-4 E2E — DEFAULT_SAMPLE_DIR 안 모든 도면 이미지 (정렬, 최대 N개).

    매칭 패턴: 확장자 `.png`/`.jpg`/`.jpeg` (대소문자 무관). AI Hub naming(`APT_FP_STR_*`,
    `DEH_FP_STR_*` 등) 혼용 환경 모두 커버.

    HEREO_FP_SAMPLE_DIR / HEREO_FP_MAX_E2E_SAMPLES 로 override 가능.
    sample 4개 미만이면 E2E 의미 부족 — pytest.skip (단일 sample 테스트는 sample_image_path 사용).
    """
    if not DEFAULT_SAMPLE_DIR.exists():
        pytest.skip(f"sample dir not found: {DEFAULT_SAMPLE_DIR}")
    valid_suffixes = {".png", ".jpg", ".jpeg"}
    samples = sorted(
        p for p in DEFAULT_SAMPLE_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in valid_suffixes
    )
    if len(samples) < 4:
        pytest.skip(
            f"E2E 다중 sample 부족 ({len(samples)} < 4) in {DEFAULT_SAMPLE_DIR}. "
            f"HEREO_FP_SAMPLE_DIR로 다른 경로 지정 가능."
        )
    return samples[:DEFAULT_MAX_E2E_SAMPLES]
