"""M3 readiness — metrics.py Top-k / 9-class confusion matrix 테스트."""

from __future__ import annotations

import numpy as np
import pytest

from ml.models.m3_location.metrics import (
    confusion_matrix_9class,
    top_k_accuracy,
)


class TestTopKAccuracy:
    def test_top1_perfect(self) -> None:
        y_true = np.array([0, 1, 2], dtype=np.int64)
        y_proba = np.eye(9)[y_true]
        assert top_k_accuracy(y_true, y_proba, k=1) == 1.0

    def test_top1_zero(self) -> None:
        y_true = np.array([0, 1, 2], dtype=np.int64)
        y_proba = np.tile(np.eye(9)[8], (3, 1))
        assert top_k_accuracy(y_true, y_proba, k=1) == 0.0

    def test_top2_recovers_when_top1_missed(self) -> None:
        proba = np.array(
            [
                [0.4, 0.5, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.1],
                [0.0, 0.9, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.1],
            ]
        )
        y_true = np.array([0, 1], dtype=np.int64)
        assert top_k_accuracy(y_true, proba, k=1) == 0.5
        assert top_k_accuracy(y_true, proba, k=2) == 1.0

    def test_known_fixture_75_top1_100_top2(self) -> None:
        """4 sample fixture — 손계산: top-1 hit 3건, top-2 hit 4건."""
        proba = np.array(
            [
                [0.9, 0.05, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.05],
                [0.05, 0.9, 0.05, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
                [0.0, 0.0, 0.9, 0.05, 0.0, 0.0, 0.0, 0.0, 0.05],
                [0.4, 0.5, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.1],
            ]
        )
        y_true = np.array([0, 1, 2, 0], dtype=np.int64)
        assert top_k_accuracy(y_true, proba, k=1) == pytest.approx(0.75)
        assert top_k_accuracy(y_true, proba, k=2) == pytest.approx(1.0)
        assert top_k_accuracy(y_true, proba, k=3) == pytest.approx(1.0)

    def test_uniform_proba_top1(self) -> None:
        # uniform proba 의 top-1 은 stable argsort 로 항상 class 0 →
        # true=0 인 sample 만 hit.
        n = 9
        y_true = np.arange(n, dtype=np.int64)
        proba = np.full((n, 9), 1.0 / 9.0)
        assert top_k_accuracy(y_true, proba, k=1) == pytest.approx(1.0 / n)

    def test_k_out_of_range_high(self) -> None:
        y = np.array([0], dtype=np.int64)
        proba = np.eye(9)[:1]
        with pytest.raises(ValueError, match=r"k must be in"):
            top_k_accuracy(y, proba, k=10)

    def test_k_out_of_range_zero(self) -> None:
        y = np.array([0], dtype=np.int64)
        proba = np.eye(9)[:1]
        with pytest.raises(ValueError, match=r"k must be in"):
            top_k_accuracy(y, proba, k=0)

    def test_proba_row_count_mismatch(self) -> None:
        y = np.array([0, 1], dtype=np.int64)
        proba = np.zeros((3, 9))
        with pytest.raises(ValueError, match=r"y_proba rows"):
            top_k_accuracy(y, proba, k=1)

    def test_proba_class_count_mismatch(self) -> None:
        y = np.array([0, 1], dtype=np.int64)
        proba = np.zeros((2, 5))
        with pytest.raises(ValueError, match=r"y_proba must be shape"):
            top_k_accuracy(y, proba, k=1)

    def test_invalid_label(self) -> None:
        y = np.array([0, 9], dtype=np.int64)
        proba = np.zeros((2, 9))
        with pytest.raises(ValueError, match=r"labels must be in"):
            top_k_accuracy(y, proba, k=1)

    def test_empty(self) -> None:
        y = np.array([], dtype=np.int64)
        proba = np.zeros((0, 9))
        assert top_k_accuracy(y, proba, k=1) == 0.0


class TestConfusionMatrix9Class:
    def test_perfect_diagonal(self) -> None:
        y_true = np.arange(9, dtype=np.int64)
        y_pred = y_true.copy()
        cm = confusion_matrix_9class(y_true, y_pred)
        assert cm.shape == (9, 9)
        assert cm.dtype == np.int64
        np.testing.assert_array_equal(cm, np.eye(9, dtype=np.int64))

    def test_all_misclassified_to_zero(self) -> None:
        y_true = np.array([1, 2, 3], dtype=np.int64)
        y_pred = np.array([0, 0, 0], dtype=np.int64)
        cm = confusion_matrix_9class(y_true, y_pred)
        assert cm[1, 0] == 1
        assert cm[2, 0] == 1
        assert cm[3, 0] == 1
        assert cm.sum() == 3

    def test_absent_classes_yield_zero_rows_cols(self) -> None:
        y_true = np.array([0, 1, 2, 3, 4], dtype=np.int64)
        y_pred = np.array([0, 1, 2, 3, 4], dtype=np.int64)
        cm = confusion_matrix_9class(y_true, y_pred)
        assert cm.shape == (9, 9)
        np.testing.assert_array_equal(cm[5:, :], 0)
        np.testing.assert_array_equal(cm[:, 5:], 0)

    def test_length_mismatch(self) -> None:
        with pytest.raises(ValueError, match=r"length"):
            confusion_matrix_9class(
                np.array([0, 1], dtype=np.int64),
                np.array([0], dtype=np.int64),
            )

    def test_invalid_label_in_pred(self) -> None:
        with pytest.raises(ValueError, match=r"labels must be in"):
            confusion_matrix_9class(
                np.array([0, 1], dtype=np.int64),
                np.array([0, 9], dtype=np.int64),
            )

    def test_invalid_label_in_true(self) -> None:
        with pytest.raises(ValueError, match=r"labels must be in"):
            confusion_matrix_9class(
                np.array([0, -1], dtype=np.int64),
                np.array([0, 1], dtype=np.int64),
            )

    def test_empty(self) -> None:
        y = np.array([], dtype=np.int64)
        cm = confusion_matrix_9class(y, y)
        assert cm.shape == (9, 9)
        assert cm.sum() == 0
