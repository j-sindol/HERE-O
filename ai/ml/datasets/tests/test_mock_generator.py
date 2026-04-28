"""Mock CSI 생성기 테스트.

검증 4축 (관리자 합의):
  1. seed 고정 시 재현성 (동일 seed → 동일 출력)
  2. 4 시나리오의 분포 패턴이 실제로 구분 가능
  3. 출력이 CSIFrame DTO 형식 정합
  4. 학습용 fixture 재사용 가능 구조 (다양한 n_frames / 시작 timestamp)
"""

from __future__ import annotations

import numpy as np
import pytest

from ml.datasets.mock_generator import (
    VALID_REALISMS,
    VALID_SCENARIOS,
    MockCSIGenerator,
    ScenarioType,
)
from ml.datasets.schema_input import CSIFrame


# ---------- 1. 재현성 (seed 고정) ----------

class TestReproducibility:
    @pytest.mark.parametrize("scenario", VALID_SCENARIOS)
    def test_same_seed_same_output(self, scenario: ScenarioType):
        g1 = MockCSIGenerator(seed=42)
        g2 = MockCSIGenerator(seed=42)
        f1 = g1.generate(scenario, n_frames=50)
        f2 = g2.generate(scenario, n_frames=50)
        assert len(f1) == len(f2) == 50
        for a, b in zip(f1, f2):
            assert a.amplitude == b.amplitude
            assert a.phase == b.phase

    @pytest.mark.parametrize("scenario", VALID_SCENARIOS)
    def test_different_seed_different_output(self, scenario: ScenarioType):
        f1 = MockCSIGenerator(seed=42).generate(scenario, n_frames=50)
        f2 = MockCSIGenerator(seed=43).generate(scenario, n_frames=50)
        # 적어도 일부 amplitude가 달라야 함
        assert any(a.amplitude != b.amplitude for a, b in zip(f1, f2))

    def test_reset_restores_initial_state(self):
        g = MockCSIGenerator(seed=42)
        first = g.generate("motion", n_frames=30)
        # reset 후 동일 seed 출력
        g.reset()
        second = g.generate("motion", n_frames=30)
        for a, b in zip(first, second):
            assert a.amplitude == b.amplitude


# ---------- 2. 시나리오 패턴 구분성 ----------

