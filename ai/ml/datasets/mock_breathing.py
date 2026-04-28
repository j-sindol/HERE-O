"""M2 호흡 감지 목업 데이터 생성기.

설계:
  label=0: 위상 = 핑크 노이즈만 (랜덤, 피크 없음)
  label=1: 위상 = 사인파(강함) + 핑크 노이즈(약함)
           → 호흡 주파수에 명확한 FFT 피크

ESP32-S3: 서브캐리어 64개, 10Hz, 30초=300프레임
"""

from __future__ import annotations

import time
import numpy as np

from .schema_input import CSIFrame

SUBCARRIER_COUNT = 64
SAMPLE_RATE_HZ = 10
WINDOW_SEC = 30
WINDOW_FRAMES = SAMPLE_RATE_HZ * WINDOW_SEC  # 300

BREATH_FREQ_MIN = 0.2
BREATH_FREQ_MAX = 0.4


def _make_frame(amp, phase, ts, seq):
    return CSIFrame(
        building_id="B001", household_id="H001", node_id=1,
        link_id="rx-tx", timestamp_ms=ts, sequence_number=seq,
        subcarrier_count=SUBCARRIER_COUNT,
        amplitude=amp, phase=phase, channel=11, rssi_dbm=-50,
    )


def _pink_noise(n: int, rng: np.random.Generator, scale: float = 1.0) -> np.ndarray:
    """1/f 핑크 노이즈 (랜덤 워크)."""
    white = rng.standard_normal(n)
    walk = np.cumsum(white)
    walk -= walk.mean()
    std = walk.std()
    if std > 1e-10:
        walk = walk / std * scale
    return walk


def generate_no_breathing(
    n_frames: int = WINDOW_FRAMES,
    noise_scale: float = 0.5,
    base_amplitude: float = 20.0,
    rng: np.random.Generator | None = None,
) -> list[CSIFrame]:
    """호흡 없음: 위상 = 핑크 노이즈 (넓은 스펙트럼)."""
    if rng is None:
        rng = np.random.default_rng(42)

    t0_ms = int(time.time() * 1000)
    interval_ms = 1000 // SAMPLE_RATE_HZ
    frames = []

    phase_mat = np.zeros((n_frames, SUBCARRIER_COUNT))
    amp_mat = np.full((n_frames, SUBCARRIER_COUNT), base_amplitude)

    for sc in range(SUBCARRIER_COUNT):
        phase_mat[:, sc] = _pink_noise(n_frames, rng, scale=noise_scale)
        amp_mat[:, sc] += rng.standard_normal(n_frames) * 0.02 * base_amplitude

    for i in range(n_frames):
        frames.append(_make_frame(
            amp=amp_mat[i].tolist(),
            phase=phase_mat[i].tolist(),
            ts=t0_ms + i * interval_ms,
            seq=i,
        ))
    return frames


def generate_breathing(
    n_frames: int = WINDOW_FRAMES,
    bpm: float = 15.0,
    phase_amplitude: float = 1.0,
    noise_scale: float = 0.1,
    base_amplitude: float = 20.0,
    n_sensitive: int = 20,
    rng: np.random.Generator | None = None,
) -> list[CSIFrame]:
    """호흡 있음: 민감 서브캐리어 = 사인파 + 약한 노이즈."""
    if rng is None:
        rng = np.random.default_rng(42)

    sensitive = set(rng.choice(SUBCARRIER_COUNT, size=n_sensitive, replace=False).tolist())

    freq_hz = bpm / 60.0
    t = np.arange(n_frames) / SAMPLE_RATE_HZ
    sine = np.sin(2 * np.pi * freq_hz * t) * phase_amplitude

    t0_ms = int(time.time() * 1000)
    interval_ms = 1000 // SAMPLE_RATE_HZ
    frames = []

    phase_mat = np.zeros((n_frames, SUBCARRIER_COUNT))
    amp_mat = np.full((n_frames, SUBCARRIER_COUNT), base_amplitude)

    for sc in range(SUBCARRIER_COUNT):
        if sc in sensitive:
            # 사인파(강) + 약한 핑크 노이즈
            phase_mat[:, sc] = sine + _pink_noise(n_frames, rng, scale=noise_scale)
        else:
            # 핑크 노이즈만 (비민감 서브캐리어)
            phase_mat[:, sc] = _pink_noise(n_frames, rng, scale=noise_scale * 2)
        amp_mat[:, sc] += rng.standard_normal(n_frames) * 0.02 * base_amplitude

    for i in range(n_frames):
        frames.append(_make_frame(
            amp=amp_mat[i].tolist(),
            phase=phase_mat[i].tolist(),
            ts=t0_ms + i * interval_ms,
            seq=i,
        ))
    return frames


def generate_dataset(
    n_sessions_per_class: int = 50,
    n_frames: int = WINDOW_FRAMES,
    seed: int = 42,
) -> tuple[list[list[CSIFrame]], list[int]]:
    rng = np.random.default_rng(seed)
    sessions, labels = [], []

    for _ in range(n_sessions_per_class):
        sessions.append(generate_no_breathing(
            n_frames=n_frames,
            noise_scale=rng.uniform(0.3, 0.6),
            rng=rng,
        ))
        labels.append(0)

    for _ in range(n_sessions_per_class):
        sessions.append(generate_breathing(
            n_frames=n_frames,
            bpm=rng.uniform(12.0, 24.0),
            phase_amplitude=rng.uniform(0.8, 1.5),
            noise_scale=rng.uniform(0.05, 0.15),
            rng=rng,
        ))
        labels.append(1)

    return sessions, labels


def frames_to_numpy(frames: list[CSIFrame]) -> np.ndarray:
    amp = np.array([f.amplitude for f in frames])
    phase = np.array([f.phase for f in frames])
    return np.concatenate([amp, phase], axis=1)
