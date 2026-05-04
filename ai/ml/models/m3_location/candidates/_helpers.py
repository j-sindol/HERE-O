"""M3 후보 공통 헬퍼 — 9-class 확률 분포 → M3Prediction 변환.

R14 M14-C invariant:
    - block_heatmap.shape == (N_BLOCKS,)
    - block_heatmap.dtype == float64
    - block_heatmap.sum() ≈ 1.0
    - 0 <= label <= N_BLOCKS - 1
"""

from __future__ import annotations

import numpy as np

from ..m1_protocol import M3Prediction

N_BLOCKS = 9


def probs_to_prediction(
    proba: np.ndarray,
    *,
    model_version: str,
    regime: str | None = None,
    extra_evidence: dict | None = None,
) -> M3Prediction:
    """9-class 확률 분포 → M3Prediction (block_heatmap evidence 부착).

    합이 1이 아닌 입력은 정규화하여 invariant 유지. 합이 0 이하면 ValueError.
    """
    if proba.ndim != 1 or proba.shape[0] != N_BLOCKS:
        raise ValueError(
            f"proba must be 1D shape ({N_BLOCKS},), got {proba.shape}"
        )
    arr = np.asarray(proba, dtype=np.float64).ravel()
    if not np.all(np.isfinite(arr)):
        raise ValueError("proba contains non-finite values")
    s = float(arr.sum())
    if s <= 0:
        raise ValueError(f"proba sum must be positive, got {s}")
    arr = arr / s

    label = int(np.argmax(arr))
    confidence = float(arr[label])
    evidence: dict = {"block_heatmap": arr}
    if regime:
        evidence["regime"] = regime
    if extra_evidence:
        evidence.update(extra_evidence)
    return M3Prediction(
        label=label,
        confidence=round(confidence, 4),
        model_version=model_version,
        evidence=evidence,
    )
