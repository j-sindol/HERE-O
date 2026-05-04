"""m1_baseline 후보 테스트용 합성 FeatureVector fixture.

vacant / occupied 두 분포의 합성 신호 → build_features → FeatureVector list + label.
KPI 측정 X — 후보 fit/predict/save/load smoke 정합 검증용.
"""

from __future__ import annotations

import numpy as np
import pytest

from ml.features.store import FeatureVector, build_features


def _vacant_signal(n: int, s: int, fs: float, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """안정된 vacant 환경 — 호흡/모션 거의 없음, low noise."""
    rng = np.random.default_rng(seed)
    t = np.arange(n) / fs
    # 매우 작은 baseline drift + low noise
    amp = (
        0.05 * np.sin(2 * np.pi * 0.02 * t)[:, None] * np.ones(s)[None, :]
        + rng.normal(0, 0.02, size=(n, s))
        + 1.0  # baseline
    )
    phase = rng.normal(0, 0.01, size=(n, s)) + 0.02 * np.arange(s)[None, :]
    return amp.astype(np.float64), phase.astype(np.float64)


def _occupied_signal(n: int, s: int, fs: float, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """occupied 환경 — 호흡 + motion 패턴, 높은 진폭 변동."""
    rng = np.random.default_rng(seed + 1000)
    t = np.arange(n) / fs
    breathing = 0.3 * np.sin(2 * np.pi * 0.25 * t)[:, None] * np.ones(s)[None, :]
    motion = 0.5 * np.sin(2 * np.pi * 1.5 * t)[:, None] * (
        rng.normal(0, 1, size=s)[None, :]
    )
    amp = breathing + motion + rng.normal(0, 0.1, size=(n, s)) + 1.2
    phase = (
        0.2 * np.sin(2 * np.pi * 0.3 * t)[:, None] * np.ones(s)[None, :]
        + rng.normal(0, 0.05, size=(n, s))
    )
    return amp.astype(np.float64), phase.astype(np.float64)


@pytest.fixture
def synthetic_dataset() -> tuple[list[FeatureVector], np.ndarray]:
    """8 vacant + 8 occupied = 16 샘플의 합성 FeatureVector + label (binary).

    Returns:
        (X, y) — X: list[FeatureVector] (16개), y: np.ndarray shape (16,)
    """
    fs = 10.0
    n, s = 256, 8
    X: list[FeatureVector] = []
    y: list[int] = []
    for k in range(8):
        amp, phase = _vacant_signal(n, s, fs, seed=k)
        X.append(build_features(amp, phase, fs=fs))
        y.append(0)
    for k in range(8):
        amp, phase = _occupied_signal(n, s, fs, seed=k)
        X.append(build_features(amp, phase, fs=fs))
        y.append(1)
    return X, np.asarray(y, dtype=np.int64)


@pytest.fixture
def vacant_only_dataset() -> list[FeatureVector]:
    """unsupervised 후보용 — vacant 8개만."""
    fs = 10.0
    n, s = 256, 8
    return [
        build_features(*_vacant_signal(n, s, fs, seed=k), fs=fs) for k in range(8)
    ]


@pytest.fixture
def single_vacant_fv() -> FeatureVector:
    """단일 vacant FeatureVector — predict 호출용."""
    fs = 10.0
    amp, phase = _vacant_signal(256, 8, fs, seed=99)
    return build_features(amp, phase, fs=fs)


@pytest.fixture
def single_occupied_fv() -> FeatureVector:
    """단일 occupied FeatureVector — predict 호출용."""
    fs = 10.0
    amp, phase = _occupied_signal(256, 8, fs, seed=99)
    return build_features(amp, phase, fs=fs)
