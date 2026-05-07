"""M3 9-class block label schema (R14 M14-C, 방 안 3x3 grid).

readiness scaffold — label_id 0..8 만 허용, 잘못된 입력은 ValueError 즉시 실패.

handoff: docs/handoff/epic3_train_m3.md (M3 readiness scaffold).
실 학습 / KPI claim / Best 선정은 본 모듈 범위 외 — dedicated 3x3
block-labelled CSI 데이터 가용 시 follow-up.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np

N_BLOCKS: Final[int] = 9
VALID_LABEL_IDS: Final[tuple[int, ...]] = tuple(range(N_BLOCKS))


@dataclass(frozen=True)
class BlockLabel:
    """9-class block label (R14 3x3 grid, label_id ∈ [0, 8])."""

    label_id: int

    def __post_init__(self) -> None:
        validate_label_id(self.label_id)


def validate_label_id(label_id: object) -> None:
    """label_id 가 정수형이며 0..8 범위인지 검증.

    Raises:
        ValueError: 정수 아님, 범위 밖, bool, NaN/Inf 등.
    """
    if isinstance(label_id, bool):
        raise ValueError(f"label_id must be int in [0, 8], got bool: {label_id!r}")
    if isinstance(label_id, (int, np.integer)):
        v = int(label_id)
    else:
        raise ValueError(
            f"label_id must be int in [0, 8], got "
            f"{type(label_id).__name__}: {label_id!r}"
        )
    if v < 0 or v >= N_BLOCKS:
        raise ValueError(f"label_id must be in [0, {N_BLOCKS - 1}], got {v}")


def validate_label_array(labels: np.ndarray) -> None:
    """1D 정수 array 의 모든 원소가 0..8 범위인지 검증.

    Raises:
        ValueError: 1D 아님, 정수 dtype 아님, 범위 밖.
    """
    arr = np.asarray(labels)
    if arr.ndim != 1:
        raise ValueError(f"labels must be 1D array, got shape {arr.shape}")
    if not np.issubdtype(arr.dtype, np.integer):
        raise ValueError(f"labels dtype must be integer, got {arr.dtype}")
    if arr.size == 0:
        return
    lo, hi = int(arr.min()), int(arr.max())
    if lo < 0 or hi >= N_BLOCKS:
        raise ValueError(
            f"labels must be in [0, {N_BLOCKS - 1}], got range [{lo}, {hi}]"
        )
