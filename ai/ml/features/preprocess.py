"""CSI window 전처리 프리미티브.

본 모듈은 학습/평가 결과를 포함하지 않는다. 입력 mutate 금지.
M2 호흡 전용 전처리(breathing.py)와 별개로,
신호 위생(NaN 보간 / 스파이크 억제), 샘플링 정규화(uniform grid),
일반 Butterworth 밴드패스, 위상 정상화를 제공한다.

timestamp는 단조 증가를 전제하며, 비단조 입력은 보간하지 않고 예외를 발생시킨다.
"""

from __future__ import annotations

import numpy as np
from scipy import signal as sp_signal


_MAD_TO_SIGMA = 1.4826  # 정규분포 가정 하 MAD → σ 변환 상수


def remove_temporal_mean(amplitude: np.ndarray) -> np.ndarray:
    """시간축(axis=0) 평균을 제거한 사본을 반환한다.

    Args:
        amplitude: shape (T,) 또는 (T, S)

    Returns:
        입력과 동일 shape의 새 배열 (입력은 mutate 되지 않음)
    """
    if amplitude.ndim not in (1, 2):
        raise ValueError(f"amplitude must be 1D or 2D, got {amplitude.ndim}D")
    a = np.asarray(amplitude, dtype=np.float64).copy()
    return a - a.mean(axis=0, keepdims=True)


def sanitize_phase(phase: np.ndarray) -> np.ndarray:
    """위상 정상화: subcarrier axis unwrap + 선형 추세 제거.

    CSI phase의 subcarrier-축 wrap(±π 경계)을 푼 뒤, CFO/STO에 의한
    subcarrier 인덱스 방향 1차 추세를 최소제곱으로 추정해 제거한다.

    - 1D 입력 (S,): 단일 frame의 subcarrier vector로 간주.
      np.unwrap → linear detrend.
    - 2D 입력 (T, S): frame별로 axis=1 unwrap → row별 linear detrend.

    Args:
        phase: shape (S,) 또는 (T, S)
    """
    if phase.ndim not in (1, 2):
        raise ValueError(f"phase must be 1D or 2D, got {phase.ndim}D")
    p = np.asarray(phase, dtype=np.float64).copy()

    if p.ndim == 1:
        if p.size < 2:
            return p
        p = np.unwrap(p)
        idx = np.arange(p.size, dtype=np.float64)
        idx_mean = idx.mean()
        idx_centered = idx - idx_mean
        denom = (idx_centered ** 2).sum()
        slope = (idx_centered * (p - p.mean())).sum() / denom
        intercept = p.mean() - slope * idx_mean
        return p - (slope * idx + intercept)

    # 2D (T, S)
    if p.shape[1] < 2:
        return p
    p = np.unwrap(p, axis=1)
    S = p.shape[1]
    sc = np.arange(S, dtype=np.float64)
    sc_mean = sc.mean()
    sc_centered = sc - sc_mean
    denom = (sc_centered ** 2).sum()
    p_mean = p.mean(axis=1, keepdims=True)
    slope = ((sc_centered[None, :]) * (p - p_mean)).sum(axis=1, keepdims=True) / denom
    intercept = p_mean - slope * sc_mean
    trend = slope * sc[None, :] + intercept
    return p - trend


