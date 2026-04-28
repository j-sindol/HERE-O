"""ai/ml/features/preprocess.py 단위 테스트.

본 테스트는 학습/평가 결과를 보고하지 않는다.
입력은 합성 신호(sine, NaN 패턴, jittered timestamp)이며
전처리 함수의 smoke/invariant만 검증한다.
"""

from __future__ import annotations

import numpy as np
import pytest

from ml.features.preprocess import (
    butter_bandpass_filter,
    hampel_filter,
    interpolate_missing,
    preprocess_csi_window,
    remove_temporal_mean,
    resample_uniform,
    sanitize_phase,
)


# ---------- bandpass ----------

def test_bandpass_passes_inband_sine():
    fs, n = 10.0, 512
    t = np.arange(n) / fs
    x = np.sin(2 * np.pi * 0.25 * t)
    y = butter_bandpass_filter(x, fs=fs, low_hz=0.1, high_hz=0.5)
    core = slice(50, n - 50)
    # in-band 0.25Hz sine는 진폭 대부분 유지
    assert np.std(y[core]) > 0.7 * np.std(x[core])


def test_bandpass_attenuates_outofband_sine():
    fs, n = 10.0, 512
    t = np.arange(n) / fs
    x = np.sin(2 * np.pi * 2.0 * t)  # out-of-band (2Hz)
    y = butter_bandpass_filter(x, fs=fs, low_hz=0.1, high_hz=0.5)
    core = slice(50, n - 50)
    assert np.std(y[core]) < 0.1 * np.std(x[core])


def test_bandpass_invalid_params_raise():
    x = np.zeros(128)
    with pytest.raises(ValueError):
        butter_bandpass_filter(x, fs=-1.0, low_hz=0.1, high_hz=0.5)
    with pytest.raises(ValueError):
        butter_bandpass_filter(x, fs=10.0, low_hz=0.5, high_hz=0.1)
    with pytest.raises(ValueError):
        butter_bandpass_filter(x, fs=10.0, low_hz=0.0, high_hz=0.5)
    with pytest.raises(ValueError):
        butter_bandpass_filter(x, fs=1.0, low_hz=0.1, high_hz=0.6)  # high >= nyq


def test_bandpass_short_sequence_safe():
    x = np.arange(10, dtype=np.float64)
    y = butter_bandpass_filter(x, fs=10.0, low_hz=0.1, high_hz=0.5, order=4)
    # 짧은 시퀀스는 미적용 사본 반환 (crash 금지)
    np.testing.assert_array_equal(x, y)
    assert y is not x


# ---------- hampel ----------

def test_hampel_reduces_spike_noisy():
    rng = np.random.default_rng(0)
    n = 200
    x = rng.normal(0, 0.1, size=n)
    spike_idx = 100
    x[spike_idx] = 50.0
    y = hampel_filter(x, window_size=7, n_sigmas=3.0)
    # spike → median(~0)으로 크게 완화
    assert abs(y[spike_idx]) < 1.0


def test_hampel_flat_signal_spike_fallback():
    """평탄 구간(MAD==0)에 단발 spike가 있을 때 fallback이 동작해야 한다."""
    n = 100
    x = np.full(n, 1.0)  # 완전 평탄
    spike_idx = 50
    x[spike_idx] = 99.0
    y = hampel_filter(x, window_size=7, n_sigmas=3.0)
    # MAD==0 fallback: spike가 median(=1.0)으로 대체됨
    assert y[spike_idx] == pytest.approx(1.0)
    # 나머지 평탄 구간은 변화 없음
    np.testing.assert_array_equal(y[: spike_idx - 3], x[: spike_idx - 3])
    np.testing.assert_array_equal(y[spike_idx + 4 :], x[spike_idx + 4 :])


def test_hampel_invalid_params_raise():
    x = np.zeros(50)
    with pytest.raises(ValueError):
        hampel_filter(x, window_size=4)  # 짝수 금지
    with pytest.raises(ValueError):
        hampel_filter(x, window_size=2)  # < 3 금지
    with pytest.raises(ValueError):
        hampel_filter(x, n_sigmas=-1.0)


