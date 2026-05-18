from __future__ import annotations

import json

import pandas as pd

from ml.reports.real_csi_visual_report import _first_frame_sample, _top_normalized_differences


def test_top_normalized_differences_prefers_separated_feature() -> None:
    df = pd.DataFrame(
        [
            {"session_id": "empty-1", "occupancy_label": 0, "amp_mean": 1.0, "rssi_mean": -50.0},
            {"session_id": "empty-2", "occupancy_label": 0, "amp_mean": 2.0, "rssi_mean": -51.0},
            {"session_id": "occ-1", "occupancy_label": 1, "amp_mean": 10.0, "rssi_mean": -50.5},
            {"session_id": "occ-2", "occupancy_label": 1, "amp_mean": 11.0, "rssi_mean": -51.5},
        ]
    )

    diffs = _top_normalized_differences(df, label_col="occupancy_label", labels=(0, 1), top_n=1)

    assert diffs.iloc[0]["feature"] == "amp_mean"
    assert diffs.iloc[0]["normalized_diff"] > 0


def test_first_frame_sample_summarizes_csi_shape(tmp_path) -> None:
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    row = {
        "timestamp_ms": 1,
        "link_id": "tx01-rx02",
        "tx_esp_num": 1,
        "rx_esp_num": 2,
        "csi": {"format": "complex_iq", "values": [[1, 2], [3, 4]]},
    }
    (raw_dir / "csi_stream_0001.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")

    sample = _first_frame_sample(raw_dir)

    assert sample["csi"]["format"] == "complex_iq"
    assert sample["csi"]["subcarrier_rows"] == 2
    assert sample["csi"]["row_width"] == 2
    assert "csi" in sample["top_level_keys"]
