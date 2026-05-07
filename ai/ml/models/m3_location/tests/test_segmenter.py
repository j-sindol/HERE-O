"""M3 readiness — segmenter.py transition window 테스트."""

from __future__ import annotations

import numpy as np
import pytest

from ml.models.m3_location.segmenter import (
    detect_transition_indices,
    exclude_transition_windows,
)


class TestDetectTransitionIndices:
    def test_no_transition(self) -> None:
        labels = np.array([3, 3, 3, 3], dtype=np.int64)
        out = detect_transition_indices(labels)
        assert out.size == 0

    def test_single_transition(self) -> None:
        labels = np.array([0, 0, 1, 1, 1], dtype=np.int64)
        out = detect_transition_indices(labels)
        np.testing.assert_array_equal(out, [2])

    def test_multiple_transitions(self) -> None:
        labels = np.array([0, 0, 1, 2, 2, 2, 3], dtype=np.int64)
        out = detect_transition_indices(labels)
        np.testing.assert_array_equal(out, [2, 3, 6])

    def test_empty(self) -> None:
        out = detect_transition_indices(np.array([], dtype=np.int64))
        assert out.size == 0

    def test_single_element(self) -> None:
        out = detect_transition_indices(np.array([5], dtype=np.int64))
        assert out.size == 0

    def test_2d_rejected(self) -> None:
        with pytest.raises(ValueError, match=r"must be 1D"):
            detect_transition_indices(np.zeros((2, 2), dtype=np.int64))


class TestExcludeTransitionWindows:
    def test_zero_margin_no_excludes(self) -> None:
        labels = np.array([0, 0, 1, 1], dtype=np.int64)
        keep = exclude_transition_windows(labels, transition_margin_frames=0)
        np.testing.assert_array_equal(keep, [True, True, True, True])

    def test_margin_1_at_transition_2(self) -> None:
        labels = np.array([0, 0, 1, 1, 1], dtype=np.int64)
        keep = exclude_transition_windows(labels, transition_margin_frames=1)
        np.testing.assert_array_equal(
            keep, [True, False, False, True, True]
        )

    def test_margin_2_at_transition_3(self) -> None:
        labels = np.array([0, 0, 0, 1, 1, 1, 1], dtype=np.int64)
        keep = exclude_transition_windows(labels, transition_margin_frames=2)
        np.testing.assert_array_equal(
            keep, [True, False, False, False, False, True, True]
        )

    def test_two_transitions_overlap(self) -> None:
        labels = np.array([0, 0, 1, 1, 2, 2], dtype=np.int64)
        keep = exclude_transition_windows(labels, transition_margin_frames=2)
        np.testing.assert_array_equal(keep, [False] * 6)

    def test_no_transition_all_kept(self) -> None:
        labels = np.array([3] * 10, dtype=np.int64)
        keep = exclude_transition_windows(labels, transition_margin_frames=2)
        np.testing.assert_array_equal(keep, [True] * 10)

    def test_empty_array(self) -> None:
        keep = exclude_transition_windows(
            np.array([], dtype=np.int64), transition_margin_frames=1
        )
        assert keep.size == 0
        assert keep.dtype == bool

    def test_invalid_label_value(self) -> None:
        labels = np.array([0, 9], dtype=np.int64)
        with pytest.raises(ValueError, match=r"label_id must be in"):
            exclude_transition_windows(labels, transition_margin_frames=1)

    def test_negative_margin(self) -> None:
        labels = np.array([0, 1], dtype=np.int64)
        with pytest.raises(ValueError, match=r"margin_frames must be >= 0"):
            exclude_transition_windows(labels, transition_margin_frames=-1)

    def test_non_integer_dtype(self) -> None:
        labels = np.array([0.0, 1.0])
        with pytest.raises(ValueError, match=r"dtype must be integer"):
            exclude_transition_windows(labels, transition_margin_frames=1)

    def test_2d_rejected(self) -> None:
        with pytest.raises(ValueError, match=r"must be 1D"):
            exclude_transition_windows(
                np.zeros((2, 2), dtype=np.int64), transition_margin_frames=1
            )
