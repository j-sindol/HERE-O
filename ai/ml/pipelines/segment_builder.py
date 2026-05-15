"""Build labeled CSI training segments from raw CSI and event JSONL files."""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable

from ml.pipelines.label_attacher import normalize_event_label, segment_tier_for_label
from ml.pipelines.quality_report import GateThresholds, compute_segment_quality, summarize_segments


BOUNDARY_ONLY_EVENTS = {"session_end"}


def build_labeled_segments(
    *,
    raw_paths: Iterable[Path],
    event_paths: Iterable[Path],
    thresholds: GateThresholds | None = None,
    expected_tx_count: int | None = None,
    expected_rx_count: int | None = None,
    generated_at: str | None = None,
    rule_version: str = "segment_rules_v0",
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Generate labeled segment records and a run-level quality report."""
    thresholds = thresholds or GateThresholds()
    generated_at = generated_at or datetime.now(UTC).isoformat()
    raw_paths = [Path(path) for path in raw_paths]
    event_paths = [Path(path) for path in event_paths]
    frames = _read_raw_frames(raw_paths)
    events = _read_events(event_paths)

    if not frames:
        raise ValueError("raw_paths contain no CSI frames")
    if not events:
        raise ValueError("event_paths contain no events")

    room_id = _first_non_empty([event.get("room_id") for event in events]) or str(frames[0].get("room_id"))
    run_id = _first_non_empty([event.get("run_id") for event in events]) or str(frames[0].get("run_id"))

    segments: list[dict[str, Any]] = []
    for index, event in enumerate(events):
        label = normalize_event_label(event)
        if label is None:
            continue

        start_ts_ms, end_ts_ms = _segment_bounds(event, events[index + 1 :], frames, thresholds, label)
        if end_ts_ms <= start_ts_ms:
            continue

        segment_frames = [
            frame for frame in frames if start_ts_ms <= int(frame["timestamp_ms"]) < end_ts_ms
        ]
        forced_status = "bad_segment_marker" if label == "bad_segment" else None
        quality = compute_segment_quality(
            segment_frames,
            thresholds,
            expected_tx_count=expected_tx_count,
            expected_rx_count=expected_rx_count,
            forced_status=forced_status,
        )
        base_tier = segment_tier_for_label(label)
        tier = "excluded" if quality["status"] != "good" else base_tier
        exclude_reason = quality["status"] if tier == "excluded" else None

        segments.append(
            {
                "schema_version": "labeled_segments_v1",
                "segment_id": _segment_id(run_id, label, start_ts_ms, end_ts_ms),
                "label": label,
                "tier": tier,
                "boundary_source": "event_only",
                "start_ts_ms": start_ts_ms,
                "end_ts_ms": end_ts_ms,
                "duration_ms": end_ts_ms - start_ts_ms,
                "anchor_event_ids": [str(event.get("event_id", ""))],
                "raw_csi_refs": _raw_refs(segment_frames, raw_paths),
                "quality": quality,
                "exclude_reason": exclude_reason,
                "collection_mode": _collection_mode(event, frames),
                "generated_at": generated_at,
                "rule_version": rule_version,
            }
        )

    report = {
        "schema_version": "segment_quality_report_v1",
        "report_id": f"segment-quality-{run_id}",
        "room_id": room_id,
        "run_id": run_id,
        "generated_at": generated_at,
        "rule_version": rule_version,
        "summary": summarize_segments(segments),
        "thresholds": thresholds.to_schema_dict(),
        "segments": [
            {
                "segment_id": segment["segment_id"],
                "label": segment["label"],
                "tier": segment["tier"],
                "quality_status": segment["quality"]["status"],
                "duration_ms": segment["duration_ms"],
                "frame_count": segment["quality"]["frame_count"],
                "exclude_reason": segment["exclude_reason"],
            }
            for segment in segments
        ],
    }
    return segments, report


def write_labeled_segments(path: Path, segments: list[dict[str, Any]]) -> None:
    _write_jsonl(path, segments)


def write_quality_report(path: Path, report: dict[str, Any]) -> None:
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def _read_raw_frames(paths: Iterable[Path]) -> list[dict[str, Any]]:
    frames: list[dict[str, Any]] = []
    for path in paths:
        with Path(path).open("rb") as handle:
            while True:
                start_offset = handle.tell()
                line = handle.readline()
                if not line:
                    break
                stripped = line.strip()
                if not stripped:
                    continue
                end_offset = handle.tell()
                record = json.loads(stripped.decode("utf-8"))
                record["_source_path"] = str(path)
                record["_start_offset"] = start_offset
                record["_end_offset"] = end_offset
                frames.append(record)
    return sorted(frames, key=lambda frame: int(frame["timestamp_ms"]))


def _read_events(paths: Iterable[Path]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for path in paths:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                events.append(json.loads(line))
    return sorted(events, key=lambda event: int(event["timestamp_ms"]))


def _segment_bounds(
    event: dict[str, Any],
    following_events: list[dict[str, Any]],
    frames: list[dict[str, Any]],
    thresholds: GateThresholds,
    label: str,
) -> tuple[int, int]:
    event_ts = int(event["timestamp_ms"])
    if label == "bad_segment":
        return max(0, event_ts - thresholds.bad_segment_pad_ms), event_ts + thresholds.bad_segment_pad_ms

    start_ts = event_ts
    if segment_tier_for_label(label) == "core":
        start_ts += thresholds.settle_guard_ms

    end_ts = _next_boundary_ts(following_events)
    if end_ts is None:
        end_ts = max(int(frame["timestamp_ms"]) for frame in frames) + 1
    return max(0, start_ts), end_ts


def _next_boundary_ts(events: list[dict[str, Any]]) -> int | None:
    for event in events:
        event_type = str(event.get("event_type") or "").strip().lower()
        if event_type in BOUNDARY_ONLY_EVENTS or normalize_event_label(event) is not None:
            return int(event["timestamp_ms"])
    return None


def _raw_refs(segment_frames: list[dict[str, Any]], raw_paths: Iterable[Path]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for frame in segment_frames:
        grouped[str(frame["_source_path"])].append(frame)

    refs: list[dict[str, Any]] = []
    for path in sorted(grouped):
        frames = grouped[path]
        refs.append(
            {
                "path": path,
                "start_offset": min(int(frame["_start_offset"]) for frame in frames),
                "end_offset": max(int(frame["_end_offset"]) for frame in frames),
                "frame_count": len(frames),
            }
        )

    if refs:
        return refs
    first_path = str(next(iter(raw_paths)))
    return [{"path": first_path, "start_offset": None, "end_offset": None, "frame_count": 0}]


def _collection_mode(event: dict[str, Any], frames: list[dict[str, Any]]) -> str:
    raw = str(event.get("mode") or frames[0].get("mode") or "unknown").lower()
    if raw in {"baseline", "static", "dynamic", "manual"}:
        return raw
    return "unknown"


def _segment_id(run_id: str, label: str, start_ts_ms: int, end_ts_ms: int) -> str:
    value = f"{run_id}:{label}:{start_ts_ms}:{end_ts_ms}"
    return str(uuid.uuid5(uuid.NAMESPACE_URL, value))


def _first_non_empty(values: Iterable[Any]) -> str | None:
    for value in values:
        if value:
            return str(value)
    return None


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False, sort_keys=True) for row in rows) + "\n",
        encoding="utf-8",
    )
