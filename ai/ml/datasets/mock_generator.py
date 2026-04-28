"""Mock CSI 데이터 생성기 (4 시나리오 × 2 realism 모드).

Source spec: docs/02-설계/AI-파이프라인.md §12-1 (시나리오 카탈로그)
용도: DTO/파이프라인/회귀 테스트용 mock CSI 생성. **학습 데이터 대체 X** —
      실제 baseline 모델 학습/성능평가는 real/open CSI 데이터 우선 정책.

4 시나리오 (yaml 2-3 정의):
  - empty:      Gaussian baseline (S-E1 공실-정상 정합)
  - breathing:  호흡 주파수(0.1~0.5Hz) over baseline (S-O1 점유-정적)
  - motion:     광대역 motion (1~5Hz) random swing (S-O2 점유-동적)
  - env_noise:  환경 motion 1.5Hz 주기적 변동 (S-E2 환경 — fan 가정)

2 realism 모드 (yaml 2-3.2 추가):
  - "basic":     Task 2-3 기본 모드. 정규화 unit (amp~1.0), 독립 subcarrier, 등간격
                  → DTO·msgpack·fixture 회귀 테스트의 골든 마스터.
  - "real_like": Task 2-3.2. 2-3.1 archive benchmark gap 반영 →
                  amplitude scale, subcarrier correlation, packet jitter, drift,
                  burst, noise 혼합 등을 추가하여 real CSI 통계에 더 가깝게.
                  **학습 대체 X — 검증·시뮬레이션 mock 한정**.

설계 원칙:
  - seed 고정 시 동일 입력 → 동일 출력 (np.random.default_rng)
  - basic 모드는 Task 2-3 출력 정확히 보존 (회귀 보호)
  - CSIFrame Pydantic v2 검증 통과
"""

from __future__ import annotations

from typing import Literal

import numpy as np

from ml.datasets.schema_input import CSIFrame

ScenarioType = Literal["empty", "breathing", "motion", "env_noise"]
RealismType = Literal["basic", "real_like"]

VALID_SCENARIOS: tuple[ScenarioType, ...] = ("empty", "breathing", "motion", "env_noise")
VALID_REALISMS: tuple[RealismType, ...] = ("basic", "real_like")


