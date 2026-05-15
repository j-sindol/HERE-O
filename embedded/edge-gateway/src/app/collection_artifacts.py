from __future__ import annotations

import bisect
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class RawFrame:
    timestamp_ms: int
    summary: dict[str, Any]


def build_collection_artifacts(
    day_dir: Path,
    *,
    window_ms: int = 3000,
    context_limit: int = 24,
    write_matched: bool = True,
) -> dict[str, Any]:
    events_path = day_dir / "events.jsonl"
    run_meta_path = day_dir / "run_meta.json"
    events = _load_events(events_path) if events_path.exists() else []
    frames = _load_raw_frames(day_dir)
    labeled_events = [
        _match_event(
            event,
            frames,
            window_ms=window_ms,
            context_limit=context_limit,
        )
        for event in events
    ]
    if write_matched:
        _write_jsonl(day_dir / "events_matched.jsonl", labeled_events)

    run_meta = None
    if run_meta_path.exists():
        try:
            run_meta = json.loads(run_meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            run_meta = None

    return {
        "type": "collection_artifacts",
        "artifact_format": "hereo_collection_artifacts_v1",
        "generated_at": _utc_now(),
        "day_dir": str(day_dir),
        "events_path": str(events_path) if events_path.exists() else None,
        "labeled_events_path": str(day_dir / "events_matched.jsonl"),
        "run_meta_path": str(run_meta_path) if run_meta_path.exists() else None,
        "run_meta": run_meta,
        "events": events,
        "labeled_events": labeled_events,
        "match_summary": _match_summary(events, frames, labeled_events, window_ms),
    }


def _load_events(path: Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        events.append(json.loads(line))
    return events


def _load_raw_frames(day_dir: Path) -> list[RawFrame]:
    frames: list[RawFrame] = []
    for path in sorted(day_dir.glob("csi_stream_*.jsonl")):
        with path.open("r", encoding="utf-8") as fp:
            for line in fp:
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                timestamp_ms = _timestamp_ms(record)
                if timestamp_ms is None:
                    continue
                frames.append(RawFrame(timestamp_ms, _frame_summary(record, path)))
    frames.sort(key=lambda item: item.timestamp_ms)
    return frames


def _match_event(
    event: dict[str, Any],
    frames: list[RawFrame],
    *,
    window_ms: int,
    context_limit: int,
) -> dict[str, Any]:
    record = dict(event)
    event_ts = _timestamp_ms(record)
    record["event_csi_match_status"] = "no_event_timestamp"
    record["matched_raw_csi_frame"] = None
    record["matched_raw_csi_context"] = []
    record["matched_raw_csi_window_ms"] = window_ms
    record["matched_raw_csi_window_frame_count"] = 0
    record["matched_raw_csi_within_window"] = False
    record["event_to_matched_raw_csi_delta_ms"] = None
    record["event_to_matched_raw_csi_abs_delta_ms"] = None
    record["matched_at"] = _utc_now()
    record["event_match_mode"] = "postprocess_nearest_timestamp"

    if event_ts is None:
        return record
    if not frames:
        record["event_csi_match_status"] = "no_raw_csi_frames"
        return record

    frame_times = [frame.timestamp_ms for frame in frames]
    insert_at = bisect.bisect_left(frame_times, event_ts)
    candidate_indices = []
    if insert_at < len(frames):
        candidate_indices.append(insert_at)
    if insert_at > 0:
        candidate_indices.append(insert_at - 1)

    nearest_index = min(
        candidate_indices,
        key=lambda index: (
            abs(event_ts - frames[index].timestamp_ms),
            frames[index].timestamp_ms,
        ),
    )
    nearest = frames[nearest_index]
    delta_ms = event_ts - nearest.timestamp_ms
    abs_delta_ms = abs(delta_ms)

    left = bisect.bisect_left(frame_times, event_ts - window_ms)
    right = bisect.bisect_right(frame_times, event_ts + window_ms)
    window_frames = frames[left:right]
    closest_context = sorted(
        window_frames,
        key=lambda frame: (abs(event_ts - frame.timestamp_ms), frame.timestamp_ms),
    )[:context_limit]

    record["event_csi_match_status"] = "matched"
    record["matched_raw_csi_frame"] = nearest.summary
    record["matched_raw_csi_context"] = [
        frame.summary for frame in sorted(closest_context, key=lambda frame: frame.timestamp_ms)
    ]
    record["matched_raw_csi_window_frame_count"] = len(window_frames)
    record["matched_raw_csi_within_window"] = abs_delta_ms <= window_ms
    record["event_to_matched_raw_csi_delta_ms"] = delta_ms
    record["event_to_matched_raw_csi_abs_delta_ms"] = abs_delta_ms
    return record


def _match_summary(
    events: list[dict[str, Any]],
    frames: list[RawFrame],
    labeled_events: list[dict[str, Any]],
    window_ms: int,
) -> dict[str, Any]:
    deltas = [
        event["event_to_matched_raw_csi_abs_delta_ms"]
        for event in labeled_events
        if isinstance(event.get("event_to_matched_raw_csi_abs_delta_ms"), int)
    ]
    summary: dict[str, Any] = {
        "event_count": len(events),
        "raw_frame_count": len(frames),
        "labeled_event_count": len(labeled_events),
        "match_window_ms": window_ms,
        "within_window_count": sum(
            1 for event in labeled_events if event.get("matched_raw_csi_within_window")
        ),
    }
    if deltas:
        summary.update(
            {
                "delta_min_ms": min(deltas),
                "delta_p50_ms": _percentile(deltas, 0.50),
                "delta_p95_ms": _percentile(deltas, 0.95),
                "delta_max_ms": max(deltas),
            }
        )
    return summary


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as fp:
        for row in rows:
            fp.write(json.dumps(row, ensure_ascii=True, separators=(",", ":")) + "\n")


def _timestamp_ms(record: dict[str, Any]) -> int | None:
    value = record.get("timestamp_ms")
    if value is not None:
        try:
            return int(value)
        except (TypeError, ValueError):
            pass

    timestamp = record.get("timestamp")
    if not timestamp:
        return None
    try:
        return int(datetime.fromisoformat(str(timestamp).replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def _frame_summary(record: dict[str, Any], path: Path) -> dict[str, Any]:
    csi = record.get("csi") or {}
    return {
        "timestamp_ms": _timestamp_ms(record),
        "timestamp": record.get("timestamp"),
        "timestamp_source": record.get("timestamp_source"),
        "rpi_to_esp_delta_ms": record.get("rpi_to_esp_delta_ms"),
        "mode": record.get("mode"),
        "link_id": record.get("link_id"),
        "tx_esp_num": record.get("tx_esp_num"),
        "rx_esp_num": record.get("rx_esp_num"),
        "tx_mac": record.get("tx_mac"),
        "rx_mac": record.get("rx_mac"),
        "seq": record.get("seq"),
        "rssi": record.get("rssi"),
        "freq_mhz": record.get("freq_mhz"),
        "subcarrier_count": csi.get("subcarrier_count"),
        "source_path": str(path),
    }


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _percentile(values: list[int], ratio: float) -> int:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int((len(ordered) - 1) * ratio))]