# ---------- nan interp ----------

def test_interpolate_missing_1d():
    x = np.array([0.0, np.nan, 2.0, np.nan, 4.0])
    y = interpolate_missing(x)
    np.testing.assert_allclose(y, [0.0, 1.0, 2.0, 3.0, 4.0])


def test_interpolate_missing_2d_axis0():
    x = np.array(
        [[0.0, 10.0],
         [np.nan, np.nan],
         [2.0, 12.0]]
    )
    y = interpolate_missing(x, axis=0)
    np.testing.assert_allclose(y, [[0.0, 10.0], [1.0, 11.0], [2.0, 12.0]])


def test_interpolate_missing_axis_not_supported():
    x = np.zeros((3, 3))
    with pytest.raises(ValueError):
        interpolate_missing(x, axis=1)


# ---------- phase ----------

def test_sanitize_phase_removes_subcarrier_linear_trend_2d():
    """2D phase의 row별 subcarrier-axis 선형 추세가 제거되는지."""
    T, S = 32, 64
    rng = np.random.default_rng(1)
    sc = np.arange(S, dtype=np.float64)
    base = rng.normal(0, 0.01, size=(T, S))
    slope, intercept = 0.05, 1.5  # ±π 안쪽으로 wrap 회피
    phase = base + slope * sc[None, :] + intercept
    out = sanitize_phase(phase)
    for t in range(T):
        coeff = np.polyfit(sc, out[t], 1)
        assert abs(coeff[0]) < 0.01
        assert abs(coeff[1]) < 0.05


def test_sanitize_phase_unwraps_subcarrier_axis_then_detrends():
    """subcarrier axis로 wrap된 phase에서 unwrap → linear trend 제거가 동작해야 한다."""
    T, S = 8, 64
    sc = np.arange(S, dtype=np.float64)
    true_slope, true_intercept = 0.4, 0.7  # 0.4 * 64 ≈ 25.6 rad → 다회 wrap
    true_phase = true_slope * sc + true_intercept
    wrapped = np.angle(np.exp(1j * true_phase))  # (-π, π]로 wrap
    phase_2d = np.tile(wrapped[None, :], (T, 1))
    out = sanitize_phase(phase_2d)
    # unwrap 후 detrend 됐다면 row별 잔차의 slope/intercept가 0 근처
    for t in range(T):
        coeff = np.polyfit(sc, out[t], 1)
        assert abs(coeff[0]) < 1e-6
        assert abs(coeff[1]) < 1e-6


def test_sanitize_phase_1d_unwrap_and_detrend():
    """1D 입력은 single-frame subcarrier vector로 간주되어 unwrap+detrend."""
    S = 64
    sc = np.arange(S, dtype=np.float64)
    true_phase = 0.4 * sc + 0.3
    wrapped = np.angle(np.exp(1j * true_phase))
    out = sanitize_phase(wrapped)
    coeff = np.polyfit(sc, out, 1)
    assert abs(coeff[0]) < 1e-6
    assert abs(coeff[1]) < 1e-6


# ---------- resample ----------

def test_resample_uniform_jitter_to_grid():
    rng = np.random.default_rng(2)
    n = 100
    base = np.arange(n) * 100.0  # 10Hz nominal
    jitter = rng.uniform(-10, 10, size=n)
    ts = np.sort(base + jitter)
    assert np.all(np.diff(ts) > 0)
    vals = np.sin(2 * np.pi * 0.25 * (ts / 1000.0))
    new_ts, _new_vals = resample_uniform(ts, vals, target_hz=10.0)
    diffs = np.diff(new_ts)
    np.testing.assert_allclose(diffs, 100.0, atol=1e-6)


def test_resample_non_monotonic_raises():
    ts = np.array([0.0, 100.0, 50.0, 200.0])
    vals = np.zeros(4)
    with pytest.raises(ValueError, match="strictly increasing"):
        resample_uniform(ts, vals, target_hz=10.0)