class TestScenarioDistinguishability:
    """각 시나리오가 분포·주파수 특성으로 구분 가능해야 한다."""

    @staticmethod
    def _amp_matrix(frames: list[CSIFrame]) -> np.ndarray:
        return np.array([f.amplitude for f in frames])

    def test_motion_has_higher_variance_than_empty(self):
        # 광대역 motion은 amplitude variance가 empty 대비 명확히 커야 함
        empty = MockCSIGenerator(seed=42).generate("empty", n_frames=200)
        motion = MockCSIGenerator(seed=42).generate("motion", n_frames=200)
        var_empty = self._amp_matrix(empty).var()
        var_motion = self._amp_matrix(motion).var()
        assert var_motion > var_empty * 5, (
            f"motion variance ({var_motion:.4f}) "
            f"should be >> empty variance ({var_empty:.4f})"
        )

    def test_breathing_has_spectral_peak_in_breathing_band(self):
        """breathing 시나리오: 0.1~0.5Hz 대역에 spectral peak."""
        gen = MockCSIGenerator(sample_rate_hz=20.0, seed=42)
        frames = gen.generate("breathing", n_frames=400)  # 20s @ 20Hz
        amp = self._amp_matrix(frames)
        # 영향받은 subcarrier 평균
        affected_avg = amp[:, 10:20].mean(axis=1)
        # FFT (DC 제거)
        sig = affected_avg - affected_avg.mean()
        spectrum = np.abs(np.fft.rfft(sig))
        freqs = np.fft.rfftfreq(len(sig), d=1.0 / 20.0)
        # 0.1~0.5Hz 대역 max
        breath_band = (freqs >= 0.1) & (freqs <= 0.5)
        # 비-호흡 대역 (1Hz 이상)
        non_breath = freqs >= 1.0
        peak_breath = spectrum[breath_band].max()
        peak_non_breath = spectrum[non_breath].max() if non_breath.any() else 0.0
        assert peak_breath > peak_non_breath * 2, (
            f"breathing spectral peak ({peak_breath:.2f}) "
            f"should dominate non-breathing band ({peak_non_breath:.2f})"
        )

    def test_env_noise_has_peak_around_1_5hz(self):
        """env_noise 시나리오: 1.5Hz 근처에 spectral peak (호흡 대역 아님)."""
        gen = MockCSIGenerator(sample_rate_hz=20.0, seed=42)
        frames = gen.generate("env_noise", n_frames=400)
        amp = self._amp_matrix(frames)
        affected_avg = amp[:, 0:8].mean(axis=1)
        sig = affected_avg - affected_avg.mean()
        spectrum = np.abs(np.fft.rfft(sig))
        freqs = np.fft.rfftfreq(len(sig), d=1.0 / 20.0)
        # 1.5Hz 근처 (1.0~2.0)
        env_band = (freqs >= 1.0) & (freqs <= 2.0)
        # 호흡 대역
        breath_band = (freqs >= 0.1) & (freqs <= 0.5)
        peak_env = spectrum[env_band].max()
        peak_breath = spectrum[breath_band].max()
        # env_noise는 호흡 대역보다 환경 대역 peak이 우세해야 함 (M2 negative 학습 정합)
        assert peak_env > peak_breath, (
            f"env_noise: env-band peak ({peak_env:.2f}) "
            f"should exceed breathing-band peak ({peak_breath:.2f})"
        )

    def test_empty_has_low_variance(self):
        empty = MockCSIGenerator(seed=42).generate("empty", n_frames=200)
        amp = self._amp_matrix(empty)
        # baseline 1.0 위 작은 noise → std 작아야 함
        assert amp.std() < 0.1, f"empty std should be small, got {amp.std():.4f}"


# ---------- 3. CSIFrame DTO 형식 정합 ----------

class TestCSIFrameCompliance:
    @pytest.mark.parametrize("scenario", VALID_SCENARIOS)
    def test_output_is_valid_csi_frame_list(self, scenario: ScenarioType):
        frames = MockCSIGenerator(seed=42).generate(scenario, n_frames=10)
        assert len(frames) == 10
        for f in frames:
            assert isinstance(f, CSIFrame)
            assert len(f.amplitude) == f.subcarrier_count
            assert len(f.phase) == f.subcarrier_count
            assert 1 <= f.channel <= 13

    def test_subcarrier_count_propagates(self):
        gen = MockCSIGenerator(subcarrier_count=128, seed=42)
        frames = gen.generate("empty", n_frames=5)
        for f in frames:
            assert f.subcarrier_count == 128
            assert len(f.amplitude) == 128
            assert len(f.phase) == 128

    def test_timestamp_strictly_increasing(self):
        gen = MockCSIGenerator(sample_rate_hz=20.0, seed=42)
        frames = gen.generate("empty", n_frames=20)
        timestamps = [f.timestamp_ms for f in frames]
        assert timestamps == sorted(timestamps)
        # 동일 timestamp 없음
        assert len(set(timestamps)) == len(timestamps)
        # 50ms 간격 (1/20Hz)
        deltas = np.diff(timestamps)
        assert np.all(deltas == 50)

    def test_sequence_numbers_zero_indexed(self):
        frames = MockCSIGenerator(seed=42).generate("empty", n_frames=10)
        assert [f.sequence_number for f in frames] == list(range(10))

    def test_metadata_propagates(self):
        gen = MockCSIGenerator(
            building_id="bld_X",
            household_id="hh_Y",
            node_id=7,
            link_id="link_X_to_Y",
            channel=11,
            rssi_dbm=-72,
            seed=42,
        )
        frames = gen.generate("empty", n_frames=3)
        for f in frames:
            assert f.building_id == "bld_X"
            assert f.household_id == "hh_Y"
            assert f.node_id == 7
            assert f.link_id == "link_X_to_Y"
            assert f.channel == 11
            assert f.rssi_dbm == -72


