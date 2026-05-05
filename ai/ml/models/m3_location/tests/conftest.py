"""m3_location 후보 테스트용 합성 9-class block FeatureVector fixture.

block 0..8 각각 다른 amplitude/phase 분포의 합성 신호 → build_features → FeatureVector.
시간 가속 OK (decisions/01 D9). KPI 측정 X — 후보 fit/predict/save/load smoke 정합 검증용.
"""

from __future__ import annotations

import numpy as np
import pytest

from ml.features.store import FeatureVector, build_features

N_BLOCKS = 9


def _block_signal(
    block_id: int,
    n: int,
    s: int,
    fs: float,
    seed: int,
) -> tuple[np.ndarray, np.ndarray]:
    """block_id 별 amplitude/phase 합성.

    block 마다 (a) baseline 진폭, (b) motion 주파수, (c) phase drift 가 다른 분포.
    smoke 학습 가능 정도의 분리도 확보.
    """
    if not (0 <= block_id < N_BLOCKS):
        raise ValueError(f"block_id ∈ [0, {N_BLOCKS - 1}], got {block_id}")
    rng = np.random.default_rng(seed + 100 * block_id)
    t = np.arange(n) / fs

    baseline = 0.8 + 0.05 * block_id
    motion_freq = 0.3 + 0.15 * block_id
    motion_amp = 0.2 + 0.05 * (block_id % 3)
    phase_drift = 0.01 * block_id
    motion_pattern = rng.normal(0, 1, size=s)

    amp = (
        baseline
        + motion_amp
        * np.sin(2 * np.pi * motion_freq * t)[:, None]
        * motion_pattern[None, :]
        + rng.normal(0, 0.05, size=(n, s))
    )
    phase = (
        phase_drift * np.arange(s)[None, :] * np.ones((n, 1))
        + 0.05 * np.sin(2 * np.pi * 0.1 * t)[:, None] * np.ones(s)[None, :]
        + rng.normal(0, 0.02, size=(n, s))
    )
    return amp.astype(np.float64), phase.astype(np.float64)


def _build_dataset(per_block: int, *, seed_base: int = 0) -> tuple[list[FeatureVector], np.ndarray]:
    fs = 10.0
    n, s = 256, 8
    X: list[FeatureVector] = []
    y: list[int] = []
    for b in range(N_BLOCKS):
        for k in range(per_block):
            amp, phase = _block_signal(b, n, s, fs, seed=seed_base + k)
            X.append(build_features(amp, phase, fs=fs))
            y.append(b)
    return X, np.asarray(y, dtype=np.int64)


@pytest.fixture
def synthetic_block_dataset() -> tuple[list[FeatureVector], np.ndarray]:
    """9 block × 6 = 54 샘플의 합성 FeatureVector + label.

    Returns:
        (X, y) — X: list[FeatureVector] (54개), y: np.ndarray shape (54,)
    """
    return _build_dataset(per_block=6, seed_base=0)


@pytest.fixture
def small_block_dataset() -> tuple[list[FeatureVector], np.ndarray]:
    """9 block × 3 = 27 샘플 — kNN n_neighbors clamp 등 소량 케이스용."""
    return _build_dataset(per_block=3, seed_base=500)


@pytest.fixture
def single_block_fv() -> FeatureVector:
    """block 4 (방 중앙) 단일 FeatureVector — predict 호출용."""
    fs = 10.0
    amp, phase = _block_signal(4, 256, 8, fs, seed=999)
    return build_features(amp, phase, fs=fs)
