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


def load_real_data(
    jsonl_path: str | Path,
    baseline_path: str | Path | None = None,
) -> dict[str, list]:
    """비라벨 frames_all.jsonl → link별 CSIFrame 리스트.

    Returns:
        { link_id: [CSIFrame, ...] }
    """
    import json
    from pathlib import Path as _Path

    try:
        from ml.datasets.schema_input import CSIFrame
    except ImportError:
        import sys
        sys.path.insert(0, str(_Path(__file__).parents[2]))
        from ml.datasets.schema_input import CSIFrame

    link_frames: dict[str, list] = {}
    with open(jsonl_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if (r.get("subcarrier_count") == 64
                    and len(r.get("amplitude", [])) == 64
                    and len(r.get("phase", [])) == 64):
                link_id = r.get("link_id", "unknown")
                try:
                    frame = CSIFrame(
                        building_id=r.get("building_id", "B001"),
                        household_id=r.get("household_id", "H001"),
                        node_id=int(r.get("node_id", 1)),
                        link_id=link_id,
                        timestamp_ms=int(r["timestamp_ms"]),
                        sequence_number=int(r.get("sequence_number", 0)),
                        subcarrier_count=64,
                        amplitude=r["amplitude"],
                        phase=r["phase"],
                        channel=int(r.get("channel", 1)),
                        rssi_dbm=int(r.get("rssi_dbm", -50)),
                    )
                    link_frames.setdefault(link_id, []).append(frame)
                except Exception:
                    continue

    return link_frames


def load_labeled_real_data(
    path: str | Path,
    window_frames: int = 300,
    step_frames: int | None = None,
) -> tuple[list, list]:
    """라벨 포함 frames_all.jsonl → 슬라이딩 윈도우 세션.

    label 블록이 섞이는 구간은 제외.

    Args:
        path: label 필드 포함 JSONL 경로
        window_frames: 세션 윈도우 크기 (프레임)
        step_frames: 슬라이딩 스텝 (None → window_frames // 2)

    Returns:
        (sessions, labels) where each session = list[CSIFrame]
    """
    import json
    from collections import Counter as _Counter
    from pathlib import Path as _Path

    try:
        from ml.datasets.schema_input import CSIFrame
    except ImportError:
        import sys
        sys.path.insert(0, str(_Path(__file__).parents[2]))
        from ml.datasets.schema_input import CSIFrame

    if step_frames is None:
        step_frames = window_frames // 2

    rows: list[dict] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if (r.get("subcarrier_count") == 64
                    and len(r.get("amplitude", [])) == 64
                    and len(r.get("phase", [])) == 64
                    and "label" in r):
                rows.append(r)

    if not rows:
        return [], []

    # 가장 많은 link_id 선택
    link_cnt = _Counter(r.get("link_id", "unknown") for r in rows)
    best_link = link_cnt.most_common(1)[0][0]
    rows = [r for r in rows if r.get("link_id", "unknown") == best_link]
    rows.sort(key=lambda r: r["timestamp_ms"])

    sessions: list = []
    labels: list[int] = []
    for i in range(0, len(rows) - window_frames + 1, step_frames):
        chunk = rows[i: i + window_frames]
        label_set = {r["label"] for r in chunk}
        if len(label_set) > 1:
            continue  # 라벨 혼재 구간 제외

        frames = []
        for r in chunk:
            try:
                frames.append(CSIFrame(
                    building_id=r.get("building_id", "B001"),
                    household_id=r.get("household_id", "H001"),
                    node_id=int(r.get("node_id", 1)),
                    link_id=r.get("link_id", "link"),
                    timestamp_ms=int(r["timestamp_ms"]),
                    sequence_number=int(r.get("sequence_number", 0)),
                    subcarrier_count=64,
                    amplitude=r["amplitude"],
                    phase=r["phase"],
                    channel=int(r.get("channel", 1)),
                    rssi_dbm=int(r.get("rssi_dbm", -50)),
                ))
            except Exception:
                break
        else:
            sessions.append(frames)
            labels.append(chunk[0]["label"])

    return sessions, labels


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
