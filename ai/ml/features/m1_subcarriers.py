"""M1 readiness scaffold — fixed 52-subcarrier mask helper.

Frame-level dynamic mask is forbidden. Always 0 columns over the dataset are
removed once and applied as a fixed index to every window.
"""

from __future__ import annotations

from typing import Sequence

import numpy as np

from ml.datasets.schema_input import CSIFrame

EXPECTED_VALID_COUNT = 52

DEFAULT_ZERO_COLS: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 32, 59, 60, 61, 62, 63)
DEFAULT_VALID_SUBCARRIER_IDX: tuple[int, ...] = tuple(
    i for i in range(64) if i not in DEFAULT_ZERO_COLS
)


class SubcarrierMaskError(ValueError):
    """Mask computation violated invariants (e.g., valid count != expected)."""


def compute_zero_columns(
    frames: Sequence[CSIFrame],
    *,
    threshold: float = 0.99,
) -> tuple[int, ...]:
    if not frames:
        raise SubcarrierMaskError("frames must be non-empty")
    if not (0.0 < threshold <= 1.0):
        raise SubcarrierMaskError(f"threshold must be in (0, 1], got {threshold}")
    sc = frames[0].subcarrier_count
    arr = np.array([list(f.amplitude) for f in frames], dtype=np.float64)
    if arr.shape[1] != sc:
        raise SubcarrierMaskError(
            f"amplitude length mismatch with subcarrier_count={sc}"
        )
    zero_ratio = (arr == 0.0).mean(axis=0)
    cols = tuple(int(i) for i in np.where(zero_ratio >= threshold)[0])
    return cols


def compute_fixed_mask(
    frames: Sequence[CSIFrame],
    *,
    threshold: float = 0.99,
    expected_valid: int = EXPECTED_VALID_COUNT,
) -> tuple[int, ...]:
    if not frames:
        raise SubcarrierMaskError("frames must be non-empty")
    sc = frames[0].subcarrier_count
    zero_cols = set(compute_zero_columns(frames, threshold=threshold))
    valid = tuple(i for i in range(sc) if i not in zero_cols)
    if len(valid) != expected_valid:
        raise SubcarrierMaskError(
            f"expected {expected_valid} valid subcarriers, got {len(valid)} "
            f"(zero_cols={sorted(zero_cols)})"
        )
    return valid


def apply_mask_2d(arr: np.ndarray, valid_idx: Sequence[int]) -> np.ndarray:
    if arr.ndim != 2:
        raise SubcarrierMaskError(f"arr must be 2D, got {arr.ndim}D")
    return arr[:, list(valid_idx)]
