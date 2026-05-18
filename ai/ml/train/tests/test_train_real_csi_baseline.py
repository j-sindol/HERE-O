from __future__ import annotations

import csv

import numpy as np

from ml.train.train_real_csi_baseline import _find_non_leaky_split, _read_window_csv


def test_find_non_leaky_split_rejects_single_class_test_split() -> None:
    y = np.array([0, 0, 1, 1, 1, 1])
    groups = np.array(["empty-1", "empty-1", "occ-1", "occ-1", "occ-2", "occ-2"], dtype=object)

    split = _find_non_leaky_split(y, groups, test_size=0.5)

    assert split is None


def test_find_non_leaky_split_returns_when_both_sides_have_all_classes() -> None:
    y = np.array([0, 0, 0, 0, 1, 1, 1, 1])
    groups = np.array(["empty-1", "empty-1", "empty-2", "empty-2", "occ-1", "occ-1", "occ-2", "occ-2"], dtype=object)

    split = _find_non_leaky_split(y, groups, test_size=0.5)

    assert split is not None
    train_idx, test_idx = split
    assert set(y[train_idx].tolist()) == {0, 1}
    assert set(y[test_idx].tolist()) == {0, 1}
    assert set(groups[train_idx].tolist()).isdisjoint(set(groups[test_idx].tolist()))


def test_read_window_csv_coerces_numeric_values(tmp_path) -> None:
    path = tmp_path / "windows.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["session_id", "occupancy_label", "amp_mean", "empty"])
        writer.writeheader()
        writer.writerow(
            {
                "session_id": "s1",
                "occupancy_label": "1",
                "amp_mean": "12.5",
                "empty": "",
            }
        )

    rows = _read_window_csv(path)

    assert rows == [{"session_id": "s1", "occupancy_label": 1, "amp_mean": 12.5, "empty": None}]
