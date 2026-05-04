"""Transient detector — decisions/05 M5-A.

mesh 평균 amplitude variance 가 baseline 대비 임계값을 초과할 때
transient (진입/이탈/대규모 환경 변화) 로 판정한다.

KPI 주장 X. 시간 가속 적용 X (settling 5-30s 본질 보존).
4-6 Progressive refinement 에서 InferenceBundle DTO 의 `is_transient` /
`transient_progress` 로 합류한다 (R13 INV-1/2/3 정합).
"""

from __future__ import annotations

from typing import NamedTuple

import numpy as np


class TransientResult(NamedTuple):
    """transient 검출 결과."""

    is_transient: bool
    progress: float | None
    current_var: float
    baseline_var: float
    threshold: float


def detect_transient(
    csi_window: np.ndarray,
    baseline_var: float,
    *,
    transient_ratio: float = 5.0,
    progress_window_s: float = 30.0,
    settling_start_ts: float | None = None,
    now_ts: float | None = None,
) -> TransientResult:
    """mesh variance 기반 transient 검출.

    Args:
        csi_window: shape (T, n_links, n_subcarriers) 또는 (T, n_subcarriers).
                    임의 차원 ≥ 2 허용 — axis=0 시간축 variance 후 나머지 축 평균.
        baseline_var: 빈 방 baseline 의 mesh 평균 variance (NVS 저장).
        transient_ratio: baseline 대비 N 배 초과 시 transient. 기본 5.0.
        progress_window_s: settling window 길이 (초). 기본 30.0.
        settling_start_ts: transient 시작 wall-clock 초. progress 계산용.
        now_ts: 현재 wall-clock 초. progress 계산용.

    Returns:
        TransientResult.

        - `is_transient = True` 일 때만 `progress` 계산 (R13 INV-3 정합).
        - `progress` 는 0.0 ~ 1.0 으로 clip. settling_start_ts/now_ts 미주어지면 None.
    """
    if csi_window.ndim < 2:
        raise ValueError(f"csi_window must be ≥2D, got {csi_window.ndim}D")
    if csi_window.shape[0] < 2:
        raise ValueError(f"csi_window axis=0 (time) must have ≥2 samples, got {csi_window.shape[0]}")
    if not np.isfinite(baseline_var) or baseline_var < 0:
        raise ValueError(f"baseline_var must be finite and ≥0, got {baseline_var}")

    amplitude = np.abs(csi_window)
    var_per_unit = np.nanvar(amplitude, axis=0)
    current_var = float(np.nanmean(var_per_unit))

    threshold = baseline_var * transient_ratio
    is_transient = current_var > threshold

    progress: float | None = None
    if is_transient and settling_start_ts is not None and now_ts is not None and progress_window_s > 0:
        elapsed = now_ts - settling_start_ts
        progress = float(np.clip(elapsed / progress_window_s, 0.0, 1.0))

    return TransientResult(
        is_transient=bool(is_transient),
        progress=progress,
        current_var=current_var,
        baseline_var=float(baseline_var),
        threshold=float(threshold),
    )