# ---------- 4. 사용성 / 경계 ----------

class TestUsabilityAndEdgeCases:
    def test_invalid_scenario_rejected(self):
        with pytest.raises(ValueError, match="scenario"):
            MockCSIGenerator(seed=42).generate("flying", n_frames=10)  # type: ignore[arg-type]

    def test_n_frames_must_be_positive(self):
        with pytest.raises(ValueError, match="n_frames"):
            MockCSIGenerator(seed=42).generate("empty", n_frames=0)
        with pytest.raises(ValueError, match="n_frames"):
            MockCSIGenerator(seed=42).generate("empty", n_frames=-1)

    def test_invalid_subcarrier_count_in_init(self):
        with pytest.raises(ValueError, match="subcarrier_count"):
            MockCSIGenerator(subcarrier_count=0, seed=42)

    def test_invalid_sample_rate_in_init(self):
        with pytest.raises(ValueError, match="sample_rate_hz"):
            MockCSIGenerator(sample_rate_hz=0.0, seed=42)

    def test_invalid_channel_in_init(self):
        with pytest.raises(ValueError, match="channel"):
            MockCSIGenerator(channel=14, seed=42)

    def test_n_frames_one_works(self):
        # 단일 프레임 (boundary case)
        frames = MockCSIGenerator(seed=42).generate("empty", n_frames=1)
        assert len(frames) == 1

    def test_start_timestamp_propagation(self):
        gen = MockCSIGenerator(sample_rate_hz=10.0, seed=42)
        frames = gen.generate("empty", n_frames=3, start_timestamp_ms=2_000_000_000_000)
        assert frames[0].timestamp_ms == 2_000_000_000_000
        # 100ms 간격 (1/10Hz)
        assert frames[1].timestamp_ms == 2_000_000_000_100
        assert frames[2].timestamp_ms == 2_000_000_000_200


# ---------- 5. real_like 모드 (Task 2-3.2) — 학습 대체 X, 검증 mock 한정 ----------

