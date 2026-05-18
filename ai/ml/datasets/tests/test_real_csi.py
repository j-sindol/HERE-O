from __future__ import annotations

import json
from pathlib import Path
import gzip

import numpy as np

from ml.datasets.real_csi.loader import (
    RealCsiFrame,
    extract_label_sessions,
    iter_raw_frames,
    parse_csi_iq,
)
from ml.datasets.real_csi.quality import summarize_sessions
from ml.datasets.real_csi.windowing import build_window_feature_rows


def _write_jsonl(path: Path, rows: list[dict] | list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            if isinstance(row, str):
                f.write(row + "\n")
            else:
                f.write(json.dumps(row, separators=(",", ":")) + "\n")


def _event(
    event_type: str,
    *,
    t_ms: int,
    session_id: str = "sess-1",
    occupancy_label: int | None = None,
    location_label: int | None = None,
    breathing_label: str | None = None,
) -> dict:
    return {
        "event_type": event_type,
        "timestamp_ms": t_ms,
        "session_id": session_id,
        "scenario_id": "quick_occupied_door_side_breathing_normal",
        "session_target_ended_at_ms": 70_000,
        "occupancy_label": occupancy_label,
        "location_label": location_label,
        "location_schema": "door_wall" if location_label is not None else None,
        "breathing_label": breathing_label,
        "person_count": 1 if occupancy_label else 0,
    }


def _frame(t_ms: int, tx: int, rx: int, seq: int = 1) -> dict:
    return {
        "timestamp_ms": t_ms,
        "link_id": f"tx{tx:02d}-rx{rx:02d}",
        "tx_esp_num": tx,
        "rx_esp_num": rx,
        "seq": seq,
        "rssi": -42,
        "fs_hz": 20.0,
        "csi": {
            "format": "complex_iq",
            "subcarrier_count": 4,
            "values": [[0, 0], [3, 4], [5, 12], [8, 15]],
        },
    }


def test_extract_label_sessions_uses_step_label_and_session_end() -> None:
    events = [
        _event("session_start", t_ms=10_000),
        _event(
            "occupied_door_side_breathing_normal",
            t_ms=10_010,
            occupancy_label=1,
            location_label=0,
            breathing_label="normal",
        ),
        _event("session_end", t_ms=70_000),
    ]

    sessions = extract_label_sessions(events)

    assert len(sessions) == 1
    session = sessions[0]
    assert session.session_id == "sess-1"
    assert session.start_ms == 10_000
    assert session.end_ms == 70_000
    assert session.occupancy_label == 1
    assert session.location_label == 0
    assert session.location_schema == "door_wall"
    assert session.breathing_label == "normal"


def test_parse_csi_iq_returns_complex_values() -> None:
    csi = _frame(11_000, 1, 2)["csi"]

    values = parse_csi_iq(csi)

    assert values.dtype == np.complex64
    np.testing.assert_allclose(values, np.array([0 + 0j, 3 + 4j, 5 + 12j, 8 + 15j]))


def test_iter_raw_frames_skips_bad_json_and_parses_frame(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    _write_jsonl(raw_dir / "csi_stream_0001.jsonl", [_frame(11_000, 1, 2), "{bad json"])

    frames = list(iter_raw_frames(raw_dir))

    assert len(frames) == 1
    assert isinstance(frames[0], RealCsiFrame)
    assert frames[0].link_id == "tx01-rx02"
    assert frames[0].subcarrier_count == 4


def test_iter_raw_frames_reads_gzipped_jsonl(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    gz_path = raw_dir / "csi_stream_0001.jsonl.gz"
    with gzip.open(gz_path, "wt", encoding="utf-8") as f:
        f.write(json.dumps(_frame(11_000, 1, 2), separators=(",", ":")) + "\n")

    frames = list(iter_raw_frames(raw_dir))

    assert len(frames) == 1
    assert frames[0].link_id == "tx01-rx02"


def test_iter_raw_frames_prefers_jsonl_over_duplicate_gzip(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    _write_jsonl(raw_dir / "csi_stream_0001.jsonl", [_frame(11_000, 1, 2)])
    gz_path = raw_dir / "csi_stream_0001.jsonl.gz"
    with gzip.open(gz_path, "wt", encoding="utf-8") as f:
        f.write(json.dumps(_frame(12_000, 1, 3), separators=(",", ":")) + "\n")

    frames = list(iter_raw_frames(raw_dir))

    assert [frame.link_id for frame in frames] == ["tx01-rx02"]


def test_summarize_sessions_counts_links_and_quality(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    events_path = raw_dir / "events.jsonl"
    _write_jsonl(
        events_path,
        [
            _event("session_start", t_ms=10_000),
            _event("occupied_door_side_breathing_normal", t_ms=10_010, occupancy_label=1, location_label=0),
            _event("session_end", t_ms=70_000),
        ],
    )
    _write_jsonl(
        raw_dir / "csi_stream_0001.jsonl",
        [
            _frame(11_000, 1, 2),
            _frame(12_000, 1, 3),
            _frame(99_000, 2, 1),
            "{bad json",
        ],
    )

    summaries = summarize_sessions(raw_dir, events_path)

    assert len(summaries) == 1
    summary = summaries[0]
    assert summary.session_id == "sess-1"
    assert summary.frame_count == 2
    assert summary.link_count == 2
    assert summary.bad_json_count == 1
    assert summary.csi_length_counts == {4: 2}
    assert summary.mean_rssi == -42.0
    assert summary.mean_zero_ratio == 0.25


def test_build_window_feature_rows_aggregates_per_link(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    events = [
        _event("session_start", t_ms=10_000),
        _event("occupied_door_side_breathing_normal", t_ms=10_010, occupancy_label=1, location_label=0),
        _event("session_end", t_ms=30_000),
    ]
    _write_jsonl(raw_dir / "events.jsonl", events)
    _write_jsonl(
        raw_dir / "csi_stream_0001.jsonl",
        [
            _frame(11_000, 1, 2),
            _frame(12_000, 1, 2, seq=2),
            _frame(13_000, 1, 3),
        ],
    )

    rows = build_window_feature_rows(
        raw_dir,
        extract_label_sessions(events),
        window_seconds=10,
        stride_seconds=10,
        warmup_seconds=0,
        min_frames=1,
    )

    assert len(rows) == 1
    row = rows[0]
    assert row["session_id"] == "sess-1"
    assert row["occupancy_label"] == 1
    assert row["location_label"] == 0
    assert row["link_count"] == 2
    assert row["frame_count"] == 3
    assert row["link_tx01-rx02_frame_count"] == 2
    assert row["link_tx01-rx03_frame_count"] == 1
    assert row["link_tx01-rx02_amp_mean"] > 0
