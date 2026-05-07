"""Session-aware group split — train/val 간 session leakage 방지.

readiness scaffold — sklearn `GroupKFold` wrapper + per-fold leakage
assertion. handoff "session_id 기준 GroupKFold 또는 동등한 no-leak split"
정합.

본 모듈은 학습/평가를 수행하지 않는다 — fold index 만 yield.
"""

from __future__ import annotations

from collections.abc import Iterator

import numpy as np
from sklearn.model_selection import GroupKFold


def group_kfold_split(
    y: np.ndarray,
    *,
    session_ids: np.ndarray,
    n_splits: int = 5,
) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """session_id 기준 GroupKFold 분할 — train/val session 교집합 0 강제.

    Args:
        y: shape (N,) int label array (사용되지 않으나 sklearn API 정합).
        session_ids: shape (N,) session id array — 같은 세션의 sample 은
                     하나의 fold 에만 배정.
        n_splits: fold 수 (>= 2, <= unique session count).

    Yields:
        (train_idx, val_idx): 각 fold sample index pair.

    Raises:
        ValueError: shape mismatch, n_splits 부적합, leakage 발생.
    """
    y_arr = np.asarray(y)
    sid = np.asarray(session_ids)
    if y_arr.shape[0] != sid.shape[0]:
        raise ValueError(
            f"y length {y_arr.shape[0]} != session_ids length {sid.shape[0]}"
        )
    if n_splits < 2:
        raise ValueError(f"n_splits must be >= 2, got {n_splits}")
    n_unique = len(np.unique(sid))
    if n_splits > n_unique:
        raise ValueError(
            f"n_splits ({n_splits}) > unique session count ({n_unique})"
        )

    gkf = GroupKFold(n_splits=n_splits)
    for fold_idx, (train_idx, val_idx) in enumerate(gkf.split(y_arr, y_arr, sid)):
        train_sessions = set(sid[train_idx].tolist())
        val_sessions = set(sid[val_idx].tolist())
        overlap = train_sessions & val_sessions
        if overlap:
            raise ValueError(
                f"fold {fold_idx} session leakage: train ∩ val = {overlap}"
            )
        yield train_idx, val_idx


def assert_no_session_leakage(
    train_session_ids: np.ndarray,
    val_session_ids: np.ndarray,
) -> None:
    """train / val session id 교집합이 비어있는지 외부 assert helper.

    Raises:
        ValueError: 교집합이 비어있지 않음.
    """
    train_set = set(np.asarray(train_session_ids).tolist())
    val_set = set(np.asarray(val_session_ids).tolist())
    overlap = train_set & val_set
    if overlap:
        raise ValueError(f"session leakage: train ∩ val = {overlap}")
