"""Quality gates for generated CSI training segments."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class GateThresholds:
    segment_min_frames: int = 30
    segment_max_gap_ms: int = 1_000
    segment_min_tx_coverage: float = 0.75
    segment_min_rx_coverage: float = 0.75
    segment_timesync_drift_p95_ms: float | None = 50.0
    changepoint_window_ms: int = 2_000
    settle_guard_ms: int = 5_000
    bad_segment_pad_ms: int = 2_000

    def to_schema_dict(self) -> dict[str, int | float | None]:
        return {
            "segment_min_frames": self.segment_min_frames,
            "segment_max_gap_ms": self.segment_max_gap_ms,
            "segment_min_tx_coverage": self.segment_min_tx_coverage,
            "segment_min_rx_coverage": self.segment_min_rx_coverage,
            "segment_timesync_drift_p95_ms": self.segment_timesync_drift_p95_ms,
            "changepoint_window_ms": self.changepoint_window_ms,
            "settle_guard_ms": self.settle_guard_ms,
            "bad_segment_pad_ms": self.bad_segment_pad_ms,
        }


def compute_segment_quality(
    frames: list[dict[str, Any]],
    thresholds: GateThresholds,
    *,
    expected_tx_count: int | None = None,
    expected_rx_count: int | None = None,
    forced_status: str | None = None,
) -> dict[str, Any]:
    """Compute deterministic quality metrics for one segment."""
    sorted_frames = sorted(frames, key=lambda frame: int(frame["timestamp_ms"]))
    timestamps = [int(frame["timestamp_ms"]) for frame in sorted_frames]
    gaps = [b - a for a, b in zip(timestamps, timestamps[1:])]

    tx_ids = {_node_id(frame, "tx") for frame in sorted_frames if _node_id(frame, "tx") is not None}
    rx_ids = {_node_id(frame, "rx") for frame in sorted_frames if _node_id(frame, "rx") is not None}
    tx_coverage = _coverage(len(tx_ids), expected_tx_count)
    rx_coverage = _coverage(len(rx_ids), expected_rx_count)

    deltas = [
        float(frame["rpi_to_esp_delta_ms"])
        for frame in sorted_frames
        if frame.get("rpi_to_esp_delta_ms") is not None
    ]
    delta_p50 = _percentile(deltas, 50) if deltas else None
    delta_p95 = _percentile(deltas, 95) if deltas else None

    status = forced_status or _status(
        frame_count=len(sorted_frames),
        max_gap_ms=max(gaps) if gaps else None,
        tx_coverage=tx_coverage,
        rx_coverage=rx_coverage,
        rpi_to_esp_delta_ms_p95=delta_p95,
        thresholds=thresholds,
    )

    return {
        "status": status,
        "frame_count": len(sorted_frames),
        "max_gap_ms": max(gaps) if gaps else None,
        "mean_gap_ms": (sum(gaps) / len(gaps)) if gaps else None,
        "p95_gap_ms": _percentile(gaps, 95) if gaps else None,
        "tx_coverage": tx_coverage,
        "rx_coverage": rx_coverage,
        "active_links": sorted(
            {
                str(frame.get("link_id"))
                for frame in sorted_frames
                if frame.get("link_id") is not None
            }
        ),
        "rpi_to_esp_delta_ms_p50": delta_p50,
        "rpi_to_esp_delta_ms_p95": delta_p95,
        "timestamp_source_majority": _timestamp_source_majority(sorted_frames),
    }


def summarize_segments(segments: list[dict[str, Any]]) -> dict[str, Any]:
    total_ms = sum(int(segment["duration_ms"]) for segment in segments)
    usable = [
        segment
        for segment in segments
        if segment["tier"] != "excluded" and segment["quality"]["status"] == "good"
    ]
    usable_ms = sum(int(segment["duration_ms"]) for segment in usable)

    return {
        "total_segments": len(segments),
        "usable_segments": len(usable),
        "excluded_segments": sum(1 for segment in segments if segment["tier"] == "excluded"),
        "total_seconds": total_ms / 1_000,
        "usable_seconds": usable_ms / 1_000,
        "quality_counts": dict(Counter(segment["quality"]["status"] for segment in segments)),
        "label_counts": dict(Counter(segment["label"] for segment in segments)),
        "tier_counts": dict(Counter(segment["tier"] for segment in segments)),
    }


def _status(
    *,
    frame_count: int,
    max_gap_ms: int | None,
    tx_coverage: float,
    rx_coverage: float,
    rpi_to_esp_delta_ms_p95: float | None,
    thresholds: GateThresholds,
) -> str:
    if frame_count < thresholds.segment_min_frames:
        return "sparse"
    if max_gap_ms is not None and max_gap_ms > thresholds.segment_max_gap_ms:
        return "gap_too_large"
    if tx_coverage < thresholds.segment_min_tx_coverage:
        return "low_tx_coverage"
    if rx_coverage < thresholds.segment_min_rx_coverage:
        return "low_rx_coverage"
    if (
        thresholds.segment_timesync_drift_p95_ms is not None
        and rpi_to_esp_delta_ms_p95 is not None
        and abs(rpi_to_esp_delta_ms_p95) > thresholds.segment_timesync_drift_p95_ms
    ):
        return "timesync_drift"
    return "good"


def _coverage(observed_count: int, expected_count: int | None) -> float:
    if expected_count is None:
        return 1.0
    if expected_count <= 0:
        return 0.0
    return min(1.0, observed_count / expected_count)


def _node_id(frame: dict[str, Any], role: str) -> str | None:
    esp_num = frame.get(f"{role}_esp_num")
    if esp_num is not None:
        return str(esp_num)
    mac = frame.get(f"{role}_mac")
    if mac:
        return str(mac).lower()
    return None


def _percentile(values: list[int] | list[float], percentile: int) -> float:
    if not values:
        raise ValueError("percentile requires at least one value")
    ordered = sorted(float(value) for value in values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * percentile / 100
    lower = int(rank)
    upper = min(lower + 1, len(ordered) - 1)
    weight = rank - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def _timestamp_source_majority(frames: list[dict[str, Any]]) -> str | None:
    counts = Counter(
        str(frame["timestamp_source"])
        for frame in frames
        if frame.get("timestamp_source") in {"rpi", "esp"}
    )
    if not counts:
        return None
    if len(counts) > 1 and len(set(counts.values())) == 1:
        return "mixed"
    return counts.most_common(1)[0][0]
