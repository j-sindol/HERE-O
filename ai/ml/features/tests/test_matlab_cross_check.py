"""MATLAB pwelch reference vs Python(scipy + extract.py) cross-check.

본 테스트는 학습/평가 결과를 보고하지 않는다.
합성 sine 기반 reference 계산의 수치 정합성만 검증한다 — real CSI / 모델 성능 주장 X.

흐름:
    1차 commit: 본 테스트 + matlab_validate.m. reference.json 부재 시 skip.
    본인이 MATLAB Online Basic 에서 .m 1회 실행 → JSON 생성.
    2차 commit: matlab_validate_reference.json 추가 → 본 테스트 skip 해제 후 PASS 확인.

Welch 파라미터는 .m 과 1:1 매칭:
    - fs / n / target / segment_length / noverlap / nfft 동일
    - window: 양쪽 모두 symmetric hamming (Python 은 np.hamming(L) 배열을
      scipy.signal.welch 에 그대로 전달 — 문자열 'hamming' 사용 금지).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from scipy import signal as sp_signal

from ml.features.extract import breathing_band_features


REFERENCE_PATH = (
    Path(__file__).resolve().parents[2] / "tools" / "matlab_validate_reference.json"
)
REL_TOL = 0.05  # band_power < 5% 차이


@pytest.fixture(scope="module")
def matlab_reference() -> dict:
    if not REFERENCE_PATH.exists():
        pytest.skip(
            f"MATLAB reference 미생성 ({REFERENCE_PATH.name}) — "
            "matlab_validate.m 을 MATLAB Online Basic 에서 1회 실행 후 commit 필요"
        )
    return json.loads(REFERENCE_PATH.read_text(encoding="utf-8"))


def _synthetic_sine(fs: float, n: int, target: float) -> np.ndarray:
    t = np.arange(n, dtype=np.float64) / fs
    return np.sin(2 * np.pi * target * t)


def _scipy_welch_matched(x: np.ndarray, ref: dict) -> tuple[np.ndarray, np.ndarray]:
    """MATLAB pwelch 와 동일 파라미터 (symmetric hamming 배열 직접 전달)."""
    w = ref["welch"]
    segment_length = w["segment_length"]
    window = np.hamming(segment_length)  # symmetric — MATLAB hamming(L) 매칭
    return sp_signal.welch(
        x,
        fs=ref["fs"],
        window=window,
        nperseg=segment_length,
        noverlap=w["noverlap"],
        nfft=w["nfft"],
    )


def test_scipy_welch_band_power_matches_matlab_within_5pct(matlab_reference: dict):
    """scipy.signal.welch + symmetric hamming → MATLAB band_power_rect 와 < 5%."""
    ref = matlab_reference
    x = _synthetic_sine(ref["fs"], ref["n_samples"], ref["target_freq_hz"])
    f, pxx = _scipy_welch_matched(x, ref)
    mask = (f >= ref["band_low_hz"]) & (f <= ref["band_high_hz"])
    df = float(f[1] - f[0])
    band_power_rect = float(pxx[mask].sum() * df)
    target = float(ref["band_power_rect"])
    rel = abs(band_power_rect - target) / max(abs(target), 1e-12)
    assert rel < REL_TOL, (
        f"band_power_rect rel diff {rel:.4%} >= {REL_TOL:.0%} "
        f"(matlab={target:.6f}, python={band_power_rect:.6f})"
    )


def test_scipy_welch_peak_freq_matches_matlab_exact_bin(matlab_reference: dict):
    """동일 파라미터 + symmetric hamming → peak_freq 같은 bin (≈ df 이내)."""
    ref = matlab_reference
    x = _synthetic_sine(ref["fs"], ref["n_samples"], ref["target_freq_hz"])
    f, pxx = _scipy_welch_matched(x, ref)
    mask = (f >= ref["band_low_hz"]) & (f <= ref["band_high_hz"])
    f_band = f[mask]
    pxx_band = pxx[mask]
    py_peak = float(f_band[np.argmax(pxx_band)])
    matlab_peak = float(ref["peak_freq_hz"])
    df = float(f[1] - f[0])
    assert abs(py_peak - matlab_peak) <= df + 1e-9, (
        f"peak_freq mismatch: matlab={matlab_peak} python={py_peak} (df={df})"
    )


def test_extract_breathing_band_peak_freq_matches_matlab(matlab_reference: dict):
    """3-2 extract.breathing_band_features 결과의 peak_freq 도 MATLAB reference 와 동일 bin.

    extract.py 는 default Hann window 를 쓰지만 합성 sine 의 경우 peak 는
    window 와 무관하게 동일 freq bin 에 위치해야 한다(window 는 누설/진폭만 변경).
    허용 오차는 freq 해상도(df = fs / nfft) 1bin.
    """
    ref = matlab_reference
    x = _synthetic_sine(ref["fs"], ref["n_samples"], ref["target_freq_hz"])
    out = breathing_band_features(
        x, fs=ref["fs"], band=(ref["band_low_hz"], ref["band_high_hz"])
    )
    extract_peak = float(out["peak_freq"])
    matlab_peak = float(ref["peak_freq_hz"])
    df = ref["fs"] / ref["welch"]["nfft"]
    assert abs(extract_peak - matlab_peak) <= df + 1e-9, (
        f"extract.breathing_band_features peak_freq mismatch: "
        f"matlab={matlab_peak} extract={extract_peak} (df={df})"
    )


def test_reference_schema_keys_present(matlab_reference: dict):
    """reference.json 필수 키 존재 확인 — 다음 task 에서 schema drift 방지."""
    required_top = {
        "runtime", "fs", "n_samples", "target_freq_hz", "welch",
        "band_low_hz", "band_high_hz",
        "peak_freq_hz", "peak_power", "band_power_rect", "band_power_trap",
    }
    missing = required_top - set(matlab_reference.keys())
    assert not missing, f"reference.json missing keys: {missing}"
    welch_required = {"window", "segment_length", "noverlap", "nfft"}
    missing_welch = welch_required - set(matlab_reference["welch"].keys())
    assert not missing_welch, f"reference.json welch missing keys: {missing_welch}"
