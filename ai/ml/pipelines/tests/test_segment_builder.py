from __future__ import annotations

import json
from pathlib import Path

from ml.pipelines.label_attacher import normalize_event_label, segment_tier_for_label
from ml.pipelines.quality_report import GateThresholds, compute_segment_quality
from ml.pipelines.segment_builder import build_labeled_segments


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(
        "\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n",
        encoding="utf-8",
    )


def _raw_frame(ts_ms: int, *, tx: int, rx: int, seq: int) -> dict:
    return {
        "timestamp_ms": ts_ms,
        "timestamp": "2026-05-15T00:00:00+00:00",
        "run_id": "run-001",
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
        "rpi_to_esp_delta_ms": 12,
        "csi": {"format": "complex_iq", "subcarrier_count": 2, "values": [[1, 0], [0, 1]]},
    }


def _event(event_id: str, ts_ms: int, event_type: str) -> dict:
    return {
        "event_id": event_id,
        "timestamp_ms": ts_ms,
        "timestamp": "2026-05-15T00:00:00+00:00",
        "event_type": event_type,
        "room_id": "HOME-206-0104",
        "run_id": "run-001",
        "mode": "baseline",
        "label_source": "operator",
        "transition_guard_seconds": 0,
        "raw_csi_file_count": 1,
        "active_rx_nodes": [3, 4],
        "registered_nodes": [{"esp_num": 1, "mac": "AA:AA:AA:AA:AA:01"}],
    }


def test_event_label_mapping_keeps_dynamic_events_separate_from_static_core():
    assert normalize_event_label({"event_type": "vacant_start"}) == "vacant"
    assert normalize_event_label({"event_type": "person_entered"}) == "entering"
    assert normalize_event_label({"event_type": "person_exited"}) == "exiting"
    assert normalize_event_label({"event_type": "breathing_deep"}) == "breathing_deep"
    assert normalize_event_label({"event_type": "bad_segment"}) == "bad_segment"

    assert segment_tier_for_label("vacant") == "core"
    assert segment_tier_for_label("occupied_static") == "core"
    assert segment_tier_for_label("entering") == "transition"
    assert segment_tier_for_label("exiting") == "transition"
    assert segment_tier_for_label("bad_segment") == "excluded"


def test_quality_gate_prioritizes_sparse_gap_coverage_and_timesync_status():
    thresholds = GateThresholds(
        segment_min_frames=3,
        segment_max_gap_ms=1_000,
        segment_min_tx_coverage=1.0,
        segment_min_rx_coverage=1.0,
        segment_timesync_drift_p95_ms=50,
    )

    sparse = compute_segment_quality([_raw_frame(1_000, tx=1, rx=3, seq=1)], thresholds)
    assert sparse["status"] == "sparse"
    assert sparse["frame_count"] == 1

    gapped = compute_segment_quality(
        [
            _raw_frame(1_000, tx=1, rx=3, seq=1),
            _raw_frame(2_000, tx=2, rx=3, seq=2),
            _raw_frame(4_500, tx=1, rx=4, seq=3),
        ],
        thresholds,
        expected_tx_count=2,
        expected_rx_count=2,
    )
    assert gapped["status"] == "gap_too_large"
    assert gapped["max_gap_ms"] == 2_500

    low_tx = compute_segment_quality(
        [
            _raw_frame(1_000, tx=1, rx=3, seq=1),
            _raw_frame(1_500, tx=1, rx=4, seq=2),
            _raw_frame(2_000, tx=1, rx=3, seq=3),
        ],
        thresholds,
        expected_tx_count=2,
        expected_rx_count=2,
    )
    assert low_tx["status"] == "low_tx_coverage"
    assert low_tx["tx_coverage"] == 0.5

    drift = []
    for i, ts_ms in enumerate((1_000, 1_500, 2_000), start=1):
        frame = _raw_frame(ts_ms, tx=1 if i % 2 else 2, rx=3 if i % 2 else 4, seq=i)
        frame["rpi_to_esp_delta_ms"] = 120
        drift.append(frame)
    assert compute_segment_quality(drift, thresholds, expected_tx_count=2, expected_rx_count=2)["status"] == "timesync_drift"


