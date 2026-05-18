from __future__ import annotations

from dataclasses import dataclass
import gzip
import json
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping

import numpy as np


JsonMap = Mapping[str, Any]


@dataclass(frozen=True)
class LabelSession:
    session_id: str
    start_ms: int
    end_ms: int
    scenario_id: str | None = None
    scenario_name: str | None = None
    occupancy_label: int | None = None
    location_label: int | None = None
    location_schema: str | None = None
    breathing_label: str | None = None
    person_count: int | None = None
    state_label: str | None = None
    source_event_type: str | None = None

    @property
    def duration_seconds(self) -> float:
        return max(0.0, (self.end_ms - self.start_ms) / 1000.0)

    def contains(self, timestamp_ms: int) -> bool:
        return self.start_ms <= timestamp_ms < self.end_ms


@dataclass(frozen=True)
class RealCsiFrame:
    timestamp_ms: int
    link_id: str
    tx_esp_num: int
    rx_esp_num: int
    csi: np.ndarray
    rssi: float | None = None
    fs_hz: float | None = None
    seq: int | None = None
    run_id: str | None = None
    mode: str | None = None
    tx_mac: str | None = None
    rx_mac: str | None = None

    @property
    def subcarrier_count(self) -> int:
        return int(self.csi.shape[0])

    @property
    def amplitude(self) -> np.ndarray:
        return np.abs(self.csi)

    @property
    def zero_ratio(self) -> float:
        if self.csi.size == 0:
            return 1.0
        return float(np.count_nonzero(self.csi == 0) / self.csi.size)


def iter_jsonl(path: str | Path) -> Iterator[dict[str, Any]]:
    with Path(path).open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            yield json.loads(line)


def load_jsonl(path: str | Path) -> list[dict[str, Any]]:
    return list(iter_jsonl(path))


def parse_csi_iq(csi_payload: JsonMap) -> np.ndarray:
    if csi_payload.get("format") != "complex_iq":
        raise ValueError(f"unsupported CSI format: {csi_payload.get('format')!r}")
    values = np.asarray(csi_payload.get("values"), dtype=np.float32)
    if values.ndim != 2 or values.shape[1] != 2:
        raise ValueError(f"CSI values must be shaped (subcarrier, 2), got {values.shape}")
    return (values[:, 0] + 1j * values[:, 1]).astype(np.complex64, copy=False)


def parse_raw_frame(row: JsonMap) -> RealCsiFrame:
    csi = parse_csi_iq(row["csi"])
    return RealCsiFrame(
        timestamp_ms=int(row["timestamp_ms"]),
        link_id=str(row["link_id"]),
        tx_esp_num=int(row["tx_esp_num"]),
        rx_esp_num=int(row["rx_esp_num"]),
        csi=csi,
        rssi=_optional_float(row.get("rssi")),
        fs_hz=_optional_float(row.get("fs_hz")),
        seq=_optional_int(row.get("seq")),
        run_id=_optional_str(row.get("run_id")),
        mode=_optional_str(row.get("mode")),
        tx_mac=_optional_str(row.get("tx_mac")),
        rx_mac=_optional_str(row.get("rx_mac")),
    )


def iter_raw_frame_records(raw_dir: str | Path) -> Iterator[tuple[RealCsiFrame | None, Exception | None]]:
    jsonl_paths = sorted(Path(raw_dir).glob("csi_stream_*.jsonl"))
    jsonl_names = {path.name for path in jsonl_paths}
    gz_paths = [
        path
        for path in sorted(Path(raw_dir).glob("csi_stream_*.jsonl.gz"))
        if path.name.removesuffix(".gz") not in jsonl_names
    ]
    paths = [*jsonl_paths, *gz_paths]
    for path in sorted(paths):
        opener = gzip.open if path.suffix == ".gz" else Path.open
        with opener(path, "rt", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    yield parse_raw_frame(json.loads(line)), None
                except Exception as exc:  # JSON/schema faults are quality signals, not fatal for reports.
                    yield None, exc


def iter_raw_frames(raw_dir: str | Path) -> Iterator[RealCsiFrame]:
    for frame, exc in iter_raw_frame_records(raw_dir):
        if exc is None and frame is not None:
            yield frame


def extract_label_sessions(events: Iterable[JsonMap], *, allow_open: bool = False) -> list[LabelSession]:
    starts: dict[str, JsonMap] = {}
    labels: dict[str, JsonMap] = {}
    ends: dict[str, JsonMap] = {}

    for event in events:
        session_id = _optional_str(event.get("session_id"))
        if not session_id:
            continue
        event_type = _optional_str(event.get("event_type"))
        if event_type == "session_start":
            starts[session_id] = event
        elif event_type == "session_end":
            ends[session_id] = event
        elif _has_training_label(event):
            labels.setdefault(session_id, event)

    sessions: list[LabelSession] = []
    for session_id, start in starts.items():
        label = labels.get(session_id, {})
        end = ends.get(session_id)
        start_ms = _require_int(start.get("timestamp_ms"), f"{session_id}.start.timestamp_ms")
        end_ms = _end_ms_for(session_id, start, label, end, allow_open=allow_open)
        if end_ms <= start_ms:
            continue
        src = label or start
        sessions.append(
            LabelSession(
                session_id=session_id,
                start_ms=start_ms,
                end_ms=end_ms,
                scenario_id=_optional_str(src.get("scenario_id") or start.get("scenario_id")),
                scenario_name=_optional_str(src.get("scenario_name") or start.get("scenario_name")),
                occupancy_label=_optional_int(src.get("occupancy_label")),
                location_label=_optional_int(src.get("location_label")),
                location_schema=_optional_str(src.get("location_schema")),
                breathing_label=_optional_str(src.get("breathing_label")),
                person_count=_optional_int(src.get("person_count")),
                state_label=_optional_str(src.get("state_label")),
                source_event_type=_optional_str(src.get("event_type")),
            )
        )
    return sorted(sessions, key=lambda s: (s.start_ms, s.session_id))


def _end_ms_for(
    session_id: str,
    start: JsonMap,
    label: JsonMap,
    end: JsonMap | None,
    *,
    allow_open: bool,
) -> int:
    if end and end.get("timestamp_ms") is not None:
        return int(end["timestamp_ms"])
    for source in (label, start):
        if source.get("session_target_ended_at_ms") is not None:
            return int(source["session_target_ended_at_ms"])
    if allow_open:
        return int(start["timestamp_ms"])
    raise ValueError(f"session {session_id!r} has no session_end or target end")


def _has_training_label(event: JsonMap) -> bool:
    return any(
        event.get(key) is not None
        for key in ("occupancy_label", "location_label", "breathing_label", "state_label")
    )


def _require_int(value: Any, name: str) -> int:
    if value is None:
        raise ValueError(f"missing required integer: {name}")
    return int(value)


def _optional_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    return int(value)


def _optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    return float(value)


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text if text else None
