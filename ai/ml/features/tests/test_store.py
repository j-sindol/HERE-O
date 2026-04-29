"""ai/ml/features/store.py 단위 테스트.

본 테스트는 학습/평가 결과를 보고하지 않는다.
입력은 합성 신호이며 build_features / to_array의 schema·shape 정합만 검증한다.
to_array는 "present features flatten helper"이며 모델 입력 고정 길이를 보장하지 않는다.
"""

from __future__ import annotations

import numpy as np
import pytest

from ml.features.extract import extract_features
from ml.features.store import FeatureVector, build_features, to_array


def _make_inputs(n: int = 256, s: int = 8, seed: int = 0):
    rng = np.random.default_rng(seed)
    fs = 10.0
    t = np.arange(n) / fs
    amp = (
        np.sin(2 * np.pi * 0.25 * t)[:, None] * np.ones(s)[None, :]
        + rng.normal(0, 0.05, size=(n, s))
    )
    phase = rng.normal(0, 0.05, size=(n, s)) + 0.05 * np.arange(s)[None, :]
    return amp, phase, fs


# ---------- build_features ----------

def test_build_features_smoke_2d():
    amp, phase, fs = _make_inputs()
    fv = build_features(amp, phase, fs=fs)
    for cat in ("amplitude_stats", "phase_diff", "breathing",
                "cross_link_corr", "stability"):
        assert cat in fv, f"{cat} missing from FeatureVector"


def test_build_features_phase_none_skips_phase_diff():
    amp, _, fs = _make_inputs()
    fv = build_features(amp, None, fs=fs)
    assert "phase_diff" not in fv
    assert "amplitude_stats" in fv
    assert "breathing" in fv
    assert "stability" in fv


def test_build_features_consistency_with_extract_features():
    """build_features 는 thin wrapper — 동일 입력 → 핵심 키·값 일치."""
    amp, phase, fs = _make_inputs()
    raw = extract_features(amp, phase, fs=fs)
    fv = build_features(amp, phase, fs=fs)
    for cat in fv:
        assert cat in raw
        rv = fv[cat]  # type: ignore[literal-required]
        rr = raw[cat]
        if isinstance(rv, np.ndarray):
            np.testing.assert_array_equal(rv, rr)
        else:
            for sub in rv:
                np.testing.assert_array_equal(rv[sub], rr[sub])


def test_build_features_input_not_mutated():
    amp, phase, fs = _make_inputs()
    amp_c, phase_c = amp.copy(), phase.copy()
    _ = build_features(amp, phase, fs=fs)
    np.testing.assert_array_equal(amp, amp_c)
    np.testing.assert_array_equal(phase, phase_c)


def test_build_features_invalid_inputs():
    amp, _, fs = _make_inputs()
    with pytest.raises(ValueError):
        build_features(np.zeros((2, 2, 2)), fs=fs)
    with pytest.raises(ValueError):
        build_features(amp, fs=-1.0)
    bad_phase = np.zeros((amp.shape[0], amp.shape[1] + 1))
    with pytest.raises(ValueError):
        build_features(amp, bad_phase, fs=fs)


# ---------- to_array ----------

def test_to_array_deterministic_within_same_fv():
    """동일 FeatureVector → 두 번 평탄화한 결과 완전 동일 (key 순서·dtype 결정성)."""
    amp, phase, fs = _make_inputs()
    fv = build_features(amp, phase, fs=fs)
    a1 = to_array(fv)
    a2 = to_array(fv)
    assert a1.dtype == np.float64
    assert a1.ndim == 1
    np.testing.assert_array_equal(a1, a2)


def test_to_array_length_consistent_within_same_feature_set():
    """동일 feature set(같은 입력 shape/옵션) → 길이 일관.

    NOTE: 이는 *동일 feature set 내부*의 결정성만 검증한다.
    phase 유무 등 feature set 자체가 달라지면 길이는 달라진다 (별도 테스트에서 확인).
    """
    amp1, phase1, fs = _make_inputs(n=256, s=8, seed=0)
    amp2, phase2, _ = _make_inputs(n=256, s=8, seed=1)
    fv1 = build_features(amp1, phase1, fs=fs)
    fv2 = build_features(amp2, phase2, fs=fs)
    assert to_array(fv1).shape == to_array(fv2).shape


def test_to_array_present_only_length_varies_with_phase():
    """phase 유무 → array 길이 변동(설계 문서화). 고정 길이 보장 함수 아님.

    이 invariant 가 깨지면 to_array 가 모델 입력 boundary로 격상된 것이며
    별도 FeatureSpec/placeholder task의 신호이다.
    """
    amp, phase, fs = _make_inputs()
    fv_with = build_features(amp, phase, fs=fs)
    fv_without = build_features(amp, None, fs=fs)
    a_with = to_array(fv_with)
    a_without = to_array(fv_without)
    assert a_with.shape[0] > a_without.shape[0], (
        "phase_diff 카테고리분만큼 phase 포함 array가 더 길어야 함"
    )


def test_to_array_empty_feature_vector():
    """빈 FeatureVector → 빈 float64 array (crash 금지)."""
    fv: FeatureVector = {}
    a = to_array(fv)
    assert a.shape == (0,)
    assert a.dtype == np.float64
