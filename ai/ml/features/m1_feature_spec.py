"""M1 readiness scaffold — FeatureSpec.

Frozen dataclass with stable JSON + sha256. Default `latency_5s` spec
(fs=10 Hz, window=50, stride=25, phase required) drives a 829-dim vector
through `ml.features.store.build_features` + `to_array`.

No training, no MLflow, no Registry imports.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from ml.features.m1_subcarriers import DEFAULT_VALID_SUBCARRIER_IDX
from ml.features.store import FeatureVector, build_features, to_array

EXPECTED_DIM_DEFAULT = 829
NYQUIST_SAFE_HIGH_DEFAULT = 5.0 - 1e-6


class FeatureDimError(ValueError):
    """FeatureSpec output dimension drift or shape mismatch."""


@dataclass(frozen=True)
class M1FeatureSpec:
    fs_hz: float = 10.0
    window_size: int = 50
    stride: int = 25
    valid_subcarrier_idx: tuple[int, ...] = DEFAULT_VALID_SUBCARRIER_IDX
    breathing_band: tuple[float, float] = (0.1, 0.5)
    psd_bands: tuple[tuple[float, float], ...] = (
        (0.5, 2.0),
        (2.0, NYQUIST_SAFE_HIGH_DEFAULT),
    )
    rolling_window: int = 16
    phase_required: bool = True
    expected_dim: int = EXPECTED_DIM_DEFAULT

    @classmethod
    def default(cls) -> "M1FeatureSpec":
        return cls()

    def to_stable_dict(self) -> dict[str, Any]:
        return {
            "fs_hz": float(self.fs_hz),
            "window_size": int(self.window_size),
            "stride": int(self.stride),
            "valid_subcarrier_idx": list(self.valid_subcarrier_idx),
            "breathing_band": list(self.breathing_band),
            "psd_bands": [list(b) for b in self.psd_bands],
            "rolling_window": int(self.rolling_window),
            "phase_required": bool(self.phase_required),
            "expected_dim": int(self.expected_dim),
        }

    def to_stable_json(self) -> str:
        return json.dumps(
            self.to_stable_dict(), sort_keys=True, separators=(",", ":")
        )

    def sha256(self) -> str:
        return hashlib.sha256(self.to_stable_json().encode("utf-8")).hexdigest()

    @classmethod
    def from_stable_json(cls, source: str | dict) -> "M1FeatureSpec":
        d = json.loads(source) if isinstance(source, str) else dict(source)
        return cls(
            fs_hz=float(d["fs_hz"]),
            window_size=int(d["window_size"]),
            stride=int(d["stride"]),
            valid_subcarrier_idx=tuple(int(i) for i in d["valid_subcarrier_idx"]),
            breathing_band=tuple(float(x) for x in d["breathing_band"]),
            psd_bands=tuple(tuple(float(x) for x in b) for b in d["psd_bands"]),
            rolling_window=int(d["rolling_window"]),
            phase_required=bool(d["phase_required"]),
            expected_dim=int(d.get("expected_dim", EXPECTED_DIM_DEFAULT)),
        )

    def write_json(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(self.to_stable_json(), encoding="utf-8")
        return p


def build_feature_vector(
    spec: M1FeatureSpec,
    amplitude: np.ndarray,
    phase: np.ndarray | None,
    *,
    assert_dim: bool = True,
) -> tuple[FeatureVector, np.ndarray]:
    """Apply spec to a (T, S) window. Caller is responsible for subcarrier mask."""
    if spec.phase_required and phase is None:
        raise FeatureDimError("phase_required=True but phase is None")
    if amplitude.ndim != 2:
        raise FeatureDimError(f"amplitude must be 2D, got {amplitude.ndim}D")
    expected_s = len(spec.valid_subcarrier_idx)
    if amplitude.shape[1] != expected_s:
        raise FeatureDimError(
            f"amplitude shape mismatch: got {amplitude.shape}, "
            f"expected (T, {expected_s})"
        )
    if phase is not None and phase.shape != amplitude.shape:
        raise FeatureDimError(
            f"phase shape {phase.shape} != amplitude shape {amplitude.shape}"
        )
    fv = build_features(
        amplitude,
        phase=phase,
        fs=float(spec.fs_hz),
        breathing_band=tuple(spec.breathing_band),
        psd_bands=[tuple(b) for b in spec.psd_bands],
        rolling_window=int(spec.rolling_window),
    )
    arr = to_array(fv)
    if assert_dim and arr.shape[0] != spec.expected_dim:
        raise FeatureDimError(
            f"FeatureSpec dim drift: got {arr.shape[0]}, expected {spec.expected_dim}"
        )
    return fv, arr
