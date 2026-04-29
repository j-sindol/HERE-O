"""Mock vs Real CSI 비교 metric 산출.

7 지표 (reviewer 합의):
  - amplitude mean/std
  - peak-to-peak (range)
  - FFT dominant frequency
  - breathing band power (0.1~0.5Hz)
  - autocorrelation lag-1
  - subcarrier correlation (off-diag mean)
  - packet interval jitter (mean / std / cv)

입력 통일: amplitude matrix shape (T, S), timestamps (T,) seconds, sample_rate_hz.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

BREATHING_BAND_HZ = (0.1, 0.5)


@dataclass(frozen=True)
class CsiMetrics:
    """한 세션의 7 비교 지표."""

    n_frames: int
    n_subcarriers: int
    sample_rate_hz: float

    amp_mean: float
    amp_std: float
    amp_range: float       # peak-to-peak

    fft_dominant_hz: float          # mean(amp,axis=1) FFT의 주파수 peak
    breathing_band_power: float     # 0.1~0.5Hz 대역 power 합 / 전체 power 비율
    autocorr_lag1: float            # (mean amp signal) lag-1 자기상관
    subcarrier_corr_mean: float     # subcarrier×subcarrier corr off-diag 평균

    packet_interval_mean_sec: float
    packet_interval_std_sec: float
    packet_interval_cv: float       # std/mean — 0=완벽 주기, 1=불규칙

    def to_dict(self) -> dict:
        return asdict(self)


def compute_metrics(
    amplitude: np.ndarray,
    timestamps_sec: np.ndarray,
    sample_rate_hz: float | None = None,
) -> CsiMetrics:
    """Compute 7 axis comparison metrics.

    Args:
        amplitude: (T, S) amplitude matrix. 0-padding subcarrier도 그대로 포함.
        timestamps_sec: (T,) UNIX or relative seconds.
        sample_rate_hz: None이면 timestamps에서 추정.
    """
    if amplitude.ndim != 2:
        raise ValueError(f"amplitude must be 2D (T, S), got shape {amplitude.shape}")
    T, S = amplitude.shape

    if sample_rate_hz is None:
        if len(timestamps_sec) < 2:
            sample_rate_hz = 0.0
        else:
            dt = float(np.median(np.diff(timestamps_sec)))
            sample_rate_hz = 1.0 / dt if dt > 0 else 0.0

    # 1) amplitude 통계
    amp_mean = float(amplitude.mean())
    amp_std = float(amplitude.std())
    amp_range = float(amplitude.max() - amplitude.min())

    # 2) 시간축 신호: 0-패딩 영향 줄이기 위해 std>0인 subcarrier만 평균
    sub_std = amplitude.std(axis=0)
    active = sub_std > 1e-9
    if active.any():
        signal = amplitude[:, active].mean(axis=1)
    else:
        signal = amplitude.mean(axis=1)
    signal = signal - signal.mean()

    # 3) FFT dominant freq + breathing band power
    if sample_rate_hz > 0 and len(signal) > 4:
        freqs = np.fft.rfftfreq(len(signal), d=1.0 / sample_rate_hz)
        spec = np.abs(np.fft.rfft(signal))
        spec[0] = 0.0  # DC drop
        if spec.sum() > 0:
            fft_dominant_hz = float(freqs[int(np.argmax(spec))])
            band_mask = (freqs >= BREATHING_BAND_HZ[0]) & (freqs <= BREATHING_BAND_HZ[1])
            breathing_power = float(spec[band_mask].sum() / spec.sum())
        else:
            fft_dominant_hz = 0.0
            breathing_power = 0.0
    else:
        fft_dominant_hz = 0.0
        breathing_power = 0.0

    # 4) autocorr lag-1
    if len(signal) > 1 and signal.std() > 0:
        autocorr_lag1 = float(np.corrcoef(signal[:-1], signal[1:])[0, 1])
    else:
        autocorr_lag1 = 0.0

    # 5) subcarrier correlation (active subcarriers만)
    if active.sum() >= 2:
        active_amp = amplitude[:, active]  # (T, S_active)
        # corrcoef expects rows = vars → transpose
        corr = np.corrcoef(active_amp.T)
        # off-diagonal mean (numerical safety)
        n = corr.shape[0]
        if n >= 2:
            mask = ~np.eye(n, dtype=bool)
            off = corr[mask]
            off = off[np.isfinite(off)]
            subcarrier_corr_mean = float(off.mean()) if off.size else 0.0
        else:
            subcarrier_corr_mean = 0.0
    else:
        subcarrier_corr_mean = 0.0

    # 6) packet interval jitter
    if len(timestamps_sec) >= 2:
        intervals = np.diff(timestamps_sec)
        pi_mean = float(intervals.mean())
        pi_std = float(intervals.std())
        pi_cv = pi_std / pi_mean if pi_mean > 0 else 0.0
    else:
        pi_mean = pi_std = pi_cv = 0.0

    return CsiMetrics(
        n_frames=T,
        n_subcarriers=S,
        sample_rate_hz=sample_rate_hz,
        amp_mean=amp_mean,
        amp_std=amp_std,
        amp_range=amp_range,
        fft_dominant_hz=fft_dominant_hz,
        breathing_band_power=breathing_power,
        autocorr_lag1=autocorr_lag1,
        subcarrier_corr_mean=subcarrier_corr_mean,
        packet_interval_mean_sec=pi_mean,
        packet_interval_std_sec=pi_std,
        packet_interval_cv=pi_cv,
    )


__all__ = ["CsiMetrics", "compute_metrics", "BREATHING_BAND_HZ"]
