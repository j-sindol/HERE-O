"""M3 readiness — split.py session leakage 테스트."""

from __future__ import annotations

import numpy as np
import pytest

from ml.models.m3_location.split import (
    assert_no_session_leakage,
    group_kfold_split,
)


def _make_data(
    n_sessions: int = 5, per_block_per_session: int = 2
) -> tuple[np.ndarray, np.ndarray]:
    """9-class label × n_sessions × per_block_per_session sample 합성."""
    y: list[int] = []
    sid: list[str] = []
    for s in range(n_sessions):
        for b in range(9):
            for _ in range(per_block_per_session):
                y.append(b)
                sid.append(f"S{s:02d}")
    return (
        np.asarray(y, dtype=np.int64),
        np.asarray(sid, dtype=object),
    )


class TestGroupKFoldSplit:
    def test_no_session_leakage_5_fold(self) -> None:
        y, sid = _make_data(n_sessions=5, per_block_per_session=2)
        folds = list(group_kfold_split(y, session_ids=sid, n_splits=5))
        assert len(folds) == 5
        seen = np.zeros(y.shape[0], dtype=bool)
        for train_idx, val_idx in folds:
            train_sessions = set(sid[train_idx].tolist())
            val_sessions = set(sid[val_idx].tolist())
            assert train_sessions & val_sessions == set()
            assert len(train_idx) + len(val_idx) == y.shape[0]
            seen[val_idx] = True
        assert seen.all(), "every sample must appear in exactly one val fold"

    def test_val_session_count_per_fold(self) -> None:
        y, sid = _make_data(n_sessions=5, per_block_per_session=2)
        folds = list(group_kfold_split(y, session_ids=sid, n_splits=5))
        for _, val_idx in folds:
            assert len(set(sid[val_idx].tolist())) == 1

    def test_class_coverage_in_val(self) -> None:
        y, sid = _make_data(n_sessions=5, per_block_per_session=2)
        for _, val_idx in group_kfold_split(y, session_ids=sid, n_splits=5):
            unique_classes = set(y[val_idx].tolist())
            assert unique_classes == set(range(9))

    def test_n_splits_too_large(self) -> None:
        y, sid = _make_data(n_sessions=3, per_block_per_session=1)
        with pytest.raises(ValueError, match=r"unique session count"):
            list(group_kfold_split(y, session_ids=sid, n_splits=5))

    def test_n_splits_too_small(self) -> None:
        y, sid = _make_data(n_sessions=5, per_block_per_session=2)
        with pytest.raises(ValueError, match=r"n_splits must be >= 2"):
            list(group_kfold_split(y, session_ids=sid, n_splits=1))

    def test_length_mismatch(self) -> None:
        with pytest.raises(ValueError, match=r"length"):
            list(
                group_kfold_split(
                    np.array([0, 1, 2], dtype=np.int64),
                    session_ids=np.array(["S0", "S1"], dtype=object),
                    n_splits=2,
                )
            )

    def test_3_fold_with_3_sessions(self) -> None:
        y, sid = _make_data(n_sessions=3, per_block_per_session=1)
        folds = list(group_kfold_split(y, session_ids=sid, n_splits=3))
        assert len(folds) == 3
        for train_idx, val_idx in folds:
            assert (
                set(sid[train_idx].tolist()) & set(sid[val_idx].tolist())
                == set()
            )


class TestAssertNoSessionLeakage:
    def test_no_overlap(self) -> None:
        train = np.array(["S0", "S0", "S1"], dtype=object)
        val = np.array(["S2", "S2"], dtype=object)
        assert_no_session_leakage(train, val)

    def test_overlap_raises(self) -> None:
        train = np.array(["S0", "S1"], dtype=object)
        val = np.array(["S1", "S2"], dtype=object)
        with pytest.raises(ValueError, match=r"session leakage"):
            assert_no_session_leakage(train, val)

    def test_full_overlap_raises(self) -> None:
        train = np.array(["S0", "S1"], dtype=object)
        val = np.array(["S0", "S1"], dtype=object)
        with pytest.raises(ValueError, match=r"session leakage"):
            assert_no_session_leakage(train, val)
