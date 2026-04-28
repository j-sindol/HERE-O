"""Mock CSI 데이터 생성기 (4 시나리오).

Source spec: docs/02-설계/AI-파이프라인.md §12-1 (시나리오 카탈로그)
용도: M1·M2·M3 학습 진입 전 검증용 Mock CSI. 실 ESP32 데이터 수집 전
      파이프라인·인터페이스·재현성 단위 테스트의 입력으로 사용.

4 시나리오 (yaml task 2-3 정의):
  - empty:      Gaussian baseline (S-E1 공실-정상 정합)
  - breathing:  호흡 주파수(0.1~0.5Hz) 정현파 over baseline (S-O1 점유-정적)
  - motion:     광대역 motion (1~5Hz) random swing (S-O2 점유-동적)
  - env_noise:  환경 motion 1.5Hz 주기적 변동 (S-E2 환경 — fan 가정)

설계 원칙:
  - seed 고정 시 동일 입력 → 동일 출력 (np.random.default_rng 사용)
  - 출력은 CSIFrame Pydantic v2 검증 통과
  - 시나리오별 분포 차이가 FFT/variance로 구분 가능
  - M1/M2/M3 학습 시 fixture 재사용 가능 구조 (generate(scenario, n_frames))

스코프 (SP=3):
  - 4 시나리오 합성 + seed 재현성 + CSIFrame 출력
  - 다중 노드/링크 동시 합성, drift, MIMO 등은 Adv backlog
"""

from __future__ import annotations

from typing import Literal

import numpy as np

from ml.datasets.schema_input import CSIFrame

ScenarioType = Literal["empty", "breathing", "motion", "env_noise"]

VALID_SCENARIOS: tuple[ScenarioType, ...] = ("empty", "breathing", "motion", "env_noise")


