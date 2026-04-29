"""CSI feature 추출 프리미티브 (6 카테고리).

본 모듈은 학습/평가 결과를 포함하지 않는다. 입력 mutate 금지.
검증은 합성 신호·Mock fixture 기반 smoke/invariant 한정 — real CSI 성능 주장 금지.

카테고리:
    1. amplitude_statistics      — mean / var / skew / kurtosis (시간축)
    2. phase_diff_features       — 인접 subcarrier·frame 차분 통계 (2D only)
    3. bandpower                 — Welch PSD 기반 임의 band 적분 power
    4. breathing_band_features   — 호흡 대역(0.1~0.5Hz) peak freq / power / ratio
    5. cross_link_correlation    — subcarrier 쌍 Pearson correlation
    6. stability_features        — rolling variance + run-length below p25

extract_features(...): 위 6 함수의 표준 오케스트레이션.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from scipy import signal as sp_signal


# ---------- 1. amplitude statistics ----------

def amplitude_statistics(amplitude: np.ndarray) -> dict[str, np.ndarray]:
    """시간축(axis=0) amplitude 통계.

    Args:
        amplitude: shape (T,) or (T, S)
    Returns:
        {"mean", "var", "skew", "kurt"} — 각 () or (S,)
        분산이 0인 컬럼의 skew/kurt는 0으로 정의(degenerate fallback).
    """
    if amplitude.ndim not in (1, 2):
        raise ValueError(f"amplitude must be 1D or 2D, got {amplitude.ndim}D")
    a = np.asarray(amplitude, dtype=np.float64).copy()
    mean = a.mean(axis=0)
    var = a.var(axis=0, ddof=0)
    sigma = np.sqrt(var)
    centered = a - mean
    with np.errstate(invalid="ignore", divide="ignore"):
        m3 = (centered ** 3).mean(axis=0)
        m4 = (centered ** 4).mean(axis=0)
        skew = np.where(sigma > 0, m3 / np.where(sigma > 0, sigma ** 3, 1.0), 0.0)
        kurt = np.where(var > 0, m4 / np.where(var > 0, var ** 2, 1.0) - 3.0, 0.0)
    return {"mean": mean, "var": var, "skew": skew, "kurt": kurt}


# ---------- 2. phase diff features ----------

def phase_diff_features(phase: np.ndarray) -> dict[str, np.ndarray]:
    """위상 차분 통계 (2D 전용).

    인접 subcarrier 차분(axis=1) 및 인접 frame 차분(axis=0) 각각의 시간/축 평균·산포.
    사용 전 `sanitize_phase`로 unwrap 권장.

    Returns:
        {
            "subcarrier_diff_mean": (S-1,),    # 시간축 평균
            "subcarrier_diff_std":  (S-1,),    # 시간축 std (per pair)
            "frame_diff_rms":       (S,),      # 시간 차분의 RMS (per subcarrier)
            "frame_diff_std":       (S,),      # 시간 차분의 std
        }
    """
    if phase.ndim != 2:
        raise ValueError(f"phase must be 2D (T, S), got {phase.ndim}D")
    p = np.asarray(phase, dtype=np.float64).copy()
    T, S = p.shape
    if T < 2 or S < 2:
        raise ValueError(f"phase must be (T>=2, S>=2), got ({T}, {S})")
    sc_diff = p[:, 1:] - p[:, :-1]   # (T, S-1)
    fr_diff = p[1:] - p[:-1]         # (T-1, S)
    return {
        "subcarrier_diff_mean": sc_diff.mean(axis=0),
        "subcarrier_diff_std": sc_diff.std(axis=0, ddof=0),
        "frame_diff_rms": np.sqrt((fr_diff ** 2).mean(axis=0)),
        "frame_diff_std": fr_diff.std(axis=0, ddof=0),
    }


# ---------- 3. FFT/PSD bandpass power ----------

def _welch_psd(x: np.ndarray, fs: float) -> tuple[np.ndarray, np.ndarray]:
    """Welch PSD wrapper. nperseg auto = min(256, T). uniform freq spacing 보장."""
    nperseg = max(8, min(256, x.shape[0]))
    f, P = sp_signal.welch(x, fs=fs, axis=0, nperseg=nperseg)
    return f, P


def _validate_band(fs: float, band: tuple[float, float]) -> None:
    if fs <= 0:
        raise ValueError(f"fs must be positive, got {fs}")
    low, high = band
    if low <= 0 or high <= 0:
        raise ValueError(f"band must be positive, got ({low}, {high})")
    if low >= high:
        raise ValueError(f"low ({low}) must be < high ({high})")
    if high >= fs / 2.0:
        raise ValueError(f"high ({high}) must be < Nyquist ({fs / 2.0})")


def bandpower(
    x: np.ndarray,
    fs: float,
    band: tuple[float, float],
) -> np.ndarray:
    """Welch PSD 기반 band 내 power 적분.

    Args:
        x: shape (T,) or (T, S)
        fs: 샘플링 주파수 (Hz)
        band: (low_hz, high_hz) — 0 < low < high < fs/2

    Returns:
        () or (S,) — band power.  band 안에 freq bin이 없으면 0.
    """
    _validate_band(fs, band)
    if x.ndim not in (1, 2):
        raise ValueError(f"x must be 1D or 2D, got {x.ndim}D")
    arr = np.asarray(x, dtype=np.float64)  # read-only; welch는 입력을 변경하지 않음
    f, P = _welch_psd(arr, fs)
    low, high = band
    mask = (f >= low) & (f <= high)
    if not mask.any():
        return np.zeros(P.shape[1:] if P.ndim > 1 else ())
    df = float(f[1] - f[0])
    return P[mask].sum(axis=0) * df


# ---------- 4. breathing band ----------

def breathing_band_features(
    x: np.ndarray,
    fs: float,
    *,
    band: tuple[float, float] = (0.1, 0.5),
) -> dict[str, np.ndarray]:
    """호흡 대역 spectral peak / band power / ratio.

    Returns:
        {
            "peak_freq":         () or (S,)  — band 내 PSD argmax 주파수
            "peak_power":        () or (S,)  — 그 위치의 PSD 값
            "band_power_ratio":  () or (S,)  — band power / total power
        }
    band 안에 freq bin이 없으면 모두 0.
    """
    _validate_band(fs, band)
    if x.ndim not in (1, 2):
        raise ValueError(f"x must be 1D or 2D, got {x.ndim}D")
    arr = np.asarray(x, dtype=np.float64)
    f, P = _welch_psd(arr, fs)
    low, high = band
    mask = (f >= low) & (f <= high)
    if not mask.any():
        shape: tuple[int, ...] = () if P.ndim == 1 else P.shape[1:]
        z = np.zeros(shape)
        return {"peak_freq": z, "peak_power": z, "band_power_ratio": z}

    f_band = f[mask]
    P_band = P[mask]
    df = float(f[1] - f[0])

    if P.ndim == 1:
        peak_idx = int(np.argmax(P_band))
        peak_freq = np.array(f_band[peak_idx])
        peak_power = np.array(P_band[peak_idx])
    else:
        peak_idx = np.argmax(P_band, axis=0)
        peak_freq = f_band[peak_idx]
        peak_power = P_band[peak_idx, np.arange(P_band.shape[1])]

    band_power = P_band.sum(axis=0) * df
    total_power = P.sum(axis=0) * df
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = np.where(total_power > 0, band_power / np.where(total_power > 0, total_power, 1.0), 0.0)
    return {"peak_freq": peak_freq, "peak_power": peak_power, "band_power_ratio": ratio}


# ---------- 5. cross-link correlation ----------

def cross_link_correlation(
    x: np.ndarray,
    indices: list[tuple[int, int]] | None = None,
) -> np.ndarray:
    """서브캐리어(또는 채널) 쌍별 Pearson correlation.

    Args:
        x: shape (T, S)
        indices: 쌍 리스트 [(i, j), ...]. None이면 모든 (i, i+1) 인접 쌍.
    Returns:
        (n_pairs,) — degenerate(zero variance) 컬럼이 끼면 해당 corr=0.
    """
    if x.ndim != 2:
        raise ValueError(f"x must be 2D (T, S), got {x.ndim}D")
    arr = np.asarray(x, dtype=np.float64)
    T, S = arr.shape
    if T < 2:
        raise ValueError(f"need at least 2 frames, got T={T}")
    if S < 2:
        raise ValueError(f"need at least 2 subcarriers, got S={S}")
    if indices is None:
        indices = [(i, i + 1) for i in range(S - 1)]
    means = arr.mean(axis=0)
    stds = arr.std(axis=0, ddof=0)
    centered = arr - means
    out = np.empty(len(indices), dtype=np.float64)
    for k, (i, j) in enumerate(indices):
        if not (0 <= i < S and 0 <= j < S):
            raise ValueError(f"index out of range: ({i}, {j}) for S={S}")
        denom = stds[i] * stds[j]
        if denom == 0:
            out[k] = 0.0
        else:
            out[k] = float((centered[:, i] * centered[:, j]).mean() / denom)
    return out


# ---------- 6. stability metrics ----------

def stability_features(
    x: np.ndarray,
    *,
    rolling_window: int = 16,
) -> dict[str, np.ndarray]:
    """안정성 지표.

    - rolling_var_mean: 시간축 rolling variance의 평균 (낮을수록 안정)
    - avg_run_length_below_p25: 신호 ≤ 자기 25-percentile 인 구간의 평균 run-length
                                (정적 stretch heuristic)
    Args:
        x: shape (T,) or (T, S)
        rolling_window: 윈도 길이 (>= 2, T 이하)
    """
    if x.ndim not in (1, 2):
        raise ValueError(f"x must be 1D or 2D, got {x.ndim}D")
    if rolling_window < 2:
        raise ValueError(f"rolling_window must be >= 2, got {rolling_window}")
    arr = np.asarray(x, dtype=np.float64).copy()
    if arr.shape[0] < rolling_window:
        raise ValueError(
            f"sequence too short ({arr.shape[0]}) for rolling_window {rolling_window}"
        )

    is_1d = arr.ndim == 1
    work = arr[:, None] if is_1d else arr
    win = rolling_window

    # rolling variance via sliding_window_view
    windows = sliding_window_view(work, window_shape=win, axis=0)  # (T-win+1, S, win)
    rolling_vars = windows.var(axis=2, ddof=0)                      # (T-win+1, S)
    rolling_var_mean = rolling_vars.mean(axis=0)                    # (S,)

    # avg run-length where col <= p25 (per column)
    p25 = np.percentile(work, 25, axis=0)
    below = work <= p25
    S = work.shape[1]
    avg_run = np.empty(S, dtype=np.float64)
    for j in range(S):
        avg_run[j] = _avg_true_run_length(below[:, j])

    if is_1d:
        return {
            "rolling_var_mean": rolling_var_mean[0],
            "avg_run_length_below_p25": avg_run[0],
        }
    return {
        "rolling_var_mean": rolling_var_mean,
        "avg_run_length_below_p25": avg_run,
    }


def _avg_true_run_length(mask: np.ndarray) -> float:
    if mask.size == 0:
        return 0.0
    runs: list[int] = []
    cur = 0
    for v in mask:
        if v:
            cur += 1
        elif cur > 0:
            runs.append(cur)
            cur = 0
    if cur > 0:
        runs.append(cur)
    return float(np.mean(runs)) if runs else 0.0


# ---------- orchestration ----------

def extract_features(
    amplitude: np.ndarray,
    phase: np.ndarray | None = None,
    *,
    fs: float,
    breathing_band: tuple[float, float] = (0.1, 0.5),
    psd_bands: list[tuple[float, float]] | None = None,
    rolling_window: int = 16,
) -> dict[str, Any]:
    """6 카테고리 feature 추출 표준 오케스트레이션.

    본 함수는 학습/평가를 수행하지 않는다. 결과 dict를 반환할 뿐이며
    real CSI 성능 주장에 사용 금지.

    Returns:
        {
            "amplitude_stats": {...},
            "phase_diff": {...}                 # phase 인자 제공 시
            "bandpower": {"<lo>-<hi>": value}   # psd_bands 제공 시
            "breathing": {...},
            "cross_link_corr": np.ndarray       # 2D + S>=2 일 때
            "stability": {...},
        }
    """
    if amplitude.ndim not in (1, 2):
        raise ValueError(f"amplitude must be 1D or 2D, got {amplitude.ndim}D")
    if fs <= 0:
        raise ValueError(f"fs must be positive, got {fs}")

    amp = np.asarray(amplitude, dtype=np.float64).copy()
    out: dict[str, Any] = {"amplitude_stats": amplitude_statistics(amp)}

    if phase is not None:
        ph = np.asarray(phase, dtype=np.float64)
        if ph.shape != amp.shape:
            raise ValueError(f"phase shape {ph.shape} != amplitude shape {amp.shape}")
        if ph.ndim == 2 and ph.shape[1] >= 2 and ph.shape[0] >= 2:
            out["phase_diff"] = phase_diff_features(ph)

    if psd_bands:
        out["bandpower"] = {f"{lo}-{hi}": bandpower(amp, fs=fs, band=(lo, hi)) for lo, hi in psd_bands}

    out["breathing"] = breathing_band_features(amp, fs=fs, band=breathing_band)

    if amp.ndim == 2 and amp.shape[1] >= 2 and amp.shape[0] >= 2:
        out["cross_link_corr"] = cross_link_correlation(amp)

    win = min(rolling_window, amp.shape[0])
    if win >= 2:
        out["stability"] = stability_features(amp, rolling_window=win)

    return out