def test_build_labeled_segments_smoke_creates_core_segment_and_quality_report(tmp_path: Path):
    raw_path = tmp_path / "csi_stream_0001.jsonl"
    event_path = tmp_path / "events.jsonl"

    rows = []
    seq = 1
    for ts_ms in range(10_000, 18_000, 1_000):
        for tx, rx in ((1, 3), (1, 4), (2, 3), (2, 4)):
            rows.append(_raw_frame(ts_ms, tx=tx, rx=rx, seq=seq))
            seq += 1
    _write_jsonl(raw_path, rows)
    _write_jsonl(
        event_path,
        [
            _event("evt-session-start", 9_000, "session_start"),
            _event("evt-vacant", 10_000, "vacant_start"),
            _event("evt-session-end", 18_000, "session_end"),
        ],
    )

    segments, report = build_labeled_segments(
        raw_paths=[raw_path],
        event_paths=[event_path],
        thresholds=GateThresholds(
            segment_min_frames=10,
            segment_max_gap_ms=1_000,
            segment_min_tx_coverage=1.0,
            segment_min_rx_coverage=1.0,
            settle_guard_ms=0,
        ),
        expected_tx_count=2,
        expected_rx_count=2,
        generated_at="2026-05-15T00:00:00+00:00",
        rule_version="segment_rules_test",
    )

    assert len(segments) == 1
    segment = segments[0]
    assert segment["schema_version"] == "labeled_segments_v1"
    assert segment["label"] == "vacant"
    assert segment["tier"] == "core"
    assert segment["start_ts_ms"] == 10_000
    assert segment["end_ts_ms"] == 18_000
    assert segment["quality"]["status"] == "good"
    assert segment["quality"]["frame_count"] == 32
    assert segment["quality"]["tx_coverage"] == 1.0
    assert segment["quality"]["rx_coverage"] == 1.0
    assert segment["raw_csi_refs"][0]["path"] == str(raw_path)
    assert segment["raw_csi_refs"][0]["frame_count"] == 32

    assert report["schema_version"] == "segment_quality_report_v1"
    assert report["summary"]["total_segments"] == 1
    assert report["summary"]["usable_segments"] == 1
    assert report["summary"]["usable_seconds"] == 8.0
    assert report["summary"]["quality_counts"] == {"good": 1}


def test_build_labeled_segments_excludes_quality_failed_core_segment(tmp_path: Path):
    raw_path = tmp_path / "csi_stream_gap.jsonl"
    event_path = tmp_path / "events.jsonl"

    _write_jsonl(
        raw_path,
        [
            _raw_frame(10_000, tx=1, rx=3, seq=1),
            _raw_frame(12_500, tx=1, rx=3, seq=2),
            _raw_frame(15_000, tx=1, rx=3, seq=3),
        ],
    )
    _write_jsonl(
        event_path,
        [
            _event("evt-vacant", 10_000, "vacant_start"),
            _event("evt-session-end", 16_000, "session_end"),
        ],
    )

    segments, report = build_labeled_segments(
        raw_paths=[raw_path],
        event_paths=[event_path],
        thresholds=GateThresholds(
            segment_min_frames=3,
            segment_max_gap_ms=1_000,
            segment_min_tx_coverage=0.0,
            segment_min_rx_coverage=0.0,
            settle_guard_ms=0,
        ),
        generated_at="2026-05-15T00:00:00+00:00",
    )

    assert segments[0]["quality"]["status"] == "gap_too_large"
    assert segments[0]["tier"] == "excluded"
    assert segments[0]["exclude_reason"] == "gap_too_large"
    assert report["summary"]["usable_segments"] == 0
    assert report["summary"]["excluded_segments"] == 1