class MockCSIGenerator:
    """4 시나리오 Mock CSI 합성기.

    Args:
        building_id: CSIFrame.building_id 기본값
        household_id: CSIFrame.household_id 기본값
        node_id: CSIFrame.node_id 기본값 (정수, 노션 명세 정합)
        link_id: CSIFrame.link_id 기본값
        subcarrier_count: subcarrier 개수 (default 64, ESP32 20MHz HT 기준)
        sample_rate_hz: CSI 프레임 샘플링 레이트 (default 20Hz)
        channel: WiFi 2.4GHz 채널 (1~13)
        rssi_dbm: 기본 RSSI (실제 변동 미모델, 메타값)
        seed: 재현성용 RNG seed
    """

    # 베이스라인 amplitude 평균 (정규화 단위)
    BASELINE_AMP: float = 1.0

    # 시나리오별 noise std (amplitude·phase 공통 baseline 위 가산)
    EMPTY_AMP_NOISE: float = 0.05
    EMPTY_PHASE_NOISE: float = 0.02

    # 호흡 시나리오: 0.25Hz 정현파, 일부 subcarrier에만 영향
    BREATHING_FREQ_HZ: float = 0.25
    BREATHING_AMP_GAIN: float = 0.15
    BREATHING_AFFECTED: slice = slice(10, 20)  # 10 subcarriers

    # 광대역 motion: 빠른 broadband Gaussian (사람 동작 → multipath 변화)
    # + 느린 drift (cumulative walk → 위치 이동) 조합
    MOTION_FAST_STD: float = 0.15        # 프레임별 IID Gaussian (broadband)
    MOTION_WALK_STD: float = 0.05        # cumulative drift step std
    MOTION_WALK_GAIN: float = 0.30       # tanh 후 drift 진폭 (포화 ±0.30)
    MOTION_PHASE_NOISE: float = 0.15

    # 환경 noise: 1.5Hz 정현파 (선풍기 가정), 일부 subcarrier
    ENV_FREQ_HZ: float = 1.5
    ENV_AMP_GAIN: float = 0.10
    ENV_AFFECTED: slice = slice(0, 8)  # 8 subcarriers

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
    ) -> None:
        if subcarrier_count < 1:
            raise ValueError(f"subcarrier_count must be >= 1, got {subcarrier_count}")
        if sample_rate_hz <= 0:
            raise ValueError(f"sample_rate_hz must be > 0, got {sample_rate_hz}")
        if not (1 <= channel <= 13):
            raise ValueError(f"channel must be in [1, 13], got {channel}")

        self.building_id = building_id
        self.household_id = household_id
        self.node_id = node_id
        self.link_id = link_id
        self.subcarrier_count = subcarrier_count
        self.sample_rate_hz = sample_rate_hz
        self.channel = channel
        self.rssi_dbm = rssi_dbm
        self.seed = seed
        self._rng = np.random.default_rng(seed)

    def reset(self) -> None:
        """RNG state를 초기 seed로 되돌린다 (재현성 보장)."""
        self._rng = np.random.default_rng(self.seed)

    def generate(
        self,
        scenario: ScenarioType,
        n_frames: int,
        start_timestamp_ms: int = 1_700_000_000_000,
    ) -> list[CSIFrame]:
        """시나리오별 N 프레임 합성.

        Args:
            scenario: empty / breathing / motion / env_noise
            n_frames: 합성할 프레임 개수 (>= 1)
            start_timestamp_ms: 첫 프레임 timestamp (ms 단위, UTC ms)

        Returns:
            list[CSIFrame] of length n_frames

        Raises:
            ValueError: scenario 미지원 또는 n_frames < 1
        """
        if scenario not in VALID_SCENARIOS:
            raise ValueError(
                f"scenario '{scenario}' invalid. Must be one of {VALID_SCENARIOS}"
            )
        if n_frames < 1:
            raise ValueError(f"n_frames must be >= 1, got {n_frames}")

        # 공통 시간축 (초 단위)
        dt = 1.0 / self.sample_rate_hz
        t_sec = np.arange(n_frames, dtype=np.float64) * dt

        # 베이스라인 amplitude·phase + Gaussian noise
        amp = self.BASELINE_AMP + self._rng.normal(
            0.0, self.EMPTY_AMP_NOISE, (n_frames, self.subcarrier_count)
        )
        phase = self._rng.normal(
            0.0, self.EMPTY_PHASE_NOISE, (n_frames, self.subcarrier_count)
        )

        # 시나리오별 신호 추가
        if scenario == "empty":
            pass  # baseline + Gaussian only
        elif scenario == "breathing":
            sig = self.BREATHING_AMP_GAIN * np.sin(
                2.0 * np.pi * self.BREATHING_FREQ_HZ * t_sec
            )
            amp[:, self.BREATHING_AFFECTED] += sig[:, None]
        elif scenario == "motion":
            # 빠른 broadband (사람 동작 → multipath fast fluctuation, 모든 subcarrier)
            fast = self._rng.normal(
                0.0, self.MOTION_FAST_STD, (n_frames, self.subcarrier_count)
            )
            # 느린 drift (위치 이동 → 점진 변화) — random walk + tanh 발산 방지
            walk = self._rng.normal(
                0.0, self.MOTION_WALK_STD, (n_frames, self.subcarrier_count)
            ).cumsum(axis=0)
            walk -= walk.mean(axis=0, keepdims=True)
            amp += fast + self.MOTION_WALK_GAIN * np.tanh(walk * 0.05)
            phase += self._rng.normal(
                0.0, self.MOTION_PHASE_NOISE, (n_frames, self.subcarrier_count)
            )
        elif scenario == "env_noise":
            sig = self.ENV_AMP_GAIN * np.sin(
                2.0 * np.pi * self.ENV_FREQ_HZ * t_sec
            )
            amp[:, self.ENV_AFFECTED] += sig[:, None]

        # CSIFrame 생성 (Pydantic v2 검증 통과)
        timestamp_ms = (
            start_timestamp_ms + (t_sec * 1000.0).round().astype(np.int64)
        )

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


__all__ = ["MockCSIGenerator", "ScenarioType", "VALID_SCENARIOS"]
