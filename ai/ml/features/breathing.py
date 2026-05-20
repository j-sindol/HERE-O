"""M2 호흡 감지 전처리 및 특징 추출.

파이프라인:
  1. DC 제거
  2. 위상 언랩핑
  3. 버터워스 밴드패스 필터 (0.1~0.5Hz)
  4. 특징 추출 (FFT 피크, 통계값)
"""

from __future__ import annotations

import numpy as np
from scipy import signal
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..datasets.schema_input import CSIFrame

SAMPLE_RATE_HZ   = 20.0  # ESP32 CSI 실제 샘플링 주파수 (Hz)
SUBCARRIER_COUNT = 64

# 호흡 주파수 범위 (성인: 9~27 BPM = 0.15~0.45 Hz)
BREATH_LOW_HZ = 0.15   # Hz
BREATH_HIGH_HZ = 0.45  # Hz


# ---------- 전처리 ----------

def remove_dc(x: np.ndarray) -> np.ndarray:
    """DC 성분 제거 (각 서브캐리어별 평균 제거).

    Args:
        x: (n_frames, n_subcarriers)
    Returns:
        (n_frames, n_subcarriers)
    """
    return x - x.mean(axis=0, keepdims=True)


def unwrap_phase(phase: np.ndarray) -> np.ndarray:
    """위상 언랩핑 (-π~π 불연속 제거).

    Args:
        phase: (n_frames, n_subcarriers)
    Returns:
        (n_frames, n_subcarriers)
    """
    return np.unwrap(phase, axis=0)


def bandpass_filter(
    x: np.ndarray,
    fs: float = SAMPLE_RATE_HZ,  # 실제 샘플링 주파수를 반드시 전달
    low: float = BREATH_LOW_HZ,
    high: float = BREATH_HIGH_HZ,
    order: int = 4,
) -> np.ndarray:
    """버터워스 밴드패스 필터 (호흡 주파수 0.1~0.5Hz 통과).

    Args:
        x: (n_frames, n_subcarriers)
        fs: 샘플링 주파수 (Hz)
        low: 저역 차단 주파수
        high: 고역 차단 주파수
        order: 필터 차수
    Returns:
        (n_frames, n_subcarriers)
    """
    nyq = fs / 2.0
    sos = signal.butter(order, [low / nyq, high / nyq], btype="band", output="sos")
    return signal.sosfiltfilt(sos, x, axis=0)


def select_sensitive_subcarriers(
    x: np.ndarray,
    top_k: int = 10,
) -> np.ndarray:
    """분산이 큰 서브캐리어 선택 (호흡에 민감한 서브캐리어).

    Args:
        x: (n_frames, n_subcarriers) — 필터링된 신호
        top_k: 선택할 서브캐리어 수
    Returns:
        선택된 서브캐리어 인덱스 (top_k,)
    """
    variances = x.var(axis=0)
    return np.argsort(variances)[::-1][:top_k]


def preprocess(frames: list["CSIFrame"], fs: float = SAMPLE_RATE_HZ) -> dict[str, np.ndarray]:
    """CSIFrame 리스트 전처리 파이프라인.

    Returns:
        {
            "amp_filtered": (n_frames, 64),   진폭 밴드패스 필터링
            "phase_filtered": (n_frames, 64), 위상 언랩핑 + 밴드패스
            "sensitive_idx": (10,),           민감 서브캐리어 인덱스
        }
    """
    amp = np.array([f.amplitude for f in frames])     # (n_frames, 64)
    phase = np.array([f.phase for f in frames])       # (n_frames, 64)

    # 1. DC 제거
    amp = remove_dc(amp)
    phase = remove_dc(phase)

    # 2. 위상 언랩핑
    phase = unwrap_phase(phase)

    # 3. 밴드패스 필터
    amp_filtered = bandpass_filter(amp, fs=fs)
    phase_filtered = bandpass_filter(phase, fs=fs)

    # 4. 민감 서브캐리어 선택 (위상 기준)
    sensitive_idx = select_sensitive_subcarriers(phase_filtered)

    return {
        "amp_filtered": amp_filtered,
        "phase_filtered": phase_filtered,
        "sensitive_idx": sensitive_idx,
    }


# ---------- 특징 추출 ----------

def extract_fft_features(
    signal_1d: np.ndarray,
    fs: float = SAMPLE_RATE_HZ,
) -> dict[str, float]:
    """1D 신호에서 FFT 기반 특징 추출.

    Args:
        signal_1d: (n_frames,) — 단일 서브캐리어 시계열
        fs: 샘플링 주파수
    Returns:
        {
            "peak_freq": 호흡 대역 내 피크 주파수 (Hz),
            "peak_power": 피크 파워,
            "breath_power_ratio": 호흡 대역 파워 / 전체 파워,
            "estimated_bpm": 추정 BPM,
        }
    """
    n = len(signal_1d)
    freqs = np.fft.rfftfreq(n, d=1.0 / fs)
    fft_mag = np.abs(np.fft.rfft(signal_1d))

    # 호흡 대역 마스크
    breath_mask = (freqs >= BREATH_LOW_HZ) & (freqs <= BREATH_HIGH_HZ)

    if breath_mask.sum() == 0:
        return {
            "peak_freq": 0.0,
            "peak_power": 0.0,
            "breath_power_ratio": 0.0,
            "estimated_bpm": 0.0,
        }

    breath_power = (fft_mag[breath_mask] ** 2).sum()
    total_power = (fft_mag ** 2).sum() + 1e-10

    peak_idx = np.argmax(fft_mag[breath_mask])
    peak_freq = freqs[breath_mask][peak_idx]
    peak_power = fft_mag[breath_mask][peak_idx]

    return {
        "peak_freq": float(peak_freq),
        "peak_power": float(peak_power),
        "breath_power_ratio": float(breath_power / total_power),
        "estimated_bpm": float(peak_freq * 60.0),
    }


def extract_features(
    preprocessed: dict[str, np.ndarray],
    fs: float = SAMPLE_RATE_HZ,  # preprocess() 에 전달한 fs와 동일하게 설정
) -> np.ndarray:
    """전처리된 데이터에서 ML용 특징 벡터 추출.

    민감 서브캐리어 top-10 각각에서:
      - peak_freq, peak_power, breath_power_ratio (위상 기준)
      - 평균, 표준편차 (진폭 기준)

    총 특징 수: 10 × 5 = 50
    """
    phase_filtered = preprocessed["phase_filtered"]
    amp_filtered = preprocessed["amp_filtered"]
    sensitive_idx = preprocessed["sensitive_idx"]

    features = []
    for sc in sensitive_idx:
        fft_feat = extract_fft_features(phase_filtered[:, sc], fs=fs)
        features.extend([
            fft_feat["peak_freq"],
            fft_feat["peak_power"],
            fft_feat["breath_power_ratio"],
            float(amp_filtered[:, sc].mean()),
            float(amp_filtered[:, sc].std()),
        ])

    return np.array(features, dtype=np.float32)
