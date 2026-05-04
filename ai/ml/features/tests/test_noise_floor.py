"""ai/ml/features/noise_floor.py 단위 테스트.

본 테스트는 학습/평가 결과를 보고하지 않는다.
ESP32 reject 기준 + 4 source mode + 가중치 처리 invariant 만 검증한다.
"""

from __future__ import annotations

import numpy as np
import pytest

from ml.features.noise_floor import NoiseFloorEstimate, estimate_noise_floor


def _make_recent(t: int = 100, s: int = 52, std: float = 0.1, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return 1.0 + rng.normal(0, std, size=(t, s))


# ---------- esp32 path ----------

def test_esp32_valid_uses_esp32():
    result = estimate_noise_floor(
        baseline_var=0.5, recent_window=_make_recent(), esp32_value=42.0,
    )
    assert isinstance(result, NoiseFloorEstimate)
    assert result.source == "esp32"
    assert result.floor == 42.0


def test_esp32_zero_falls_back():
    result = estimate_noise_floor(
        baseline_var=0.5, recent_window=_make_recent(), esp32_value=0.0,
    )
    assert result.source == "ai_estimated_hybrid"
    assert result.floor != 0.0


def test_esp32_nan_falls_back():
    result = estimate_noise_floor(
        baseline_var=0.5, esp32_value=float("nan"),
    )
    assert result.source == "ai_estimated_baseline_only"


def test_esp32_inf_falls_back():
    result = estimate_noise_floor(
        baseline_var=0.5, esp32_value=float("inf"),
    )
    assert result.source == "ai_estimated_baseline_only"


def test_esp32_none_falls_back():
    result = estimate_noise_floor(
        baseline_var=0.5, esp32_value=None,
    )
    assert result.source == "ai_estimated_baseline_only"


# ---------- ai_estimated source modes ----------

def test_hybrid_baseline_and_quiet():
    recent = _make_recent(std=0.1)
    result = estimate_noise_floor(
        baseline_var=0.5, recent_window=recent, esp32_value=None,
    )
    assert result.source == "ai_estimated_hybrid"
    assert result.baseline_var == 0.5
    assert result.quiet_var is not None
    expected = 0.7 * 0.5 + 0.3 * result.quiet_var
    assert result.floor == pytest.approx(expected)


def test_baseline_only_when_no_quiet():
    result = estimate_noise_floor(
        baseline_var=0.5, recent_window=None, esp32_value=None,
    )
    assert result.source == "ai_estimated_baseline_only"
    assert result.floor == 0.5
    assert result.quiet_var is None


def test_quiet_only_when_no_baseline():
    recent = _make_recent(std=0.1)
    result = estimate_noise_floor(
        baseline_var=None, recent_window=recent, esp32_value=None,
    )
    assert result.source == "ai_estimated_quiet_only"
    assert result.floor == result.quiet_var
    assert result.baseline_var is None


def test_unknown_when_no_inputs():
    result = estimate_noise_floor(
        baseline_var=None, recent_window=None, esp32_value=None,
    )
    assert result.source == "unknown"
    assert np.isnan(result.floor)


# ---------- weights ----------

def test_weights_auto_normalized():
    """sum != 1.0 도 자동 정규화 — 결과 동일."""
    recent = _make_recent(std=0.1)
    r1 = estimate_noise_floor(
        baseline_var=1.0, recent_window=recent, baseline_weight=0.7, quiet_weight=0.3,
    )
    r2 = estimate_noise_floor(
        baseline_var=1.0, recent_window=recent, baseline_weight=7.0, quiet_weight=3.0,
    )
    assert r1.floor == pytest.approx(r2.floor)


def test_weights_sum_zero_raises():
    recent = _make_recent()
    with pytest.raises(ValueError, match=r"sum to >0"):
        estimate_noise_floor(
            baseline_var=0.5, recent_window=recent,
            baseline_weight=0.0, quiet_weight=0.0,
        )


def test_quiet_percentile_invalid_raises():
    with pytest.raises(ValueError, match=r"\[0, 100\]"):
        estimate_noise_floor(baseline_var=0.5, quiet_percentile=150.0)


# ---------- recent_window edge cases ----------

def test_recent_window_too_short_skipped():
    """T<2 → quiet 계산 skip → baseline_only fallback."""
    recent_short = np.array([[1.0, 2.0, 3.0]])  # shape (1, 3)
    result = estimate_noise_floor(
        baseline_var=0.5, recent_window=recent_short,
    )
    assert result.source == "ai_estimated_baseline_only"


def test_recent_window_3d_works():
    """3D mesh 입력 → axis=0 variance → percentile."""
    rng = np.random.default_rng(0)
    recent_3d = 1.0 + rng.normal(0, 0.1, size=(50, 28, 52))
    result = estimate_noise_floor(
        baseline_var=None, recent_window=recent_3d,
    )
    assert result.source == "ai_estimated_quiet_only"
    assert np.isfinite(result.floor)


def test_recent_window_empty_skipped():
    recent_empty = np.array([]).reshape(0, 5)
    result = estimate_noise_floor(
        baseline_var=0.5, recent_window=recent_empty,
    )
    assert result.source == "ai_estimated_baseline_only"
