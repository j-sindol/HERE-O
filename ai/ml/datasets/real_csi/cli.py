from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from .loader import extract_label_sessions, load_jsonl
from .quality import label_distribution, summarize_sessions
from .windowing import build_window_feature_rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="HERE:O real CSI dataset utilities")
    sub = parser.add_subparsers(dest="cmd", required=True)

    quality = sub.add_parser("quality", help="summarize raw CSI quality per labelled session")
    quality.add_argument("--raw-dir", required=True, type=Path)
    quality.add_argument("--events", required=True, type=Path)
    quality.add_argument("--output", type=Path)

    windows = sub.add_parser("windows", help="build tabular window feature rows")
    windows.add_argument("--raw-dir", required=True, type=Path)
    windows.add_argument("--events", required=True, type=Path)
    windows.add_argument("--output", required=True, type=Path)
    windows.add_argument("--window-seconds", type=float, default=10.0)
    windows.add_argument("--stride-seconds", type=float, default=5.0)
    windows.add_argument("--warmup-seconds", type=float, default=5.0)
    windows.add_argument("--min-frames", type=int, default=20)

    args = parser.parse_args(argv)
    if args.cmd == "quality":
        summaries = summarize_sessions(args.raw_dir, args.events)
        payload = {
            "raw_dir": str(args.raw_dir),
            "events": str(args.events),
            "session_count": len(summaries),
            "label_distribution": label_distribution(summaries),
            "sessions": [summary.as_dict() for summary in summaries],
        }
        _write_json_or_print(payload, args.output)
        return 0

    if args.cmd == "windows":
        sessions = extract_label_sessions(load_jsonl(args.events))
        rows = build_window_feature_rows(
            args.raw_dir,
            sessions,
            window_seconds=args.window_seconds,
            stride_seconds=args.stride_seconds,
            warmup_seconds=args.warmup_seconds,
            min_frames=args.min_frames,
        )
        _write_csv(args.output, rows)
        print(f"wrote {len(rows)} rows to {args.output}")
        return 0

    raise AssertionError(args.cmd)


def _write_json_or_print(payload: dict[str, Any], output: Path | None) -> None:
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if output is None:
        print(text)
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(text + "\n", encoding="utf-8")
    print(f"wrote {output}")


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = sorted({key for row in rows for key in row.keys()})
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    raise SystemExit(main())