def test_resample_target_hz_invalid_raises():
    ts = np.arange(10, dtype=np.float64) * 100.0
    vals = np.zeros(10)
    with pytest.raises(ValueError):
        resample_uniform(ts, vals, target_hz=0.0)


# ---------- mutation ----------

def test_inputs_are_not_mutated():
    """모든 함수가 입력을 mutate 하지 않아야 한다."""
    a = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0])
    a_copy = a.copy()
    _ = remove_temporal_mean(a)
    np.testing.assert_array_equal(a, a_copy)

    b = np.array([1.0, 2.0, 3.0, 50.0, 5.0, 6.0, 7.0, 8.0])
    b_copy = b.copy()
    _ = hampel_filter(b, window_size=5, n_sigmas=3.0)
    np.testing.assert_array_equal(b, b_copy)

    c = np.array([0.0, np.nan, 2.0, 3.0, 4.0])
    c_isnan = np.isnan(c).copy()
    _ = interpolate_missing(c)
    np.testing.assert_array_equal(np.isnan(c), c_isnan)
    assert np.isnan(c[1])  # 원본 NaN 위치 보존

    sc = np.arange(64, dtype=np.float64)
    p = (0.05 * sc + 1.0)[None, :].repeat(16, axis=0)
    p_copy = p.copy()
    _ = sanitize_phase(p)
    np.testing.assert_array_equal(p, p_copy)

    z = np.sin(np.linspace(0, 4 * np.pi, 256))
    z_copy = z.copy()
    _ = butter_bandpass_filter(z, fs=10.0, low_hz=0.1, high_hz=0.5)
    np.testing.assert_array_equal(z, z_copy)

    ts = np.arange(50, dtype=np.float64) * 100.0
    ts_copy = ts.copy()
    vals = np.sin(np.arange(50) * 0.1)
    vals_copy = vals.copy()
    _ = resample_uniform(ts, vals, target_hz=10.0)
    np.testing.assert_array_equal(ts, ts_copy)
    np.testing.assert_array_equal(vals, vals_copy)


# ---------- pipeline ----------

def test_preprocess_csi_window_smoke():
    rng = np.random.default_rng(3)
    n, s = 256, 32
    t_seconds = np.arange(n) / 10.0
    amp = (
        np.sin(2 * np.pi * 0.25 * t_seconds)[:, None] * np.ones(s)[None, :]
        + rng.normal(0, 0.05, size=(n, s))
    )
    sc = np.arange(s, dtype=np.float64)
    phase = rng.normal(0, 0.05, size=(n, s)) + 0.05 * sc[None, :]

    out = preprocess_csi_window(amp, phase, fs=10.0, bandpass=(0.1, 0.5))
    assert out["amplitude"].shape == (n, s)
    assert out["phase"].shape == (n, s)
    assert not np.isnan(out["amplitude"]).any()
    assert not np.isnan(out["phase"]).any()


def test_preprocess_csi_window_with_resample_and_nan():
    rng = np.random.default_rng(4)
    n, s = 80, 16
    ts = np.cumsum(rng.uniform(80, 120, size=n))  # 비균일 ~10Hz
    amp = rng.normal(0, 1.0, size=(n, s))
    amp[10, 5] = np.nan
    phase = rng.normal(0, 0.1, size=(n, s))

    out = preprocess_csi_window(
        amp,
        phase,
        fs=10.0,  # 무시됨 (target_hz가 우선)
        timestamps_ms=ts,
        target_hz=10.0,
        bandpass=(0.1, 0.5),
    )
    assert "timestamps_ms" in out
    assert out["amplitude"].ndim == 2
    assert out["amplitude"].shape[1] == s
    assert not np.isnan(out["amplitude"]).any()
    diffs = np.diff(out["timestamps_ms"])
    np.testing.assert_allclose(diffs, 100.0, atol=1e-6)