class TestRealLikeMode:
    """real_like 모드 — basic 대비 4축 metric이 real CSI 쪽으로 이동.

    검증 원칙: 절대값 정답 X. basic 대비 real에 더 가까워졌는지가 핵심 (사용자 합의).
    """

    @staticmethod
    def _amp_ts(realism, scenario, n_frames=600):
        gen = MockCSIGenerator(sample_rate_hz=10.0, seed=42, realism=realism)
        frames = gen.generate(scenario, n_frames=n_frames)
        amp = np.array([f.amplitude for f in frames])
        ts = np.array([f.timestamp_ms for f in frames]) / 1000.0
        return amp, ts - ts[0]

    @pytest.mark.parametrize("scenario", VALID_SCENARIOS)
    def test_real_like_amp_scale_is_configurable_baseline(self, scenario):
        """real_like 모드 amp_mean ≈ amp_baseline (default 30, configurable)."""
        amp, _ = self._amp_ts("real_like", scenario, n_frames=200)
        # amp_baseline=30 ± noise/jitter → 25~35 범위
        assert 25.0 < amp.mean() < 35.0

    def test_amp_baseline_configurable(self):
        """amp_baseline 변경 시 출력 scale 추종."""
        for baseline in (15.0, 30.0, 50.0):
            gen = MockCSIGenerator(
                sample_rate_hz=10.0, seed=42, realism="real_like", amp_baseline=baseline
            )
            frames = gen.generate("empty", n_frames=100)
            amp = np.array([f.amplitude for f in frames])
            assert abs(amp.mean() - baseline) / baseline < 0.20

    def test_amp_baseline_must_be_positive(self):
        with pytest.raises(ValueError, match="amp_baseline"):
            MockCSIGenerator(realism="real_like", amp_baseline=0.0)

    def test_invalid_realism_rejected(self):
        with pytest.raises(ValueError, match="realism"):
            MockCSIGenerator(realism="absurd")  # type: ignore[arg-type]

    @pytest.mark.parametrize("scenario", VALID_SCENARIOS)
    def test_real_like_packet_jitter_nonzero_and_monotonic(self, scenario):
        """packet interval은 jitter가 있으나 timestamp는 단조 증가 보장."""
        _, ts = self._amp_ts("real_like", scenario, n_frames=300)
        intervals = np.diff(ts)
        # 단조 증가
        assert (intervals > 0).all()
        # CV는 0보다 명확히 크고 상한 안에 있어야 (사용자 합의 0.05~0.15 중심)
        cv = intervals.std() / intervals.mean()
        assert 0.03 < cv < 0.20

    @pytest.mark.parametrize("scenario", VALID_SCENARIOS)
    def test_basic_packet_interval_remains_uniform(self, scenario):
        """basic 모드는 jitter 없음 (회귀 보호)."""
        _, ts = self._amp_ts("basic", scenario, n_frames=200)
        intervals = np.diff(ts)
        # ms round-off 외 사실상 0 (1ms 이내)
        assert intervals.std() < 0.001

    @pytest.mark.parametrize("scenario", VALID_SCENARIOS)
    def test_real_like_subcarrier_corr_higher_than_basic(self, scenario):
        """real_like는 basic 대비 subcarrier 간 상관 ↑ (시나리오 무관 단조)."""
        from ml.datasets.realism.metrics import compute_metrics

        amp_b, ts_b = self._amp_ts("basic", scenario, n_frames=300)
        amp_r, ts_r = self._amp_ts("real_like", scenario, n_frames=300)
        m_basic = compute_metrics(amp_b, ts_b)
        m_real_like = compute_metrics(amp_r, ts_r)
        # basic은 ~0, real_like는 0.15+ (시나리오별 차등이지만 모두 basic보다 큼)
        assert m_real_like.subcarrier_corr_mean > m_basic.subcarrier_corr_mean + 0.10

    def test_real_like_breathing_autocorr_is_less_perfect_than_basic(self):
        """basic breathing은 사인파라 autocorr_lag1 매우 높음.
        real_like는 jitter+noise+harmonics+drift로 less perfect.
        """
        from ml.datasets.realism.metrics import compute_metrics

        amp_b, ts_b = self._amp_ts("basic", "breathing", n_frames=400)
        amp_r, ts_r = self._amp_ts("real_like", "breathing", n_frames=400)
        m_basic = compute_metrics(amp_b, ts_b)
        m_real_like = compute_metrics(amp_r, ts_r)
        # basic은 0.85 이상 (사용자 분석 0.876), real_like는 0.7 미만
        assert m_basic.autocorr_lag1 > 0.7
        assert m_real_like.autocorr_lag1 < m_basic.autocorr_lag1

    def test_real_like_seed_reproducibility(self):
        """real_like 모드도 seed 고정 시 동일 출력."""
        gen1 = MockCSIGenerator(seed=42, realism="real_like")
        gen2 = MockCSIGenerator(seed=42, realism="real_like")
        f1 = gen1.generate("motion", n_frames=100)
        f2 = gen2.generate("motion", n_frames=100)
        for a, b in zip(f1, f2):
            assert a.amplitude == b.amplitude
            assert a.timestamp_ms == b.timestamp_ms

    @pytest.mark.parametrize("scenario", VALID_SCENARIOS)
    def test_real_like_output_is_valid_csi_frame(self, scenario):
        """real_like 출력도 CSIFrame Pydantic 검증 통과."""
        amp, _ = self._amp_ts("real_like", scenario, n_frames=20)
        # already passed Pydantic in generator; assert shape
        assert amp.shape == (20, 64)

    def test_basic_default_is_backward_compatible(self):
        """default realism='basic' — Task 2-3 회귀 보호 (생성자 기본값)."""
        gen = MockCSIGenerator(seed=42)
        assert gen.realism == "basic"
        assert gen.amp_baseline == 1.0  # basic 모드는 always 1.0


# VALID_REALISMS 정합 확인
def test_valid_realisms_only_two_modes():
    assert VALID_REALISMS == ("basic", "real_like")
