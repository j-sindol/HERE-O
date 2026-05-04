"""noise_floor 자체 추정 — decisions/05 M5-E + M5-F.

ESP32 wifi_csi_info_t.noise_floor 가 신뢰 가능 시 그대로 사용,
미동작 / 0 / NaN 일 때 baseline period variance + 운영 중 quiet window
5th percentile 의 가중 하이브리드로 추정한다.

source 출처를 NoiseFloorEstimate 에 명시 (M5-F) — 하위 모듈 (M1 wander/jitter,
M2 SNR, M3 정규화, needs_review threshold) 에서 신뢰도 분기 가능.
"""

from __future__ import annotations

from typing import Literal, NamedTuple

import numpy as np


NoiseFloorSource = Literal[
    "esp32",
    "ai_estimated_hybrid",
    "ai_estimated_baseline_only",
    "ai_estimated_quiet_only",
    "unknown",
]


class NoiseFloorEstimate(NamedTuple):
    """noise_floor 추정 결과."""

    floor: float
    source: NoiseFloorSource
    baseline_var: float | None
    quiet_var: float | None


def _is_valid_esp32(value: float | None) -> bool:
    """ESP32 noise_floor reject 기준 (decisions/05 §2-3).

    None / 0 / NaN / Inf 는 미동작 케이스로 본다.
    """
    if value is None:
        return False
    if not np.isfinite(value):
        return False
    if value == 0:
        return False
    return True


def estimate_noise_floor(
    *,
    baseline_var: float | None = None,
    recent_window: np.ndarray | None = None,
    esp32_value: float | None = None,
    baseline_weight: float = 0.7,
    quiet_weight: float = 0.3,
    quiet_percentile: float = 5.0,
) -> NoiseFloorEstimate:
    """하이브리드 noise_floor 추정.

    우선순위:
      1. esp32_value 가 valid → source="esp32"
      2. baseline + recent → hybrid
      3. baseline 만 → baseline_only
      4. recent 만 → quiet_only
      5. 둘 다 없음 → unknown (floor=NaN)

    Args:
        baseline_var: NVS 저장된 빈 방 amplitude variance.
        recent_window: 최근 amplitude 윈도우 — 임의 차원, axis=0 시간축.
        esp32_value: ESP32 wifi_csi_info_t.noise_floor (valid 시 우선).
        baseline_weight, quiet_weight: 하이브리드 가중치 (sum 자동 normalize).
        quiet_percentile: quiet window 의 분위수 (기본 5.0 — 5th percentile).

    Returns:
        NoiseFloorEstimate.
    """
    if quiet_percentile < 0 or quiet_percentile > 100:
        raise ValueError(f"quiet_percentile must be in [0, 100], got {quiet_percentile}")

    if _is_valid_esp32(esp32_value):
        assert esp32_value is not None
        return NoiseFloorEstimate(
            floor=float(esp32_value),
            source="esp32",
            baseline_var=baseline_var,
            quiet_var=None,
        )

    quiet_var: float | None = None
    if recent_window is not None and recent_window.size > 0 and recent_window.shape[0] >= 2:
        per_unit_var = np.nanvar(np.abs(recent_window), axis=0)
        quiet_var = float(np.nanpercentile(per_unit_var, quiet_percentile))

    has_baseline = baseline_var is not None and np.isfinite(baseline_var)
    has_quiet = quiet_var is not None and np.isfinite(quiet_var)

    if has_baseline and has_quiet:
        w_sum = baseline_weight + quiet_weight
        if w_sum <= 0:
            raise ValueError(f"weights must sum to >0, got {w_sum}")
        wb = baseline_weight / w_sum
        wq = quiet_weight / w_sum
        floor = wb * float(baseline_var) + wq * quiet_var  # type: ignore[arg-type]
        return NoiseFloorEstimate(
            floor=floor,
            source="ai_estimated_hybrid",
            baseline_var=float(baseline_var),  # type: ignore[arg-type]
            quiet_var=quiet_var,
        )
    if has_baseline:
        return NoiseFloorEstimate(
            floor=float(baseline_var),  # type: ignore[arg-type]
            source="ai_estimated_baseline_only",
            baseline_var=float(baseline_var),  # type: ignore[arg-type]
            quiet_var=None,
        )
    if has_quiet:
        return NoiseFloorEstimate(
            floor=quiet_var,  # type: ignore[arg-type]
            source="ai_estimated_quiet_only",
            baseline_var=None,
            quiet_var=quiet_var,
        )
    return NoiseFloorEstimate(
        floor=float("nan"),
        source="unknown",
        baseline_var=None,
        quiet_var=None,
    )
