from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .loader import LabelSession, extract_label_sessions, iter_raw_frame_records, load_jsonl


EXPECTED_DIRECTED_LINKS_8_NODE = 8 * 7


@dataclass(frozen=True)
class SessionQuality:
    session_id: str
    scenario_id: str | None
    occupancy_label: int | None
    location_label: int | None
    breathing_label: str | None
    duration_seconds: float
    frame_count: int
    link_count: int
    bad_json_count: int
    csi_length_counts: dict[int, int]
    tx_seen: dict[int, int]
    rx_seen: dict[int, int]
    mean_rssi: float | None
    mean_zero_ratio: float | None
    amp_mean: float | None
    amp_std: float | None
    expected_link_count: int = EXPECTED_DIRECTED_LINKS_8_NODE

    @property
    def link_coverage_ratio(self) -> float:
        if self.expected_link_count <= 0:
            return 0.0
        return self.link_count / self.expected_link_count

    def as_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "scenario_id": self.scenario_id,
            "occupancy_label": self.occupancy_label,
            "location_label": self.location_label,
            "breathing_label": self.breathing_label,
            "duration_seconds": self.duration_seconds,
            "frame_count": self.frame_count,
            "link_count": self.link_count,
            "expected_link_count": self.expected_link_count,
            "link_coverage_ratio": self.link_coverage_ratio,
            "bad_json_count": self.bad_json_count,
            "csi_length_counts": self.csi_length_counts,
            "tx_seen": self.tx_seen,
            "rx_seen": self.rx_seen,
            "mean_rssi": self.mean_rssi,
            "mean_zero_ratio": self.mean_zero_ratio,
            "amp_mean": self.amp_mean,
            "amp_std": self.amp_std,
        }


class _Accumulator:
    def __init__(self, session: LabelSession) -> None:
        self.session = session
        self.frame_count = 0
        self.links: set[str] = set()
        self.csi_lengths: Counter[int] = Counter()
        self.tx_seen: Counter[int] = Counter()
        self.rx_seen: Counter[int] = Counter()
        self.rssi_sum = 0.0
        self.rssi_count = 0
        self.zero_ratio_sum = 0.0
        self.amp_sum = 0.0
        self.amp_sq_sum = 0.0
        self.amp_count = 0

    def add(self, frame) -> None:
        amp = frame.amplitude.astype(np.float64, copy=False)
        self.frame_count += 1
        self.links.add(frame.link_id)
        self.csi_lengths[frame.subcarrier_count] += 1
        self.tx_seen[frame.tx_esp_num] += 1
        self.rx_seen[frame.rx_esp_num] += 1
        if frame.rssi is not None:
            self.rssi_sum += frame.rssi
            self.rssi_count += 1
        self.zero_ratio_sum += frame.zero_ratio
        self.amp_sum += float(amp.sum())
        self.amp_sq_sum += float(np.square(amp).sum())
        self.amp_count += int(amp.size)

    def finish(self, bad_json_count: int) -> SessionQuality:
        amp_mean = self.amp_sum / self.amp_count if self.amp_count else None
        if self.amp_count and amp_mean is not None:
            amp_var = max(0.0, self.amp_sq_sum / self.amp_count - amp_mean**2)
            amp_std = float(np.sqrt(amp_var))
        else:
            amp_std = None
        return SessionQuality(
            session_id=self.session.session_id,
            scenario_id=self.session.scenario_id,
            occupancy_label=self.session.occupancy_label,
            location_label=self.session.location_label,
            breathing_label=self.session.breathing_label,
            duration_seconds=self.session.duration_seconds,
            frame_count=self.frame_count,
            link_count=len(self.links),
            bad_json_count=bad_json_count,
            csi_length_counts=dict(sorted(self.csi_lengths.items())),
            tx_seen=dict(sorted(self.tx_seen.items())),
            rx_seen=dict(sorted(self.rx_seen.items())),
            mean_rssi=(self.rssi_sum / self.rssi_count) if self.rssi_count else None,
            mean_zero_ratio=(self.zero_ratio_sum / self.frame_count) if self.frame_count else None,
            amp_mean=amp_mean,
            amp_std=amp_std,
        )


def summarize_sessions(
    raw_dir: str | Path,
    events_path: str | Path,
    *,
    sessions: list[LabelSession] | None = None,
) -> list[SessionQuality]:
    if sessions is None:
        sessions = extract_label_sessions(load_jsonl(events_path))
    accs = {session.session_id: _Accumulator(session) for session in sessions}
    sorted_sessions = sorted(sessions, key=lambda s: s.start_ms)
    bad_json_count = 0

    for frame, exc in iter_raw_frame_records(raw_dir):
        if exc is not None or frame is None:
            bad_json_count += 1
            continue
        for session in sorted_sessions:
            if session.contains(frame.timestamp_ms):
                accs[session.session_id].add(frame)
                break

    return [accs[session.session_id].finish(bad_json_count) for session in sorted_sessions]


def label_distribution(summaries: list[SessionQuality]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = defaultdict(dict)
    for field in ("occupancy_label", "location_label", "breathing_label", "scenario_id"):
        counts = Counter(str(getattr(summary, field)) for summary in summaries)
        out[field] = dict(sorted(counts.items()))
    return dict(out)
