"""M3 readiness metric skeleton — Top-1 / Top-2 / 9-class confusion matrix.

readiness scaffold — fixture 에서 기대값 명확히 검증 가능한 단순 함수.
KPI 임계 비교 / Best 선정 / 성능 claim 은 본 모듈 범위 외 (handoff 금지).

confusion_matrix_9class 는 absent class 에 대해서도 0 row/col 을 유지
하는 (9, 9) shape 보장 — sklearn `confusion_matrix(labels=range(9))` 와
정합.
"""

from __future__ import annotations

import numpy as np

from .labels import N_BLOCKS, validate_label_array


def top_k_accuracy(
    y_true: np.ndarray,
    y_proba: np.ndarray,
    *,
    k: int,
) -> float:
    """Top-k accuracy — true label 이 prediction probability 의 top-k 안에 있는지.

    Args:
        y_true: shape (N,) 정수 label array (label_id ∈ [0, 8]).
        y_proba: shape (N, 9) float probability array. row sum 정규화 X
                 (argsort 기반이라 단조 변환 무관).
        k: 1..9.

    Returns:
        accuracy ∈ [0.0, 1.0].

    Raises:
        ValueError: shape mismatch, k 범위 밖, label invalid.
    """
    validate_label_array(y_true)
    proba = np.asarray(y_proba, dtype=np.float64)
    if proba.ndim != 2 or proba.shape[1] != N_BLOCKS:
        raise ValueError(
            f"y_proba must be shape (N, {N_BLOCKS}), got {proba.shape}"
        )
    if proba.shape[0] != y_true.shape[0]:
        raise ValueError(
            f"y_true length {y_true.shape[0]} != y_proba rows {proba.shape[0]}"
        )
    if not (1 <= k <= N_BLOCKS):
        raise ValueError(f"k must be in [1, {N_BLOCKS}], got {k}")
    if proba.shape[0] == 0:
        return 0.0

    top_k_idx = np.argsort(-proba, axis=1, kind="stable")[:, :k]
    hits = np.any(top_k_idx == y_true[:, None], axis=1)
    return float(hits.mean())


def confusion_matrix_9class(
    y_true: np.ndarray,
    y_pred: np.ndarray,
) -> np.ndarray:
    """9x9 confusion matrix — labels fixed to [0..8], absent class 도 0 row/col.

    Args:
        y_true: shape (N,) 정수 label array.
        y_pred: shape (N,) 정수 prediction array.

    Returns:
        shape (9, 9) int64 — cm[i, j] = (true=i, pred=j) count.

    Raises:
        ValueError: shape mismatch, label invalid.
    """
    validate_label_array(y_true)
    validate_label_array(y_pred)
    if y_true.shape[0] != y_pred.shape[0]:
        raise ValueError(
            f"y_true length {y_true.shape[0]} != y_pred length {y_pred.shape[0]}"
        )
    cm = np.zeros((N_BLOCKS, N_BLOCKS), dtype=np.int64)
    for t, p in zip(y_true.tolist(), y_pred.tolist(), strict=True):
        cm[int(t), int(p)] += 1
    return cm
