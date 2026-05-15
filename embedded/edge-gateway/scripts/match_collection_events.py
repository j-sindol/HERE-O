#!/usr/bin/env python3
"""Match collection events to raw CSI frames after capture completes.

Usage:
    python scripts/match_collection_events.py \
        /var/lib/edge-gateway/hereo-csi-collections/service_raw/HOME-206-0104/20260513
"""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app.collection_artifacts import build_collection_artifacts  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("day_dir", type=Path, help="Collection day directory")
    parser.add_argument(
        "--events",
        default="events.jsonl",
        help="Event jsonl filename under day_dir",
    )
    parser.add_argument(
        "--output",
        default="events_matched.jsonl",
        help="Output jsonl filename under day_dir",
    )
    parser.add_argument(
        "--window-ms",
        type=int,
        default=3000,
        help="Quality window for matched_raw_csi_within_window",
    )
    parser.add_argument(
        "--context-limit",
        type=int,
        default=24,
        help="Maximum nearby CSI summaries to include per event",
    )
    args = parser.parse_args()

    day_dir = args.day_dir
    output_path = day_dir / args.output
    if args.events != "events.jsonl":
        raise SystemExit("--events currently supports only events.jsonl")
    if args.output != "events_matched.jsonl":
        raise SystemExit("--output currently supports only events_matched.jsonl")

    artifacts = build_collection_artifacts(
        day_dir,
        window_ms=args.window_ms,
        context_limit=args.context_limit,
        write_matched=True,
    )

    matched = artifacts["labeled_events"]
    deltas = [
        event["event_to_matched_raw_csi_abs_delta_ms"]
        for event in matched
        if isinstance(event.get("event_to_matched_raw_csi_abs_delta_ms"), int)
    ]
    summary = artifacts["match_summary"]
    print(
        f"events={summary['event_count']} "
        f"raw_frames={summary['raw_frame_count']} "
        f"output={output_path}"
    )
    if deltas:
        print(
            "delta_ms "
            f"min={summary.get('delta_min_ms')} p50={summary.get('delta_p50_ms')} "
            f"p95={summary.get('delta_p95_ms')} max={summary.get('delta_max_ms')} "
            f"within_window={summary['within_window_count']}/{len(deltas)} "
            f"window_ms={args.window_ms}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