def hampel_filter(
    x: np.ndarray,
    window_size: int = 7,
    n_sigmas: float = 3.0,
) -> np.ndarray:
    """Hampel 필터 (시간축 axis=0). 이상치를 윈도 중앙값으로 대체한 사본 반환.

    MAD가 0인 평탄 구간 fallback: window 내 분산이 0임에도 center가 median과
    다르면(= 단발 spike) median으로 대체한다. 표준 Hampel(MAD==0이면 통과)은
    평탄 신호의 spike를 놓치므로, 본 구현은 fallback을 추가한다.

    시퀀스 길이가 window_size 미만이면 입력 사본을 그대로 반환한다.

    Args:
        x: shape (T,) 또는 (T, S)
        window_size: 홀수, 3 이상
        n_sigmas: 임계 기준 (MAD → σ 환산 후 배수)
    """
    if window_size < 3 or window_size % 2 == 0:
        raise ValueError(f"window_size must be odd integer >= 3, got {window_size}")
    if n_sigmas <= 0:
        raise ValueError(f"n_sigmas must be positive, got {n_sigmas}")
    arr = np.asarray(x, dtype=np.float64).copy()
    if arr.ndim not in (1, 2):
        raise ValueError(f"x must be 1D or 2D, got {arr.ndim}D")
    if arr.shape[0] < window_size:
        return arr

    is_1d = arr.ndim == 1
    work = arr[:, None] if is_1d else arr
    T = work.shape[0]
    half = window_size // 2
    out = work.copy()
    for t in range(half, T - half):
        window = work[t - half : t + half + 1]
        med = np.median(window, axis=0)
        mad = np.median(np.abs(window - med[None, :]), axis=0)
        threshold = n_sigmas * _MAD_TO_SIGMA * mad
        center = work[t]
        diff = np.abs(center - med)
        # MAD==0 fallback: 평탄 구간에서 center≠median이면 spike로 간주
        replace = np.where(mad > 0, diff > threshold, diff > 0)
        out[t] = np.where(replace, med, center)
    return out[:, 0] if is_1d else out


def butter_bandpass_filter(
    x: np.ndarray,
    fs: float,
    low_hz: float,
    high_hz: float,
    order: int = 4,
) -> np.ndarray:
    """Butterworth 밴드패스 (sosfiltfilt, zero-phase).

    fs/low_hz/high_hz 유효성을 검증한다. 시퀀스가 너무 짧아
    sosfiltfilt 패딩을 만족하지 못하면 입력 사본을 그대로 반환한다.
    """
    if fs <= 0:
        raise ValueError(f"fs must be positive, got {fs}")
    if low_hz <= 0 or high_hz <= 0:
        raise ValueError(
            f"low_hz and high_hz must be positive, got low={low_hz}, high={high_hz}"
        )
    if low_hz >= high_hz:
        raise ValueError(f"low_hz ({low_hz}) must be < high_hz ({high_hz})")
    nyq = fs / 2.0
    if high_hz >= nyq:
        raise ValueError(f"high_hz ({high_hz}) must be < Nyquist ({nyq})")

    arr = np.asarray(x, dtype=np.float64).copy()
    sos = sp_signal.butter(
        order, [low_hz / nyq, high_hz / nyq], btype="band", output="sos"
    )
    try:
        return sp_signal.sosfiltfilt(sos, arr, axis=0)
    except ValueError:
        # 시퀀스가 sosfiltfilt 기본 padlen 보다 짧음 → 미적용 사본 반환
        return arr


def interpolate_missing(x: np.ndarray, *, axis: int = 0) -> np.ndarray:
    """NaN을 선형 보간한 사본 반환. 1D 또는 2D(axis=0)만 지원.

    edge NaN은 가장 가까운 valid 값으로 채운다(np.interp 기본 동작).
    전부 NaN인 시퀀스는 그대로 둔다.
    """
    arr = np.asarray(x, dtype=np.float64).copy()
    if arr.ndim == 1:
        _interp_1d_inplace(arr)
        return arr
    if arr.ndim == 2:
        if axis != 0:
            raise ValueError(f"only axis=0 supported for 2D arrays, got axis={axis}")
        for j in range(arr.shape[1]):
            _interp_1d_inplace(arr[:, j])
        return arr
    raise ValueError(f"x must be 1D or 2D, got {arr.ndim}D")


def _interp_1d_inplace(v: np.ndarray) -> None:
    mask = np.isnan(v)
    if not mask.any() or mask.all():
        return
    idx = np.arange(v.size)
    valid = ~mask
    v[mask] = np.interp(idx[mask], idx[valid], v[valid])


