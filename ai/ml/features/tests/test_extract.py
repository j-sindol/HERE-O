"""ai/ml/features/extract.py 단위 테스트.

본 테스트는 학습/평가 결과를 보고하지 않는다.
입력은 합성 신호(sine, Gaussian, constant) 및 합성 phase 패턴이며,
각 카테고리 함수의 smoke/invariant만 검증한다 — real CSI 성능 주장 없음.
"""

from __future__ import annotations

import numpy as np
import pytest

from ml.features.extract import (
    amplitude_statistics,
    bandpower,
    breathing_band_features,
    cross_link_correlation,
    extract_features,
    phase_diff_features,
    stability_features,
)


# ---------- 1. amplitude statistics ----------

def test_amplitude_statistics_gaussian_recovers_mean_var():
    rng = np.random.default_rng(0)
    n = 10000
    x = rng.normal(loc=2.0, scale=0.5, size=n)
    out = amplitude_statistics(x)
    assert abs(float(out["mean"]) - 2.0) < 0.05
    assert abs(float(out["var"]) - 0.25) < 0.05
    assert abs(float(out["skew"])) < 0.1
    assert abs(float(out["kurt"])) < 0.2


def test_amplitude_statistics_constant_degenerate_fallback():
    x = np.full(100, 3.0)
    out = amplitude_statistics(x)
    assert float(out["mean"]) == 3.0
    assert float(out["var"]) == 0.0
    assert float(out["skew"]) == 0.0
    assert float(out["kurt"]) == 0.0


def test_amplitude_statistics_2d_shapes():
    rng = np.random.default_rng(1)
    x = rng.normal(size=(200, 8))
    out = amplitude_statistics(x)
    for k in ("mean", "var", "skew", "kurt"):
        assert out[k].shape == (8,)


def test_amplitude_statistics_invalid_ndim():
    with pytest.raises(ValueError):
        amplitude_statistics(np.zeros((2, 2, 2)))


# ---------- 2. phase diff features ----------

def test_phase_diff_constant_subcarrier_slope():
    """phase = a*sc + b → subcarrier_diff_mean per pair = a, std=0."""
    T, S = 32, 16
    a = 0.05
    sc = np.arange(S, dtype=np.float64)
    p = np.tile((a * sc + 1.5)[None, :], (T, 1))
    out = phase_diff_features(p)
    np.testing.assert_allclose(out["subcarrier_diff_mean"], np.full(S - 1, a), atol=1e-12)
    np.testing.assert_allclose(out["subcarrier_diff_std"], np.zeros(S - 1), atol=1e-12)
    # frame 차분은 0 (시간축 정적)
    np.testing.assert_allclose(out["frame_diff_rms"], np.zeros(S), atol=1e-12)


def test_phase_diff_requires_2d():
    with pytest.raises(ValueError):
        phase_diff_features(np.zeros(10))
    with pytest.raises(ValueError):
        phase_diff_features(np.zeros((1, 10)))   # T < 2
    with pytest.raises(ValueError):
        phase_diff_features(np.zeros((10, 1)))   # S < 2


# ---------- 3. bandpower ----------

def test_bandpower_inband_higher_than_outofband():
    fs, n = 10.0, 1024
    t = np.arange(n) / fs
    x_in = np.sin(2 * np.pi * 0.3 * t)
    x_out = np.sin(2 * np.pi * 2.0 * t)
    p_in = float(bandpower(x_in, fs=fs, band=(0.1, 0.5)))
    p_out = float(bandpower(x_out, fs=fs, band=(0.1, 0.5)))
    assert p_in > 10 * p_out


def test_bandpower_invalid_band():
    x = np.zeros(256)
    with pytest.raises(ValueError):
        bandpower(x, fs=-1.0, band=(0.1, 0.5))
    with pytest.raises(ValueError):
        bandpower(x, fs=10.0, band=(0.5, 0.1))
    with pytest.raises(ValueError):
        bandpower(x, fs=1.0, band=(0.1, 0.6))   # high >= nyq


# ---------- 4. breathing band features ----------

def test_breathing_band_peak_locates_synthetic_sine():
    """합성 0.25Hz sine → peak_freq ≈ 0.25Hz (위치 일치, 정확도 주장 X)."""
    fs, n = 10.0, 1024
    t = np.arange(n) / fs
    x = np.sin(2 * np.pi * 0.25 * t)
    out = breathing_band_features(x, fs=fs, band=(0.1, 0.5))
    assert abs(float(out["peak_freq"]) - 0.25) < 0.05
    assert float(out["peak_power"]) > 0.0
    assert float(out["band_power_ratio"]) > 0.5  # in-band 우세


def test_breathing_band_outofband_low_ratio():
    fs, n = 10.0, 1024
    t = np.arange(n) / fs
    x = np.sin(2 * np.pi * 2.0 * t)
    out = breathing_band_features(x, fs=fs, band=(0.1, 0.5))
    assert float(out["band_power_ratio"]) < 0.1


def test_breathing_band_2d_shapes():
    fs, n, s = 10.0, 512, 4
    t = np.arange(n) / fs
    x = np.sin(2 * np.pi * 0.25 * t)[:, None] * np.ones(s)[None, :]
    out = breathing_band_features(x, fs=fs)
    assert out["peak_freq"].shape == (s,)
    assert out["peak_power"].shape == (s,)
    assert out["band_power_ratio"].shape == (s,)


