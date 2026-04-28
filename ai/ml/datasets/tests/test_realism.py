"""Realism benchmark 모듈 단위 테스트 (Task 2-3.1).

스코프:
  - metrics 함수가 정상 dict/CsiMetrics 반환
  - 빈 입력 / 단일 subcarrier 등 경계값
  - mock vs nist scale 차이를 metrics가 명확히 구분
실 데이터 의존성은 최소화 — 외부 zip 풀려있을 때만 수행되는 항목은 skip.
"""

from __future__ import annotations

import numpy as np
import pytest

from ml.datasets.mock_generator import MockCSIGenerator
from ml.datasets.realism import EXTERNAL_DATA_ROOT
from ml.datasets.realism.metrics import (
    BREATHING_BAND_HZ,
    CsiMetrics,
    compute_metrics,
)


# ---------- compute_metrics 단위 ----------

class TestComputeMetrics:
    def test_returns_csi_metrics(self):
        amp = np.random.default_rng(0).normal(1.0, 0.05, (200, 64))
        ts = np.arange(200) / 20.0
        m = compute_metrics(amp, ts)
        assert isinstance(m, CsiMetrics)
        assert m.n_frames == 200
        assert m.n_subcarriers == 64
        assert abs(m.sample_rate_hz - 20.0) < 1e-6

    def test_shape_validation(self):
        with pytest.raises(ValueError, match="2D"):
            compute_metrics(np.zeros(100), np.arange(100))

    def test_packet_interval_cv_zero_for_uniform_grid(self):
        amp = np.zeros((50, 4))
        ts = np.arange(50) * 0.1  # 정확히 10Hz
        m = compute_metrics(amp, ts)
        assert m.packet_interval_cv == pytest.approx(0.0, abs=1e-9)

    def test_packet_interval_cv_positive_for_jittered(self):
        rng = np.random.default_rng(1)
        ts = np.cumsum(0.1 + rng.normal(0, 0.02, 50))
        m = compute_metrics(np.zeros((50, 4)), ts)
        assert m.packet_interval_cv > 0.05

    def test_breathing_band_power_matches_sinusoid(self):
        # 0.25Hz sinusoid → 호흡 대역 power 비율 dominant
        fs = 20.0
        n = 800  # 40s, 충분히 긴
        t = np.arange(n) / fs
        signal = np.sin(2 * np.pi * 0.25 * t)
        amp = np.tile(signal[:, None], (1, 8))
        m = compute_metrics(amp, t)
        assert BREATHING_BAND_HZ[0] <= m.fft_dominant_hz <= BREATHING_BAND_HZ[1]
        assert m.breathing_band_power > 0.5  # 대부분 호흡 대역에 집중

    def test_subcarrier_correlation_high_for_replicated(self):
        # 모든 subcarrier가 동일 신호 → corr ≈ 1
        rng = np.random.default_rng(0)
        t = np.arange(200) / 20.0
        sig = rng.normal(1.0, 0.1, 200)
        amp = np.tile(sig[:, None], (1, 16))
        m = compute_metrics(amp, t)
        assert m.subcarrier_corr_mean > 0.95

    def test_subcarrier_correlation_low_for_independent(self):
        # 완전 독립 IID → corr ≈ 0
        rng = np.random.default_rng(0)
        amp = rng.normal(1.0, 0.1, (400, 16))
        t = np.arange(400) / 20.0
        m = compute_metrics(amp, t)
        assert abs(m.subcarrier_corr_mean) < 0.1


# ---------- mock vs (theoretical real-like) gap 검증 ----------

class TestMockVsRealishGap:
    """compute_metrics가 mock 출력과 'real-like' 합성 출력의 핵심 gap을 구분하는지."""

    def _mock_breathing_metrics(self):
        gen = MockCSIGenerator(sample_rate_hz=10.0, seed=42)
        frames = gen.generate("breathing", n_frames=600)
        amp = np.array([f.amplitude for f in frames])
        ts = np.array([f.timestamp_ms for f in frames]) / 1000.0
        return compute_metrics(amp, ts - ts[0])

    def test_mock_breathing_has_zero_packet_jitter(self):
        # Mock는 timestamp ms 정수 변환 시 ~1ns 단위 round-off만 존재 → 사실상 0.
        # 실 데이터의 CV (NIST 0.22, HF 0.08) 대비 4~5 자릿수 작음.
        m = self._mock_breathing_metrics()
        assert m.packet_interval_cv < 1e-3

    def test_mock_breathing_low_subcarrier_corr(self):
        # mock은 subcarrier별 독립 noise → corr 작음
        m = self._mock_breathing_metrics()
        assert abs(m.subcarrier_corr_mean) < 0.1

    def test_mock_breathing_dominant_freq_in_band(self):
        m = self._mock_breathing_metrics()
        assert BREATHING_BAND_HZ[0] <= m.fft_dominant_hz <= BREATHING_BAND_HZ[1]


# ---------- NIST loader 통합 (raw 데이터 있을 때만) ----------

NIST_SAMPLE = (
    EXTERNAL_DATA_ROOT
    / "nist_breathesmart"
    / "extracted_sample"
    / "BreathingPattern1"
)


