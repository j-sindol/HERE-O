#!/usr/bin/env python3
"""Report timestamp gaps in raw CSI JSONL files.

This is an operational diagnostic for the edge gateway collection data. It
answers: "Were there CSI frames near the event timestamp, or was there a gap?"
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_ROOT = Path("/var/lib/edge-gateway/hereo-csi-collections/service_raw")


@dataclass(frozen=True)
class TimedRecord:
    timestamp_ms: int
    payload: dict[str, Any]
    line_no: int


def parse_time_ms(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        # Treat large numeric values as milliseconds, small values as seconds.
        if value > 10_000_000_000:
            return int(value)
        return int(float(value) * 1000)
    text = str(value).strip()
    if not text:
        return None
    try:
        if text.isdigit():
            number = int(text)
            return number if number > 10_000_000_000 else number * 1000
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return int(dt.timestamp() * 1000)
    except ValueError:
        return None


def format_time(ms: int | None) -> str:
    if ms is None:
        return "-"
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%S.%f"
    )[:-3] + "Z"


def load_jsonl(path: Path, *, timestamp_keys: tuple[str, ...]) -> list[TimedRecord]:
    rows: list[TimedRecord] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError as exc:
                print(f"WARN: skip invalid JSON line {line_no}: {exc}")
                continue
            ts_ms = None
            for key in timestamp_keys:
                ts_ms = parse_time_ms(payload.get(key))
                if ts_ms is not None:
                    break
            if ts_ms is None:
                print(f"WARN: skip line without timestamp {line_no}")
                continue
            rows.append(TimedRecord(ts_ms, payload, line_no))
    rows.sort(key=lambda row: row.timestamp_ms)
    return rows


def find_latest_raw(root: Path, home_id: str | None, date: str | None) -> Path:
    search_root = root
    if home_id:
        search_root = search_root / home_id
    if date:
        search_root = search_root / date
    candidates = list(search_root.rglob("csi_stream_*.jsonl"))
    if not candidates:
        raise SystemExit(f"No csi_stream_*.jsonl found under {search_root}")
    return max(candidates, key=lambda path: path.stat().st_mtime)


def event_path_for(raw_file: Path) -> Path:
    return raw_file.parent / "events.jsonl"


def short_frame(row: TimedRecord | None) -> str:
    if row is None:
        return "-"
    payload = row.payload
    return (
        f"{format_time(row.timestamp_ms)} "
        f"link={payload.get('link_id')} "
        f"tx={payload.get('tx_esp_num')} "
        f"rx={payload.get('rx_esp_num')} "
        f"seq={payload.get('seq')}"
    )


def percentile(values: list[int], pct: float) -> float | None:
    if not values:
        return None
    if len(values) == 1:
        return float(values[0])
    ordered = sorted(values)
    index = (len(ordered) - 1) * pct
    lower = int(index)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = index - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def count_by(rows: list[TimedRecord], key: str) -> dict[Any, int]:
    return dict(sorted(Counter(row.payload.get(key) for row in rows).items()))


def rows_between(rows: list[TimedRecord], start_ms: int, end_ms: int) -> list[TimedRecord]:
    return [row for row in rows if start_ms < row.timestamp_ms < end_ms]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Analyze raw CSI timestamp gaps and events inside those gaps."
    )
    parser.add_argument("--raw-file", type=Path, help="Path to csi_stream_*.jsonl")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--home-id", help="Home id under service_raw, e.g. HOME-206-0104")
    parser.add_argument("--date", help="Date directory, e.g. 20260513")
    parser.add_argument("--threshold-ms", type=int, default=1500)
    parser.add_argument("--top", type=int, default=30, help="Maximum gap rows to print")
    parser.add_argument(
        "--events-file",
        type=Path,
        help="Optional events.jsonl path. Defaults to raw file directory/events.jsonl",
    )
    parser.add_argument(
        "--no-events",
        action="store_true",
        help="Do not load events.jsonl even if present",
    )
    args = parser.parse_args()

    raw_file = args.raw_file or find_latest_raw(args.root, args.home_id, args.date)
    if not raw_file.exists():
        raise SystemExit(f"Raw file not found: {raw_file}")

    raw_rows = load_jsonl(raw_file, timestamp_keys=("timestamp", "timestamp_ms"))
    if not raw_rows:
        raise SystemExit(f"No timestamped CSI rows found: {raw_file}")

    event_rows: list[TimedRecord] = []
    events_file = args.events_file or event_path_for(raw_file)
    if not args.no_events and events_file.exists():
        event_rows = load_jsonl(events_file, timestamp_keys=("timestamp_ms", "timestamp"))

    intervals = [
        raw_rows[index + 1].timestamp_ms - raw_rows[index].timestamp_ms
        for index in range(len(raw_rows) - 1)
    ]
    gaps = [
        (raw_rows[index], raw_rows[index + 1], gap_ms)
        for index, gap_ms in enumerate(intervals)
        if gap_ms >= args.threshold_ms
    ]

    duration_ms = raw_rows[-1].timestamp_ms - raw_rows[0].timestamp_ms
    avg_fps = (len(raw_rows) / (duration_ms / 1000)) if duration_ms > 0 else 0.0

    print("=== CSI gap summary ===")
    print(f"raw_file: {raw_file}")
    print(f"frames: {len(raw_rows)}")
    print(f"first: {format_time(raw_rows[0].timestamp_ms)}")
    print(f"last:  {format_time(raw_rows[-1].timestamp_ms)}")
    print(f"duration_s: {duration_ms / 1000:.3f}")
    print(f"avg_fps: {avg_fps:.2f}")
    print(f"threshold_ms: {args.threshold_ms}")
    print(f"gap_count: {len(gaps)}")
    print(f"tx_counts: {count_by(raw_rows, 'tx_esp_num')}")
    print(f"rx_counts: {count_by(raw_rows, 'rx_esp_num')}")
    if intervals:
        print(
            "interval_ms: "
            f"min={min(intervals)} "
            f"p50={statistics.median(intervals):.1f} "
            f"p95={percentile(intervals, 0.95):.1f} "
            f"max={max(intervals)}"
        )
    if event_rows:
        current_events = [
            row
            for row in event_rows
            if raw_rows[0].timestamp_ms <= row.timestamp_ms <= raw_rows[-1].timestamp_ms
        ]
        print(f"events_in_raw_range: {len(current_events)}")
        print(f"events_file: {events_file}")
    print()

    print("=== gaps ===")
    if not gaps:
        print("No gaps above threshold.")
        return 0

    for index, (before, after, gap_ms) in enumerate(gaps[: args.top], 1):
        events_in_gap = rows_between(event_rows, before.timestamp_ms, after.timestamp_ms)
        print(
            f"[{index}] gap_ms={gap_ms} "
            f"from={format_time(before.timestamp_ms)} "
            f"to={format_time(after.timestamp_ms)} "
            f"events_inside={len(events_in_gap)}"
        )
        print(f"  before: {short_frame(before)}")
        print(f"  after:  {short_frame(after)}")
        for event in events_in_gap:
            payload = event.payload
            since_before = event.timestamp_ms - before.timestamp_ms
            until_after = after.timestamp_ms - event.timestamp_ms
            print(
                "  event: "
                f"{format_time(event.timestamp_ms)} "
                f"type={payload.get('event_type')} "
                f"state={payload.get('state_label')} "
                f"motion={payload.get('motion_state')} "
                f"target={payload.get('target_location_label')} "
                f"after_prev_ms={since_before} "
                f"before_next_ms={until_after}"
            )
        print()

    if len(gaps) > args.top:
        print(f"... {len(gaps) - args.top} more gaps omitted. Use --top {len(gaps)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
