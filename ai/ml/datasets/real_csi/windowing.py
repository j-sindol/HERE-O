from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .loader import LabelSession, RealCsiFrame, iter_raw_frames


@dataclass
class _FeatureAccumulator:
    frame_count: int = 0
    rssi_sum: float = 0.0
    rssi_count: int = 0
    zero_ratio_sum: float = 0.0
    amp_mean_sum: float = 0.0
    amp_std_sum: float = 0.0

    def add(self, frame: RealCsiFrame) -> None:
        amp = frame.amplitude.astype(np.float64, copy=False)
        self.frame_count += 1
        if frame.rssi is not None:
            self.rssi_sum += frame.rssi
            self.rssi_count += 1
        self.zero_ratio_sum += frame.zero_ratio
        self.amp_mean_sum += float(amp.mean()) if amp.size else 0.0
        self.amp_std_sum += float(amp.std()) if amp.size else 0.0

    def emit(self, prefix: str) -> dict[str, float | int]:
        if self.frame_count == 0:
            return {}
        return {
            f"{prefix}frame_count": self.frame_count,
            f"{prefix}rssi_mean": self.rssi_sum / self.rssi_count if self.rssi_count else 0.0,
            f"{prefix}zero_ratio_mean": self.zero_ratio_sum / self.frame_count,
            f"{prefix}amp_mean": self.amp_mean_sum / self.frame_count,
            f"{prefix}amp_std_mean": self.amp_std_sum / self.frame_count,
        }


def build_window_feature_rows(
    raw_dir: str | Path,
    sessions: list[LabelSession],
    *,
    window_seconds: float = 10.0,
    stride_seconds: float = 5.0,
    warmup_seconds: float = 5.0,
    min_frames: int = 20,
) -> list[dict[str, Any]]:
    if window_seconds <= 0 or stride_seconds <= 0:
        raise ValueError("window_seconds and stride_seconds must be positive")

    windows = _make_windows(sessions, window_seconds, stride_seconds, warmup_seconds)
    global_acc: dict[tuple[str, int], _FeatureAccumulator] = defaultdict(_FeatureAccumulator)
    link_acc: dict[tuple[str, int], dict[str, _FeatureAccumulator]] = defaultdict(lambda: defaultdict(_FeatureAccumulator))

    for frame in iter_raw_frames(raw_dir):
        for session in sessions:
            if not session.contains(frame.timestamp_ms):
                continue
            win_idx = _window_index_for(
                frame.timestamp_ms,
                session.start_ms + int(warmup_seconds * 1000),
                window_seconds,
                stride_seconds,
            )
            if win_idx is None or (session.session_id, win_idx) not in windows:
                continue
            key = (session.session_id, win_idx)
            global_acc[key].add(frame)
            link_acc[key][frame.link_id].add(frame)
            break

    rows: list[dict[str, Any]] = []
    session_by_id = {session.session_id: session for session in sessions}
    for key, (start_ms, end_ms) in sorted(windows.items(), key=lambda item: (item[1][0], item[0])):
        acc = global_acc.get(key)
        if acc is None or acc.frame_count < min_frames:
            continue
        session = session_by_id[key[0]]
        row: dict[str, Any] = {
            "session_id": session.session_id,
            "window_index": key[1],
            "window_start_ms": start_ms,
            "window_end_ms": end_ms,
            "scenario_id": session.scenario_id,
            "occupancy_label": session.occupancy_label,
            "location_label": session.location_label,
            "location_schema": session.location_schema,
            "breathing_label": session.breathing_label,
            "person_count": session.person_count,
            "link_count": len(link_acc[key]),
        }
        row.update(acc.emit(""))
        for link_id, link_stats in sorted(link_acc[key].items()):
            row.update(link_stats.emit(f"link_{link_id}_"))
        rows.append(row)
    return rows


def _make_windows(
    sessions: list[LabelSession],
    window_seconds: float,
    stride_seconds: float,
    warmup_seconds: float,
) -> dict[tuple[str, int], tuple[int, int]]:
    window_ms = int(window_seconds * 1000)
    stride_ms = int(stride_seconds * 1000)
    warmup_ms = int(warmup_seconds * 1000)
    windows: dict[tuple[str, int], tuple[int, int]] = {}
    for session in sessions:
        start = session.start_ms + warmup_ms
        if start + window_ms > session.end_ms:
            continue
        idx = 0
        cursor = start
        while cursor + window_ms <= session.end_ms:
            windows[(session.session_id, idx)] = (cursor, cursor + window_ms)
            idx += 1
            cursor += stride_ms
    return windows


def _window_index_for(
    timestamp_ms: int,
    first_start_ms: int,
    window_seconds: float,
    stride_seconds: float,
) -> int | None:
    stride_ms = int(stride_seconds * 1000)
    window_ms = int(window_seconds * 1000)
    if timestamp_ms < first_start_ms:
        return None
    idx = (timestamp_ms - first_start_ms) // stride_ms
    win_start = first_start_ms + idx * stride_ms
    if win_start <= timestamp_ms < win_start + window_ms:
        return int(idx)
    return None