class MockCSIGenerator:
    """4 시나리오 × 2 realism 모드 Mock CSI 합성기.

    Args:
        building_id / household_id / node_id / link_id: CSIFrame 메타 기본값
        subcarrier_count: subcarrier 개수 (default 64, ESP32 20MHz HT 기준)
        sample_rate_hz: CSI 프레임 샘플링 레이트 (default 20Hz)
        channel: WiFi 2.4GHz 채널 (1~13)
        rssi_dbm: 기본 RSSI (메타값)
        seed: 재현성용 RNG seed
        realism: "basic" (Task 2-3 호환) | "real_like" (Task 2-3.2 개선)
        amp_baseline: real_like 모드의 amplitude baseline 평균.
                      장비/단위에 따라 scale 다름 (NIST ~47, HF ~19) → configurable.
                      **절대 단위 아님, real 통계 참고값**. basic 모드는 항상 1.0.

    Notes:
        real_like는 2-3.1 archive(archive/S14P31A206-317-benchmark-only) benchmark
        gap을 반영하지만, 학습 데이터를 흉내 내려는 것은 아니다.
        DTO·파이프라인·회귀 테스트가 'real에 더 가까운 분포'에서도 동작하는지를
        시뮬레이션·검증하는 용도.
    """

    # ===== basic 모드 파라미터 (Task 2-3 회귀 보존) =====

    BASELINE_AMP: float = 1.0
    EMPTY_AMP_NOISE: float = 0.05
    EMPTY_PHASE_NOISE: float = 0.02

    BREATHING_FREQ_HZ: float = 0.25
    BREATHING_AMP_GAIN: float = 0.15
    BREATHING_AFFECTED: slice = slice(10, 20)

    MOTION_FAST_STD: float = 0.15
    MOTION_WALK_STD: float = 0.05
    MOTION_WALK_GAIN: float = 0.30
    MOTION_PHASE_NOISE: float = 0.15

    ENV_FREQ_HZ: float = 1.5
    ENV_AMP_GAIN: float = 0.10
    ENV_AFFECTED: slice = slice(0, 8)

    # ===== real_like 모드 파라미터 (Task 2-3.2) =====
    # 2-3.1 archive benchmark의 NIST·HF 통계 참고값 기반. 절대 정답 아님.

    # subcarrier correlation: 시나리오별 차등 (사용자 피드백)
    REAL_LIKE_COMMON_RATIO: dict = {
        "empty": 0.20,        # hardware noise 일부 공유 → 낮게
        "breathing": 0.45,    # multipath 공유 → 중간
        "motion": 0.55,       # 사람 동작 → 강한 공유
        "env_noise": 0.50,    # 선풍기 등 → 중간~강
    }

    # packet jitter: interval ratio (interval_ms * jitter_ratio_std)
    # 사용자 피드백: 비율 기반 + 단조 증가 보장
    REAL_LIKE_JITTER_RATIO: float = 0.10  # CV 0.05~0.15 범위 중심값
    REAL_LIKE_JITTER_MIN_RATIO: float = 0.30  # interval 최소 30% 보장 (단조 증가)

    # breathing real-like: drift + harmonics + noise
    REAL_LIKE_BREATH_DRIFT_STD: float = 0.03  # ±0.03Hz drift
    REAL_LIKE_BREATH_NOISE_STD: float = 0.04  # additive noise on signal

    # motion real-like: burst + multipath fade
    REAL_LIKE_MOTION_BURST_PROB: float = 0.05  # frame-level burst 확률
    REAL_LIKE_MOTION_BURST_GAIN: float = 1.5   # burst 시 amp 증폭
    REAL_LIKE_MOTION_MULTIPATH_AMP: float = 0.4  # 간헐 fade

    # env_noise real-like: periodic + broadband mix
    REAL_LIKE_ENV_BROADBAND_STD: float = 0.07
    REAL_LIKE_ENV_HARMONICS_GAIN: float = 0.04  # 2nd harmonic

    # empty real-like: slow drift + spike
    REAL_LIKE_EMPTY_DRIFT_AMP: float = 0.04   # ratio of baseline
    REAL_LIKE_EMPTY_DRIFT_PERIOD_SEC: float = 60.0  # very slow
    REAL_LIKE_EMPTY_SPIKE_PROB: float = 0.005       # rare outlier

    def __init__(
        self,
        building_id: str = "bld_mock",
        household_id: str = "hh_mock",
        node_id: int = 1,
        link_id: str = "link_mock_1",
        subcarrier_count: int = 64,
        sample_rate_hz: float = 20.0,
        channel: int = 6,
        rssi_dbm: int = -55,
        seed: int = 42,
        realism: RealismType = "basic",
        amp_baseline: float = 30.0,
    ) -> None:
        if subcarrier_count < 1:
            raise ValueError(f"subcarrier_count must be >= 1, got {subcarrier_count}")
        if sample_rate_hz <= 0:
            raise ValueError(f"sample_rate_hz must be > 0, got {sample_rate_hz}")
        if not (1 <= channel <= 13):
            raise ValueError(f"channel must be in [1, 13], got {channel}")
        if realism not in VALID_REALISMS:
            raise ValueError(
                f"realism '{realism}' invalid. Must be one of {VALID_REALISMS}"
            )
        if amp_baseline <= 0:
            raise ValueError(f"amp_baseline must be > 0, got {amp_baseline}")

        self.building_id = building_id
        self.household_id = household_id
        self.node_id = node_id
        self.link_id = link_id
        self.subcarrier_count = subcarrier_count
        self.sample_rate_hz = sample_rate_hz
        self.channel = channel
        self.rssi_dbm = rssi_dbm
        self.seed = seed
        self.realism: RealismType = realism
        self.amp_baseline = amp_baseline if realism == "real_like" else self.BASELINE_AMP
        self._rng = np.random.default_rng(seed)

    def reset(self) -> None:
        """RNG state를 초기 seed로 되돌린다 (재현성 보장)."""
        self._rng = np.random.default_rng(self.seed)

    # ===== 시간축 / timestamp =====

    def _build_timestamps(
        self, n_frames: int, start_timestamp_ms: int
    ) -> tuple[np.ndarray, np.ndarray]:
        """시간축 t_sec(첫 프레임 0초 기준)와 timestamp_ms(int) 생성.

        - basic: 정확한 등간격
        - real_like: interval에 비율 기반 jitter, 단조 증가 보장
        """
        interval_sec = 1.0 / self.sample_rate_hz
        if self.realism == "basic" or n_frames < 2:
            t_sec = np.arange(n_frames, dtype=np.float64) * interval_sec
        else:
            jitter_std = interval_sec * self.REAL_LIKE_JITTER_RATIO
            min_step = interval_sec * self.REAL_LIKE_JITTER_MIN_RATIO
            steps = self._rng.normal(interval_sec, jitter_std, n_frames - 1)
            steps = np.clip(steps, min_step, None)  # 단조 증가 보장
            t_sec = np.concatenate([[0.0], np.cumsum(steps)])
        timestamp_ms = (
            start_timestamp_ms + (t_sec * 1000.0).round().astype(np.int64)
        )
        return t_sec, timestamp_ms

    # ===== amplitude 합성 =====

    def _baseline_amp(self, n_frames: int) -> np.ndarray:
        """베이스라인 amp matrix.

        - basic:     scalar baseline + IID Gaussian
        - real_like: scaled baseline + IID Gaussian (std도 scale)
        """
        if self.realism == "basic":
            base = self.BASELINE_AMP
            noise_std = self.EMPTY_AMP_NOISE
        else:
            base = self.amp_baseline
            noise_std = self.amp_baseline * self.EMPTY_AMP_NOISE  # 비율 유지
        return base + self._rng.normal(
            0.0, noise_std, (n_frames, self.subcarrier_count)
        )

    def _add_subcarrier_correlation(
        self,
        amp: np.ndarray,
        scenario: ScenarioType,
        t_sec: np.ndarray,
    ) -> np.ndarray:
        """real_like 모드에서 공통 latent 신호 + per-subcarrier 편차로 corr 도입.

        amp[t,k] = (1-α) * amp[t,k] + α * common[t] (broadcasted) + indep noise
        α (REAL_LIKE_COMMON_RATIO[scenario])이 클수록 subcarrier 간 corr ↑
        """
        if self.realism != "basic":
            n_frames = amp.shape[0]
            alpha = self.REAL_LIKE_COMMON_RATIO[scenario]
            common = self._rng.normal(0.0, self.amp_baseline * 0.1, n_frames)
            # baseline 평균 보존 위해 deviation으로 더함
            amp = amp + alpha * common[:, None]
        return amp

    def _scenario_signal(
        self,
        amp: np.ndarray,
        phase: np.ndarray,
        scenario: ScenarioType,
        t_sec: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray]:
        """시나리오별 신호 + (real_like 시) 추가 변동 합성."""
        n_frames = amp.shape[0]
        amp_scale = self.amp_baseline if self.realism == "real_like" else 1.0

        if scenario == "empty":
            if self.realism == "real_like":
                # slow drift (60s 주기 sine)
                drift = (
                    self.amp_baseline
                    * self.REAL_LIKE_EMPTY_DRIFT_AMP
                    * np.sin(2 * np.pi * t_sec / self.REAL_LIKE_EMPTY_DRIFT_PERIOD_SEC)
                )
                amp += drift[:, None]
                # rare spike (frame 단위)
                spike_mask = (
                    self._rng.random(n_frames) < self.REAL_LIKE_EMPTY_SPIKE_PROB
                )
                if spike_mask.any():
                    amp[spike_mask] += self.amp_baseline * 0.5
        elif scenario == "breathing":
            base_freq = self.BREATHING_FREQ_HZ
            if self.realism == "real_like":
                # ±0.03Hz random walk on freq → drift 효과
                freq_walk = self._rng.normal(
                    0.0, self.REAL_LIKE_BREATH_DRIFT_STD, n_frames
                ).cumsum() * (1.0 / self.sample_rate_hz)
                phase_arg = 2 * np.pi * (base_freq * t_sec + freq_walk)
                # harmonics + noise
                primary = np.sin(phase_arg)
                harmonic = 0.2 * np.sin(2 * phase_arg)
                noise = self._rng.normal(
                    0.0, self.REAL_LIKE_BREATH_NOISE_STD, n_frames
                )
                sig = (
                    self.BREATHING_AMP_GAIN
                    * amp_scale
                    * (primary + harmonic + noise)
                )
            else:
                sig = self.BREATHING_AMP_GAIN * np.sin(
                    2 * np.pi * base_freq * t_sec
                )
            amp[:, self.BREATHING_AFFECTED] += sig[:, None]
        elif scenario == "motion":
            fast = self._rng.normal(
                0.0, self.MOTION_FAST_STD * amp_scale, (n_frames, self.subcarrier_count)
            )
            walk = self._rng.normal(
                0.0, self.MOTION_WALK_STD * amp_scale, (n_frames, self.subcarrier_count)
            ).cumsum(axis=0)
            walk -= walk.mean(axis=0, keepdims=True)
            drift = self.MOTION_WALK_GAIN * amp_scale * np.tanh(walk * (0.05 / amp_scale))
            amp += fast + drift
            phase += self._rng.normal(
                0.0, self.MOTION_PHASE_NOISE, (n_frames, self.subcarrier_count)
            )
            if self.realism == "real_like":
                # short burst — frame 단위 amp 증폭
                burst_mask = (
                    self._rng.random(n_frames) < self.REAL_LIKE_MOTION_BURST_PROB
                )
                if burst_mask.any():
                    amp[burst_mask] *= self.REAL_LIKE_MOTION_BURST_GAIN
                # 간헐 multipath fade — subcarrier 일부 amplitude 감쇠
                fade_mask = self._rng.random(n_frames) < 0.03
                fade_idx = np.where(fade_mask)[0]
                for fi in fade_idx:
                    sc_n = max(1, self.subcarrier_count // 8)
                    sc_start = self._rng.integers(
                        0, max(1, self.subcarrier_count - sc_n)
                    )
                    amp[fi, sc_start : sc_start + sc_n] *= self.REAL_LIKE_MOTION_MULTIPATH_AMP
        elif scenario == "env_noise":
            primary = self.ENV_AMP_GAIN * amp_scale * np.sin(
                2 * np.pi * self.ENV_FREQ_HZ * t_sec
            )
            amp[:, self.ENV_AFFECTED] += primary[:, None]
            if self.realism == "real_like":
                # 2nd harmonic + broadband background noise
                harmonic = (
                    self.REAL_LIKE_ENV_HARMONICS_GAIN
                    * amp_scale
                    * np.sin(2 * np.pi * 2 * self.ENV_FREQ_HZ * t_sec)
                )
                amp[:, self.ENV_AFFECTED] += harmonic[:, None]
                broadband = self._rng.normal(
                    0.0,
                    self.REAL_LIKE_ENV_BROADBAND_STD * amp_scale,
                    (n_frames, self.subcarrier_count),
                )
                amp += broadband

        return amp, phase

    # ===== 메인 generate =====

    def generate(
        self,
        scenario: ScenarioType,
        n_frames: int,
        start_timestamp_ms: int = 1_700_000_000_000,
    ) -> list[CSIFrame]:
        """시나리오별 N 프레임 합성 (basic / real_like 모드 자동 분기).

        Raises:
            ValueError: scenario 미지원 또는 n_frames < 1
        """
        if scenario not in VALID_SCENARIOS:
            raise ValueError(
                f"scenario '{scenario}' invalid. Must be one of {VALID_SCENARIOS}"
            )
        if n_frames < 1:
            raise ValueError(f"n_frames must be >= 1, got {n_frames}")

        t_sec, timestamp_ms = self._build_timestamps(n_frames, start_timestamp_ms)

        amp = self._baseline_amp(n_frames)
        phase_noise_std = (
            self.EMPTY_PHASE_NOISE
            if self.realism == "basic"
            else self.EMPTY_PHASE_NOISE * 1.5
        )
        phase = self._rng.normal(
            0.0, phase_noise_std, (n_frames, self.subcarrier_count)
        )

        # real_like: subcarrier correlation 도입
        amp = self._add_subcarrier_correlation(amp, scenario, t_sec)
        # 시나리오별 신호 + 추가 real_like 변동
        amp, phase = self._scenario_signal(amp, phase, scenario, t_sec)

        frames: list[CSIFrame] = []
        for i in range(n_frames):
            frames.append(
                CSIFrame(
                    building_id=self.building_id,
                    household_id=self.household_id,
                    node_id=self.node_id,
                    link_id=self.link_id,
                    timestamp_ms=int(timestamp_ms[i]),
                    sequence_number=i,
                    subcarrier_count=self.subcarrier_count,
                    amplitude=amp[i].tolist(),
                    phase=phase[i].tolist(),
                    channel=self.channel,
                    rssi_dbm=self.rssi_dbm,
                )
            )
        return frames


__all__ = ["MockCSIGenerator", "ScenarioType", "RealismType", "VALID_SCENARIOS", "VALID_REALISMS"]
