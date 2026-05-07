"""Label transition window 제외 helper.

readiness scaffold — label 이 변하는 frame 주변 ±margin 을 학습/평가
후보에서 제외한다. 동일 시간대 두 block 위치 모호성 회피 (handoff
"label transition 구간 window 제외" 정합).

본 모듈은 학습/추론을 수행하지 않는다 — boolean keep mask 만 반환.
"""

from __future__ import annotations

import numpy as np

from .labels import validate_label_id


def detect_transition_indices(labels: np.ndarray) -> np.ndarray:
    """label 이 i-1 → i 에서 변하는 frame index 반환.

    Args:
        labels: shape (T,) 1D array.

    Returns:
        shape (K,) int64 array — labels[k] != labels[k-1] 인 k 목록.

    Raises:
        ValueError: 1D 가 아님.
    """
    arr = np.asarray(labels)
    if arr.ndim != 1:
        raise ValueError(f"labels must be 1D, got shape {arr.shape}")
    if arr.size <= 1:
        return np.empty(0, dtype=np.int64)
    diff = arr[1:] != arr[:-1]
    return (np.nonzero(diff)[0] + 1).astype(np.int64)


def exclude_transition_windows(
    labels: np.ndarray,
    *,
    transition_margin_frames: int,
) -> np.ndarray:
    """label 이 변경된 시점 주변 ±margin frame 을 제외하는 boolean keep mask.

    Args:
        labels: shape (T,) 1D 정수 array, label_id ∈ [0, 8].
        transition_margin_frames: transition 전후 제외할 frame 수 (>= 0).
                                   0 이면 모든 frame keep.

    Returns:
        shape (T,) bool array — True 인 frame 만 학습/평가 후보.

    Raises:
        ValueError: labels invalid (1D 아님, dtype 정수 아님, 범위 밖),
                    margin < 0.
    """
    arr = np.asarray(labels)
    if arr.ndim != 1:
        raise ValueError(f"labels must be 1D, got shape {arr.shape}")
    if not np.issubdtype(arr.dtype, np.integer):
        raise ValueError(f"labels dtype must be integer, got {arr.dtype}")
    if transition_margin_frames < 0:
        raise ValueError(
            f"transition_margin_frames must be >= 0, got "
            f"{transition_margin_frames}"
        )
    if arr.size > 0:
        for v in np.unique(arr):
            validate_label_id(int(v))

    T = arr.size
    keep = np.ones(T, dtype=bool)
    if T == 0 or transition_margin_frames == 0:
        return keep

    transitions = detect_transition_indices(arr)
    for k in transitions:
        lo = max(0, int(k) - transition_margin_frames)
        hi = min(T, int(k) + transition_margin_frames)
        keep[lo:hi] = False

    return keep
