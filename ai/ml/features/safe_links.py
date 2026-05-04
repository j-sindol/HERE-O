"""Safe link 동적 선택 — decisions/05 M5-B.

28 무방향 링크(R14 baseline) variance 기반으로 안정한 링크만 선택한다.
median variance 의 N 배를 초과하는 링크는 제외 — mesh 의 통계적 흡수로
effective stabilization time 을 단축한다 (decisions/05 §4-4).

M3 zone classifier 는 safe link 만 입력으로 받고, M1 / M2 는 28 링크 전체 사용
(decisions/05 §4-3).
"""

from __future__ import annotations

from typing import NamedTuple

import numpy as np
from numpy.typing import NDArray

SafeLinkMask = NDArray[np.bool_]


class SafeLinkResult(NamedTuple):
    """safe link 선택 결과."""

    mask: SafeLinkMask
    selected_indices: list[int]
    per_link_var: NDArray[np.float64]
    threshold: float
    fallback: bool


def select_safe_links(
    csi_window: np.ndarray,
    *,
    safe_link_ratio: float = 1.5,
    min_safe_links: int = 8,
) -> SafeLinkResult:
    """28 링크 variance 기반 안정 링크 선택.

    Args:
        csi_window: shape (T, n_links, n_subcarriers).
                    링크 축은 axis=1.
        safe_link_ratio: median variance 대비 N 배 미만 = safe. 기본 1.5.
        min_safe_links: safe link 최소 개수. 미만이면 fallback=True (모두 unstable
                        → 호출 측에서 transient 처리 권고, decisions/05 §4-2).

    Returns:
        SafeLinkResult — fallback=True 일 때 mask 는 모두 False.
    """
    if csi_window.ndim != 3:
        raise ValueError(f"csi_window must be 3D (T, n_links, n_subcarriers), got {csi_window.ndim}D")
    if min_safe_links < 1:
        raise ValueError(f"min_safe_links must be ≥1, got {min_safe_links}")

    amplitude = np.abs(csi_window)
    per_link_var = np.nanvar(amplitude, axis=(0, 2)).astype(np.float64)
    median_var = float(np.nanmedian(per_link_var))
    threshold = median_var * safe_link_ratio

    mask = per_link_var < threshold
    n_safe = int(mask.sum())
    fallback = n_safe < min_safe_links

    if fallback:
        mask = np.zeros_like(mask, dtype=bool)
        selected_indices: list[int] = []
    else:
        selected_indices = np.where(mask)[0].astype(int).tolist()

    return SafeLinkResult(
        mask=mask,
        selected_indices=selected_indices,
        per_link_var=per_link_var,
        threshold=threshold,
        fallback=fallback,
    )
