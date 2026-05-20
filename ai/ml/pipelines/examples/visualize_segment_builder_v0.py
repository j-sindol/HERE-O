"""Generate visual evidence for the CSI segment builder v0 MR.

The script uses deterministic synthetic raw/event JSONL files, runs the real
segment builder, and writes a compact PNG that reviewers can inspect in GitLab.
It is intentionally small and does not replace real CSI training data.
"""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import matplotlib.pyplot as plt

from ml.pipelines.quality_report import GateThresholds
from ml.pipelines.segment_builder import build_labeled_segments


DEFAULT_OUT_PATH = Path(tempfile.gettempdir()) / "segment_builder_v0_evidence.png"


def main() -> None:
    args = _parse_args()
    with TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        raw_path = tmp_dir / "csi_stream_demo.jsonl"
        event_path = tmp_dir / "events_demo.jsonl"
        raw_rows = _demo_raw_frames()
        event_rows = _demo_events()
        _write_jsonl(raw_path, raw_rows)
        _write_jsonl(event_path, event_rows)

        segments, report = build_labeled_segments(
            raw_paths=[raw_path],
            event_paths=[event_path],
            thresholds=GateThresholds(
                segment_min_frames=8,
                segment_max_gap_ms=1_200,
                segment_min_tx_coverage=1.0,
                segment_min_rx_coverage=1.0,
                settle_guard_ms=0,
                segment_timesync_drift_p95_ms=50,
            ),
            expected_tx_count=2,
            expected_rx_count=2,
            generated_at="2026-05-15T00:00:00+00:00",
            rule_version="segment_rules_v0_demo",
        )
    if args.print_summary:
        print(json.dumps(_build_summary(raw_rows, event_rows, segments, report), indent=2, sort_keys=True))
    _plot(segments, report, args.out)
    print(f"wrote {args.out}")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT_PATH,
        help="PNG output path. Defaults to the system temp directory, not the git repository.",
    )
    parser.add_argument(
        "--print-summary",
        action="store_true",
        help="Print raw/event samples and generated segment decisions as JSON.",
    )
    return parser.parse_args()


def _demo_raw_frames() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seq = 1

    # 0-10s: good vacant core segment, full 2 TX x 2 RX coverage.
    for ts_ms in range(0, 10_000, 1_000):
        for tx, rx in ((1, 3), (1, 4), (2, 3), (2, 4)):
            rows.append(_raw_frame(ts_ms, tx=tx, rx=rx, seq=seq, delta_ms=12))
            seq += 1

    # 10-14s: entering transition, still good.
    for ts_ms in range(10_000, 14_000, 1_000):
        for tx, rx in ((1, 3), (1, 4), (2, 3), (2, 4)):
            rows.append(_raw_frame(ts_ms, tx=tx, rx=rx, seq=seq, delta_ms=15))
            seq += 1

    # 14-24s: occupied_static but with large gaps and low coverage, excluded.
    for ts_ms in (14_000, 17_000, 22_000):
        rows.append(_raw_frame(ts_ms, tx=1, rx=3, seq=seq, delta_ms=20))
        seq += 1
    return rows


def _demo_events() -> list[dict[str, Any]]:
    return [
        _event("evt-session-start", 0, "session_start"),
        _event("evt-vacant", 0, "vacant_start"),
        _event("evt-entering", 10_000, "person_entered"),
        _event("evt-occupied", 14_000, "occupied_static"),
        _event("evt-session-end", 24_000, "session_end"),
    ]


def _raw_frame(ts_ms: int, *, tx: int, rx: int, seq: int, delta_ms: int) -> dict[str, Any]:
    return {
        "timestamp_ms": ts_ms,
        "timestamp": "2026-05-15T00:00:00+00:00",
        "run_id": "demo-run",
        "room_id": "HOME-206-0104",
        "mode": "baseline",
        "link_id": f"tx{tx:02d}-rx{rx:02d}",
        "tx_esp_num": tx,
        "rx_esp_num": rx,
        "tx_mac": f"AA:AA:AA:AA:AA:{tx:02X}",
        "rx_mac": f"BB:BB:BB:BB:BB:{rx:02X}",
        "seq": seq,
        "rssi": -48,
        "freq_mhz": 2437,
        "timestamp_source": "esp",
        "rpi_to_esp_delta_ms": delta_ms,
        "csi": {"format": "complex_iq", "subcarrier_count": 2, "values": [[1, 0], [0, 1]]},
    }


