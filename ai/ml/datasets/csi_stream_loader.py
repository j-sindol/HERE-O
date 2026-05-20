"""csi_stream JSONL → CSIFrame 변환 유틸리티.

csi_stream 포맷: complex_iq → amplitude/phase 변환
sampling: 20Hz → 10Hz 다운샘플링

사용법:
    from ml.datasets.csi_stream_loader import load_csi_stream_rows
    rows = load_csi_stream_rows(
        paths=['data/raw/real/csi_stream_0001.jsonl'],
        label=0,
        max_frames=3000,
    )
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import numpy as np

TARGET_FS = 10.0
SUBCARRIER_COUNT = 64


def _iq_to_amp_phase(
    values: list[list[float]],
    target: int = SUBCARRIER_COUNT,
) -> tuple[list[float], list[float]]:
    """complex IQ → amplitude, phase (target 서브캐리어 수로 보간/샘플링)."""
    arr = np.array(values, dtype=np.float32)  # (sc, 2)
    n = arr.shape[0]
    if n != target:
        # 등간격 인덱스로 리샘플 (e.g. 128→64: 짝수 인덱스만)
        idx = np.linspace(0, n - 1, target, dtype=int)
        arr = arr[idx]
    I, Q = arr[:, 0], arr[:, 1]
    amplitude = np.sqrt(I**2 + Q**2).tolist()
    phase = np.arctan2(Q, I).tolist()
    return amplitude, phase


def load_csi_stream_rows(
    paths: list[str | Path],
    label: int = 0,
    max_frames: int | None = 3000,
    resample_hz: float = TARGET_FS,
) -> list[dict]:
    """csi_stream JSONL → 표준 row 리스트 (label 포함).

    가장 프레임이 많은 link_id 하나만 사용.

    Returns:
        [{'timestamp_ms', 'subcarrier_count', 'amplitude', 'phase',
          'rssi_dbm', 'link_id', 'label'}, ...]
    """
    link_rows: dict[str, list[dict]] = {}
    raw_fs: float = 20.0

    for path in paths:
        path = Path(path)
        if not path.exists():
            print(f"  [csi_stream_loader] 파일 없음: {path}")
            continue

        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue

                csi = obj.get("csi", {})
                values = csi.get("values", [])
                sc = csi.get("subcarrier_count", 0)
                if sc not in (SUBCARRIER_COUNT, 128) or len(values) != sc:
                    continue

                link_id = obj.get("link_id", "unknown")
                raw_fs = float(obj.get("fs_hz", 20.0))
                amp, phase = _iq_to_amp_phase(values, target=SUBCARRIER_COUNT)

                link_rows.setdefault(link_id, []).append({
                    "timestamp_ms": int(obj.get("timestamp_ms", 0)),
                    "subcarrier_count": SUBCARRIER_COUNT,
                    "amplitude": amp,
                    "phase": phase,
                    "rssi_dbm": int(obj.get("rssi", -50)),
                    "link_id": link_id,
                    "label": label,
                })

                # 조기 종료: 가장 많은 link가 충분한 프레임을 가지면 중단
                if max_frames:
                    best_count = max(len(v) for v in link_rows.values())
                    if best_count >= max_frames * 2:  # 다운샘플 후에도 max_frames 이상 확보
                        break

    if not link_rows:
        return []

    best_link = max(link_rows, key=lambda k: len(link_rows[k]))
    rows = sorted(link_rows[best_link], key=lambda r: r["timestamp_ms"])

    # 다운샘플링
    if raw_fs > resample_hz:
        step = max(1, round(raw_fs / resample_hz))
        rows = rows[::step]

    if max_frames is not None:
        rows = rows[:max_frames]

    print(f"  [csi_stream] link={best_link} rows={len(rows)} label={label}")
    return rows
