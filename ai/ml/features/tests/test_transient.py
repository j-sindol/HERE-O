"""ai/ml/features/transient.py 단위 테스트.

본 테스트는 학습/평가 결과를 보고하지 않는다.
입력은 합성 amplitude 윈도우이며 transient 검출 invariant 와 R13 INV-3 정합만 검증한다.
"""

from __future__ import annotations

import numpy as np
import pytest

from ml.features.transient import TransientResult, detect_transient


def _flat_window(t: int = 20, n_links: int = 28, n_sub: int = 52, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return 1.0 + rng.normal(0, 0.05, size=(t, n_links, n_sub))


def _burst_window(t: int = 20, n_links: int = 28, n_sub: int = 52, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return 1.0 + rng.normal(0, 1.0, size=(t, n_links, n_sub))


# ---------- detection ----------

def test_normal_low_var_not_transient():
    win = _flat_window()
    baseline_var = np.var(np.abs(win), axis=0).mean() / 5.0
    result = detect_transient(win, baseline_var, transient_ratio=5.0)
    assert isinstance(result, TransientResult)
    assert result.is_transient is False


def test_burst_high_var_is_transient():
    win = _burst_window()
    baseline_var = 0.001
    result = detect_transient(win, baseline_var, transient_ratio=5.0)
    assert result.is_transient is True
    assert result.current_var > result.threshold


def test_threshold_strict_inequality():
    win = _flat_window()
    current_estimate = np.var(np.abs(win), axis=0).mean()
    baseline_var = current_estimate / 5.0
    result = detect_transient(win, baseline_var, transient_ratio=5.0)
    assert result.is_transient is False  # strict > 사용


# ---------- progress (R13 INV-3) ----------

def test_progress_none_when_not_transient():
    win = _flat_window()
    baseline_var = np.var(np.abs(win), axis=0).mean() / 5.0
    result = detect_transient(
        win, baseline_var,
        settling_start_ts=0.0, now_ts=10.0, progress_window_s=30.0,
    )
    assert result.is_transient is False
    assert result.progress is None  # INV-3 정합


def test_progress_none_without_timestamps():
    win = _burst_window()
    result = detect_transient(win, baseline_var=0.001, transient_ratio=5.0)
    assert result.is_transient is True
    assert result.progress is None


def test_progress_zero_at_start():
    win = _burst_window()
    result = detect_transient(
        win, baseline_var=0.001,
        settling_start_ts=100.0, now_ts=100.0, progress_window_s=30.0,
    )
    assert result.is_transient is True
    assert result.progress == pytest.approx(0.0)


def test_progress_clipped_to_one():
    win = _burst_window()
    result = detect_transient(
        win, baseline_var=0.001,
        settling_start_ts=0.0, now_ts=60.0, progress_window_s=30.0,
    )
    assert result.is_transient is True
    assert result.progress == pytest.approx(1.0)


def test_progress_mid_settling():
    win = _burst_window()
    result = detect_transient(
        win, baseline_var=0.001,
        settling_start_ts=100.0, now_ts=115.0, progress_window_s=30.0,
    )
    assert result.is_transient is True
    assert result.progress == pytest.approx(0.5)


# ---------- shape ----------

def test_2d_input_supported():
    rng = np.random.default_rng(0)
    win_2d = 1.0 + rng.normal(0, 0.05, size=(20, 52))  # (T, n_subcarriers)
    result = detect_transient(win_2d, baseline_var=0.01)
    assert isinstance(result, TransientResult)


# ---------- invalid input ----------

def test_invalid_low_dim_raises():
    win_1d = np.array([1.0, 2.0, 3.0])
    with pytest.raises(ValueError, match=r"≥2D"):
        detect_transient(win_1d, baseline_var=0.01)


def test_invalid_short_time_raises():
    win = np.ones((1, 28, 52))
    with pytest.raises(ValueError, match=r"≥2 samples"):
        detect_transient(win, baseline_var=0.01)


def test_invalid_baseline_var_negative_raises():
    win = _flat_window()
    with pytest.raises(ValueError, match=r"finite and ≥0"):
        detect_transient(win, baseline_var=-1.0)


def test_invalid_baseline_var_nan_raises():
    win = _flat_window()
    with pytest.raises(ValueError, match=r"finite and ≥0"):
        detect_transient(win, baseline_var=float("nan"))