# ---------- 5. cross-link correlation ----------

def test_cross_link_corr_identical_pair_is_one():
    rng = np.random.default_rng(2)
    T = 256
    a = rng.normal(size=T)
    x = np.column_stack([a, a, -a])
    corr = cross_link_correlation(x, indices=[(0, 1), (0, 2)])
    assert corr[0] == pytest.approx(1.0, abs=1e-12)
    assert corr[1] == pytest.approx(-1.0, abs=1e-12)


def test_cross_link_corr_zero_variance_column_is_zero():
    T = 64
    x = np.column_stack([np.full(T, 1.0), np.arange(T, dtype=np.float64)])
    corr = cross_link_correlation(x, indices=[(0, 1)])
    assert corr[0] == 0.0


def test_cross_link_corr_invalid_inputs():
    with pytest.raises(ValueError):
        cross_link_correlation(np.zeros(10))           # 1D
    with pytest.raises(ValueError):
        cross_link_correlation(np.zeros((1, 5)))       # T<2
    with pytest.raises(ValueError):
        cross_link_correlation(np.zeros((10, 1)))      # S<2
    with pytest.raises(ValueError):
        cross_link_correlation(np.zeros((10, 4)), indices=[(0, 9)])  # out of range


# ---------- 6. stability features ----------

def test_stability_constant_signal_low_rolling_var():
    x = np.full(64, 5.0)
    out = stability_features(x, rolling_window=8)
    assert float(out["rolling_var_mean"]) == 0.0


def test_stability_random_signal_positive_rolling_var():
    rng = np.random.default_rng(3)
    x = rng.normal(size=128)
    out = stability_features(x, rolling_window=16)
    assert float(out["rolling_var_mean"]) > 0.0


def test_stability_2d_shapes():
    rng = np.random.default_rng(4)
    x = rng.normal(size=(64, 6))
    out = stability_features(x, rolling_window=8)
    assert out["rolling_var_mean"].shape == (6,)
    assert out["avg_run_length_below_p25"].shape == (6,)


def test_stability_invalid_inputs():
    with pytest.raises(ValueError):
        stability_features(np.zeros(64), rolling_window=1)
    with pytest.raises(ValueError):
        stability_features(np.zeros(4), rolling_window=8)


# ---------- mutation invariant ----------

def test_inputs_are_not_mutated():
    rng = np.random.default_rng(5)
    a = rng.normal(size=128)
    a_copy = a.copy()
    _ = amplitude_statistics(a)
    np.testing.assert_array_equal(a, a_copy)

    p = rng.normal(size=(64, 16))
    p_copy = p.copy()
    _ = phase_diff_features(p)
    np.testing.assert_array_equal(p, p_copy)

    x = rng.normal(size=512)
    x_copy = x.copy()
    _ = bandpower(x, fs=10.0, band=(0.1, 0.5))
    np.testing.assert_array_equal(x, x_copy)

    y = rng.normal(size=512)
    y_copy = y.copy()
    _ = breathing_band_features(y, fs=10.0)
    np.testing.assert_array_equal(y, y_copy)

    z = rng.normal(size=(128, 4))
    z_copy = z.copy()
    _ = cross_link_correlation(z)
    np.testing.assert_array_equal(z, z_copy)

    s = rng.normal(size=128)
    s_copy = s.copy()
    _ = stability_features(s, rolling_window=8)
    np.testing.assert_array_equal(s, s_copy)


# ---------- orchestration ----------

def test_extract_features_smoke_2d():
    rng = np.random.default_rng(6)
    n, s = 512, 8
    fs = 10.0
    t = np.arange(n) / fs
    amp = (
        np.sin(2 * np.pi * 0.25 * t)[:, None] * np.ones(s)[None, :]
        + rng.normal(0, 0.05, size=(n, s))
    )
    phase = rng.normal(0, 0.05, size=(n, s)) + 0.05 * np.arange(s)[None, :]
    out = extract_features(
        amp,
        phase,
        fs=fs,
        psd_bands=[(0.1, 0.5), (1.0, 3.0)],
        rolling_window=16,
    )
    expected_keys = {"amplitude_stats", "phase_diff", "bandpower", "breathing", "cross_link_corr", "stability"}
    assert expected_keys.issubset(out.keys())
    assert out["cross_link_corr"].shape == (s - 1,)
    assert "0.1-0.5" in out["bandpower"]
    assert "1.0-3.0" in out["bandpower"]
    # 호흡 sine이라 0.1-0.5 power > 1.0-3.0 power
    assert float(out["bandpower"]["0.1-0.5"].mean()) > float(out["bandpower"]["1.0-3.0"].mean())


def test_extract_features_invalid_inputs():
    with pytest.raises(ValueError):
        extract_features(np.zeros((2, 2, 2)), fs=10.0)
    with pytest.raises(ValueError):
        extract_features(np.zeros(64), fs=-1.0)
    amp = np.zeros((10, 4))
    bad_phase = np.zeros((10, 5))
    with pytest.raises(ValueError):
        extract_features(amp, bad_phase, fs=10.0)