def _event(event_id: str, ts_ms: int, event_type: str) -> dict[str, Any]:
    return {
        "event_id": event_id,
        "timestamp_ms": ts_ms,
        "timestamp": "2026-05-15T00:00:00+00:00",
        "event_type": event_type,
        "room_id": "HOME-206-0104",
        "run_id": "demo-run",
        "mode": "baseline",
        "label_source": "operator",
        "transition_guard_seconds": 0,
        "raw_csi_file_count": 1,
        "active_rx_nodes": [3, 4],
        "registered_nodes": [{"esp_num": 1, "mac": "AA:AA:AA:AA:AA:01"}],
    }


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(
        "\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n",
        encoding="utf-8",
    )


def _build_summary(
    raw_rows: list[dict[str, Any]],
    event_rows: list[dict[str, Any]],
    segments: list[dict[str, Any]],
    report: dict[str, Any],
) -> dict[str, Any]:
    return {
        "input_shape": {
            "raw_csi_jsonl": "one line per CSI frame",
            "events_jsonl": "one line per operator/system event marker",
            "raw_frame_count": len(raw_rows),
            "event_count": len(event_rows),
        },
        "raw_csi_sample": raw_rows[0],
        "event_sample": event_rows[1],
        "decision_rules": [
            "Sort events by timestamp_ms.",
            "Use each label event as a segment start and the next event as the segment end.",
            "Attach raw CSI frames whose timestamp_ms is inside [start_ts_ms, end_ts_ms).",
            "Compute quality metrics: frame_count, max_gap_ms, tx/rx coverage, time-sync drift.",
            "Keep good core/transition segments usable; move quality-failed segments to excluded.",
        ],
        "segment_decisions": [
            {
                "label": segment["label"],
                "tier": segment["tier"],
                "start_ts_ms": segment["start_ts_ms"],
                "end_ts_ms": segment["end_ts_ms"],
                "duration_ms": segment["duration_ms"],
                "quality_status": segment["quality"]["status"],
                "frame_count": segment["quality"]["frame_count"],
                "tx_coverage": segment["quality"]["tx_coverage"],
                "rx_coverage": segment["quality"]["rx_coverage"],
                "exclude_reason": segment["exclude_reason"],
            }
            for segment in segments
        ],
        "quality_summary": report["summary"],
    }


def _plot(segments: list[dict[str, Any]], report: dict[str, Any], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(
        3,
        1,
        figsize=(10, 6),
        height_ratios=(1.3, 1.0, 1.0),
        constrained_layout=True,
    )
    _plot_timeline(axes[0], segments)
    _plot_frame_counts(axes[1], segments)
    _plot_quality_counts(axes[2], report)
    fig.suptitle("CSI Segment Builder v0 Evidence", fontsize=14)
    fig.savefig(out_path, dpi=160)
    plt.close(fig)


def _plot_timeline(ax: plt.Axes, segments: list[dict[str, Any]]) -> None:
    colors = {"core": "#2E7D32", "transition": "#EF6C00", "excluded": "#C62828"}
    for idx, segment in enumerate(segments):
        start_s = segment["start_ts_ms"] / 1_000
        duration_s = segment["duration_ms"] / 1_000
        ax.barh(idx, duration_s, left=start_s, color=colors[segment["tier"]], height=0.45)
        ax.text(
            start_s + duration_s / 2,
            idx,
            f"{segment['label']}\n{segment['tier']} / {segment['quality']['status']}",
            ha="center",
            va="center",
            color="white",
            fontsize=8,
        )
    ax.set_title("Event boundaries -> segment tiers")
    ax.set_xlabel("seconds")
    ax.set_yticks([])
    ax.set_xlim(0, 24)


def _plot_frame_counts(ax: plt.Axes, segments: list[dict[str, Any]]) -> None:
    labels = [segment["label"] for segment in segments]
    counts = [segment["quality"]["frame_count"] for segment in segments]
    colors = ["#2E7D32" if segment["quality"]["status"] == "good" else "#C62828" for segment in segments]
    ax.bar(labels, counts, color=colors)
    ax.set_title("Frame count by generated segment")
    ax.set_ylabel("frames")
    ax.tick_params(axis="x", rotation=15)


def _plot_quality_counts(ax: plt.Axes, report: dict[str, Any]) -> None:
    counts = report["summary"]["quality_counts"]
    labels = list(counts)
    values = [counts[label] for label in labels]
    colors = ["#2E7D32" if label == "good" else "#C62828" for label in labels]
    ax.bar(labels, values, color=colors)
    ax.set_title(
        f"Quality summary: usable={report['summary']['usable_seconds']:.1f}s / "
        f"total={report['summary']['total_seconds']:.1f}s"
    )
    ax.set_ylabel("segments")


if __name__ == "__main__":
    main()