@pytest.mark.skipif(
    not NIST_SAMPLE.exists(), reason="NIST sample not extracted (data/external/...)"
)
class TestNistIntegration:
    def test_load_first_session(self):
        from ml.datasets.realism.nist_loader import first_session_under

        sess = first_session_under(NIST_SAMPLE)
        assert sess.amplitude.ndim == 2
        assert sess.amplitude.shape[0] == sess.timestamps_sec.shape[0]
        assert 8.0 < sess.sample_rate_hz < 12.0  # 10Hz target
        # NIST BreathingPattern1 / config0001 ground truth bpm=25 → 0.417Hz
        assert abs(sess.meta.breathing_freq_hz - 25 / 60.0) < 1e-6

    def test_nist_amplitude_scale_distinct_from_mock(self):
        from ml.datasets.realism.nist_loader import first_session_under

        sess = first_session_under(NIST_SAMPLE)
        m_real = compute_metrics(
            sess.amplitude, sess.timestamps_sec - sess.timestamps_sec[0]
        )
        # NIST raw amplitude는 1.0 normalized mock보다 훨씬 큼 (수십 단위)
        assert m_real.amp_mean > 5.0

    def test_nist_packet_jitter_is_nonzero(self):
        from ml.datasets.realism.nist_loader import first_session_under

        sess = first_session_under(NIST_SAMPLE)
        m_real = compute_metrics(
            sess.amplitude, sess.timestamps_sec - sess.timestamps_sec[0]
        )
        # 실제 측정은 약간의 jitter 있음 (mock=0과 구분됨)
        assert m_real.packet_interval_cv > 0.01


# ---------- HF loader 단위 (raw 데이터 있을 때만) ----------

HF_SAMPLE_DIR = (
    EXTERNAL_DATA_ROOT
    / "hf_wifi_csi"
    / "id_person_01_label_00_test_01"
)


@pytest.mark.skipif(
    not (HF_SAMPLE_DIR.exists() and any(HF_SAMPLE_DIR.glob("*.data"))),
    reason="HF sample not downloaded",
)
class TestHfIntegration:
    def test_load_session_returns_64_subcarrier_amplitude(self):
        from ml.datasets.realism.hf_loader import load_hf_session

        files = sorted(HF_SAMPLE_DIR.glob("*.data"))
        sess = load_hf_session(files[0], label="hf_test")
        assert sess.amplitude.ndim == 2
        # ESP-IDF HT20 = 128 int / 2 = 64 complex subcarrier
        assert sess.amplitude.shape[1] == 64

    def test_hf_subcarrier_corr_higher_than_mock(self):
        from ml.datasets.realism.hf_loader import load_hf_session

        files = sorted(HF_SAMPLE_DIR.glob("*.data"))
        sess = load_hf_session(files[0], label="hf_test")
        m_real = compute_metrics(sess.amplitude, sess.timestamps_sec)
        # mock subcarrier_corr ~ 0, HF는 multipath 공유로 더 큼
        assert m_real.subcarrier_corr_mean > 0.1


# ---------- 3-way gap closure 통합 (Task 2-3.2 핵심 검증) ----------

@pytest.mark.skipif(
    not NIST_SAMPLE.exists(),
    reason="NIST sample not extracted (3-way comparison requires real data)",
)
class TestThreeWayGapClosure:
    """real_like가 basic보다 real_avg에 더 가까워졌는지 — gap closure.

    원칙 (사용자 합의): 절대 정답값 X. **basic 대비 real 거리가 줄어들었는가**가 핵심.
    """

    @staticmethod
    def _mock_metrics(scenario, realism):
        from ml.datasets.mock_generator import MockCSIGenerator

        gen = MockCSIGenerator(sample_rate_hz=10.0, seed=42, realism=realism)
        frames = gen.generate(scenario, n_frames=600)
        amp = np.array([f.amplitude for f in frames])
        ts = np.array([f.timestamp_ms for f in frames]) / 1000.0
        return compute_metrics(amp, ts - ts[0])

    @staticmethod
    def _real_avg(attr):
        from ml.datasets.realism.nist_loader import first_session_under

        sess = first_session_under(NIST_SAMPLE)
        m_nist = compute_metrics(
            sess.amplitude, sess.timestamps_sec - sess.timestamps_sec[0]
        )
        if HF_SAMPLE_DIR.exists() and any(HF_SAMPLE_DIR.glob("*.data")):
            from ml.datasets.realism.hf_loader import load_hf_session

            files = sorted(HF_SAMPLE_DIR.glob("*.data"))
            sess_hf = load_hf_session(files[0], label="hf")
            m_hf = compute_metrics(sess_hf.amplitude, sess_hf.timestamps_sec)
            return (getattr(m_nist, attr) + getattr(m_hf, attr)) / 2.0
        return float(getattr(m_nist, attr))

    @pytest.mark.parametrize(
        "scenario", ["empty", "breathing", "motion", "env_noise"]
    )
    @pytest.mark.parametrize(
        "metric",
        ["amp_mean", "subcarrier_corr_mean", "packet_interval_cv"],
    )
    def test_real_like_closer_to_real_than_basic(self, scenario, metric):
        m_basic = self._mock_metrics(scenario, "basic")
        m_real_like = self._mock_metrics(scenario, "real_like")
        real = self._real_avg(metric)
        d_basic = abs(getattr(m_basic, metric) - real)
        d_real_like = abs(getattr(m_real_like, metric) - real)
        # real_like는 basic 대비 거리 더 작아야 함 (gap closure)
        assert d_real_like < d_basic, (
            f"{scenario}/{metric}: real_like 거리 {d_real_like:.3f} >= basic 거리 {d_basic:.3f} "
            f"(real_avg={real:.3f}, basic={getattr(m_basic, metric):.3f}, "
            f"real_like={getattr(m_real_like, metric):.3f})"
        )
