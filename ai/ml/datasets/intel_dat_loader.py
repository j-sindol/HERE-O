"""Intel IWL5300 .dat 파일 → CSIFrame 변환 유틸리티.

30 서브캐리어 → 64 서브캐리어 선형 보간 포함.

사용법:
    from intel_dat_loader import load_dat_as_sessions
    sessions, labels = load_dat_as_sessions(
        dat_path='3breaths.dat',
        segments=[
            (0.0, 5.5, 0),   # (시작초, 끝초, label)
            (5.5, 8.0, 1),
            (8.0, 13.0, 0),
            (13.0, 14.8, 1),
        ],
        window_sec=3.0,
    )
"""

from __future__ import annotations

import time
import numpy as np
from scipy.interpolate import interp1d


TARGET_SUBCARRIERS = 64
SAMPLE_RATE_HZ = 10


def interpolate_subcarriers(
    data: np.ndarray,
    src: int = 30,
    dst: int = TARGET_SUBCARRIERS,
) -> np.ndarray:
    """서브캐리어 수 보간.

    Args:
        data: (n_frames, src) 또는 (src,)
    Returns:
        (n_frames, dst) 또는 (dst,)
    """
    x_src = np.linspace(0, 1, src)
    x_dst = np.linspace(0, 1, dst)

    if data.ndim == 1:
        return interp1d(x_src, data, kind='linear')(x_dst)

    result = np.zeros((data.shape[0], dst))
    for i in range(data.shape[0]):
        result[i] = interp1d(x_src, data[i], kind='linear')(x_dst)
    return result


def load_dat(dat_path: str) -> dict:
    """Intel .dat 파일 파싱.

    Returns:
        {
            'amp': (n_frames, 30) float32,
            'phase': (n_frames, 30) float32,
            'timestamps': (n_frames,) float64 (초),
            'fs': float (Hz),
        }
    """
    try:
        import csiread
    except ImportError:
        raise ImportError("pip install csiread")

    csidata = csiread.Intel(dat_path, nrxnum=3, ntxnum=2, pl_size=0)
    csidata.read()

    raw = csidata.get_scaled_csi()  # (n_frames, 30, 3, 2) complex
    amp = np.abs(raw[:, :, 0, 0]).astype(np.float32)
    phase = np.angle(raw[:, :, 0, 0]).astype(np.float32)

    ts = (csidata.timestamp_low - csidata.timestamp_low[0]) / 1e6
    fs = len(ts) / ts[-1]

    return {'amp': amp, 'phase': phase, 'timestamps': ts, 'fs': fs}


def dat_to_csiframes(
    dat_path: str,
    start_sec: float = 0.0,
    end_sec: float | None = None,
    resample_hz: float = SAMPLE_RATE_HZ,
) -> list:
    """Intel .dat 구간 → CSIFrame 리스트."""
    try:
        import sys
        sys.path.insert(0, '.')
        from ai.ml.datasets.schema_input import CSIFrame
    except ImportError:
        raise ImportError("ai 패키지 경로를 확인하세요.")

    data = load_dat(dat_path)
    ts = data['timestamps']
    amp_30 = data['amp']
    phase_30 = data['phase']

    mask = ts >= start_sec
    if end_sec is not None:
        mask &= ts <= end_sec
    ts = ts[mask]
    amp_30 = amp_30[mask]
    phase_30 = phase_30[mask]

    if len(ts) == 0:
        return []

    step = max(1, int(data['fs'] / resample_hz))
    ts = ts[::step]
    amp_30 = amp_30[::step]
    phase_30 = phase_30[::step]

    amp_64 = interpolate_subcarriers(amp_30)
    phase_64 = interpolate_subcarriers(phase_30)

    t0_ms = int(time.time() * 1000)
    interval_ms = int(1000 / resample_hz)
    frames = []

    for i, (a, p) in enumerate(zip(amp_64, phase_64)):
        frames.append(CSIFrame(
            building_id="B001",
            household_id="H001",
            node_id=1,
            link_id="rx-tx",
            timestamp_ms=t0_ms + i * interval_ms,
            sequence_number=i,
            subcarrier_count=TARGET_SUBCARRIERS,
            amplitude=a.tolist(),
            phase=p.tolist(),
            channel=11,
            rssi_dbm=-50,
        ))

    return frames


def load_dat_as_sessions(
    dat_path: str,
    segments: list[tuple[float, float, int]],
    window_sec: float = 3.0,
    resample_hz: float = SAMPLE_RATE_HZ,
) -> tuple[list, list]:
    """구간 정의로 세션 데이터셋 생성.

    Args:
        dat_path: .dat 파일 경로
        segments: [(start_sec, end_sec, label), ...]
        window_sec: 세션 윈도우 크기 (초)
        resample_hz: 목표 샘플링

    Returns:
        (sessions, labels)
    """
    window_frames = int(window_sec * resample_hz)
    sessions, labels = [], []

    for start, end, label in segments:
        frames = dat_to_csiframes(dat_path, start, end, resample_hz)
        step = window_frames // 2
        for i in range(0, len(frames) - window_frames + 1, step):
            sessions.append(frames[i:i + window_frames])
            labels.append(label)

    return sessions, labels


def load_real_data(jsonl_path: str, baseline_path: str | None = None) -> dict:
    """Intel .dat JSONL 프레임 로드 (레거시 호환 래퍼 — Hereo JSONL 사용 권장).

    compare_m2.py --real-data 옵션에서 호출.
    jsonl_path가 디렉터리이면 Hereo JSONL 형식으로 위임.
    """
    from pathlib import Path
    p = Path(jsonl_path)
    if p.is_dir():
        from .hereo_loader import load_real_data as _hereo_load
        return _hereo_load(p)
    raise NotImplementedError(
        "Intel .dat JSONL 형식은 미지원. --hereo-data 옵션으로 Hereo 디렉터리를 지정하세요."
    )


def load_labeled_real_data(
    jsonl_path: str,
    window_frames: int = 600,
    step_frames: int | None = None,
) -> tuple[list, list]:
    """Intel .dat JSONL → 라벨링된 세션 (레거시 호환 래퍼).

    jsonl_path가 디렉터리이면 Hereo JSONL 형식으로 위임.
    """
    from pathlib import Path
    p = Path(jsonl_path)
    if p.is_dir():
        from .hereo_loader import load_labeled_hereo_data
        target_fs = 20.0
        window_sec = window_frames / target_fs
        step_sec = (step_frames / target_fs) if step_frames else None
        return load_labeled_hereo_data(p, window_sec=window_sec, step_sec=step_sec)
    raise NotImplementedError(
        "Intel .dat JSONL 형식은 미지원. --hereo-data 옵션으로 Hereo 디렉터리를 지정하세요."
    )


if __name__ == "__main__":
    # 3breaths.dat 구간 분석 결과
    SEGMENTS = [
        (0.0,  5.5,  0),
        (5.5,  8.0,  1),
        (8.0,  13.0, 0),
        (13.0, 14.8, 1),
    ]

    sessions, labels = load_dat_as_sessions(
        dat_path="3breaths.dat",
        segments=SEGMENTS,
        window_sec=3.0,
    )

    from collections import Counter
    print(f"세션: {len(sessions)}개  label={Counter(labels)}")
    if sessions:
        print(f"프레임/세션: {len(sessions[0])}")
        print(f"서브캐리어: {sessions[0][0].subcarrier_count}")