def resample_uniform(
    timestamps_ms: np.ndarray,
    values: np.ndarray,
    target_hz: float,
) -> tuple[np.ndarray, np.ndarray]:
    """비균일 샘플 → 균일 그리드 선형 보간.

    timestamps_ms는 단조 증가(strictly increasing)를 전제한다.
    그렇지 않으면 ValueError. 외삽은 하지 않는다(끝점 클립).

    Returns:
        (new_timestamps_ms, resampled_values)
    """
    if target_hz <= 0:
        raise ValueError(f"target_hz must be positive, got {target_hz}")
    ts = np.asarray(timestamps_ms, dtype=np.float64)
    if ts.ndim != 1:
        raise ValueError(f"timestamps_ms must be 1D, got {ts.ndim}D")
    vals = np.asarray(values, dtype=np.float64)
    if vals.shape[0] != ts.size:
        raise ValueError(
            f"timestamps length ({ts.size}) != values length ({vals.shape[0]})"
        )
    if ts.size < 2:
        raise ValueError("need at least 2 samples to resample")
    if not np.all(np.diff(ts) > 0):
        raise ValueError("timestamps_ms must be strictly increasing")

    period_ms = 1000.0 / target_hz
    t0, t1 = float(ts[0]), float(ts[-1])
    new_ts = np.arange(t0, t1 + period_ms / 2.0, period_ms)
    if new_ts.size > 0 and new_ts[-1] > t1:
        new_ts = new_ts[:-1]
    if vals.ndim == 1:
        new_vals = np.interp(new_ts, ts, vals)
    elif vals.ndim == 2:
        new_vals = np.empty((new_ts.size, vals.shape[1]), dtype=np.float64)
        for j in range(vals.shape[1]):
            new_vals[:, j] = np.interp(new_ts, ts, vals[:, j])
    else:
        raise ValueError(f"values must be 1D or 2D, got {vals.ndim}D")
    return new_ts, new_vals


def preprocess_csi_window(
    amplitude: np.ndarray,
    phase: np.ndarray | None = None,
    *,
    fs: float,
    timestamps_ms: np.ndarray | None = None,
    target_hz: float | None = None,
    bandpass: tuple[float, float] | None = None,
    hampel_window: int = 7,
    hampel_sigmas: float = 3.0,
) -> dict[str, np.ndarray]:
    """CSI window 표준 전처리 파이프라인.

    1. (옵션) timestamps_ms + target_hz 제공 시 uniform grid resample
    2. NaN 선형 보간
    3. Hampel 필터 (시간축 이상치 억제)
    4. amplitude: 시간축 평균 제거 / phase: sanitize_phase
    5. (옵션) Butterworth 밴드패스

    Returns:
        {"amplitude": ..., ["phase": ...], ["timestamps_ms": ...]}
    """
    amp = np.asarray(amplitude, dtype=np.float64).copy()
    ph = np.asarray(phase, dtype=np.float64).copy() if phase is not None else None

    out_ts: np.ndarray | None = None
    if timestamps_ms is not None and target_hz is not None:
        out_ts, amp = resample_uniform(timestamps_ms, amp, target_hz)
        if ph is not None:
            _, ph = resample_uniform(timestamps_ms, ph, target_hz)
        fs = float(target_hz)

    amp = interpolate_missing(amp, axis=0)
    if ph is not None:
        ph = interpolate_missing(ph, axis=0)

    amp = hampel_filter(amp, window_size=hampel_window, n_sigmas=hampel_sigmas)
    if ph is not None:
        ph = hampel_filter(ph, window_size=hampel_window, n_sigmas=hampel_sigmas)

    amp = remove_temporal_mean(amp)
    if ph is not None:
        ph = sanitize_phase(ph)

    if bandpass is not None:
        low_hz, high_hz = bandpass
        amp = butter_bandpass_filter(amp, fs=fs, low_hz=low_hz, high_hz=high_hz)
        if ph is not None:
            ph = butter_bandpass_filter(ph, fs=fs, low_hz=low_hz, high_hz=high_hz)

    result: dict[str, np.ndarray] = {"amplitude": amp}
    if ph is not None:
        result["phase"] = ph
    if out_ts is not None:
        result["timestamps_ms"] = out_ts
    return result
