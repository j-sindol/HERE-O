from __future__ import annotations

import logging
import math
import os
import warnings
from collections import Counter
from pathlib import Path
from typing import Any

import joblib
import numpy as np

log = logging.getLogger(__name__)

_DEFAULT_MODEL_DIR = Path(__file__).resolve().parents[2] / "models" / "current"
_LIVE_LINK_TTL_MS = int(float(os.getenv("LIVE_INFERENCE_LINK_TTL_S", "15")) * 1000)
warnings.filterwarnings(
    "ignore",
    message="X does not have valid feature names",
    category=UserWarning,
)


class FastModeInferenceEngine:
    """Sub-second M1/M3 inference from the live InferenceEngine rolling buffers."""

    def __init__(self, model_dir: Path | None = None) -> None:
        self._model_dir = model_dir or _DEFAULT_MODEL_DIR
        self._manifest_path = self._model_dir / "fastmode_manifest.json"
        self._artifact_path: Path | None = None
        self._manifest: dict[str, Any] | None = None
        self._artifact: dict[str, Any] | None = None
        self._load()

    @property
    def available(self) -> bool:
        return self._artifact is not None

    def _load(self) -> None:
        if not self._manifest_path.exists():
            log.warning("fastmode disabled: manifest missing at %s", self._manifest_path)
            return
        try:
            self._manifest = _read_json(self._manifest_path)
            self._artifact_path = self._model_dir / str(self._manifest["artifact_path"])
            self._artifact = joblib.load(self._artifact_path)
            log.info(
                "fastmode loaded: package=%s artifact=%s",
                self._artifact.get("model_package"),
                self._artifact_path,
            )
        except Exception as exc:
            self._manifest = None
            self._artifact = None
            log.error("fastmode load failed: %s", exc, exc_info=True)

    def predict(self, engine: Any, baseline: dict | None, layout: dict | None) -> dict[str, Any]:
        if self._artifact is None:
            return _result(0, "UNKNOWN", [], source="fastmode", reason="artifact_missing")
        if baseline is None:
            return _result(0, "UNKNOWN", [], source="fastmode", reason="baseline_missing")

        features = _extract_features(engine, baseline, layout, self._artifact)
        if features is None:
            return _result(0, "UNKNOWN", [], source="fastmode", reason="insufficient_active_links")

        feature_names = self._artifact["feature_names"]
        X = np.asarray([[float(features.get(name, 0.0)) for name in feature_names]], dtype=float)

        m1 = self._artifact["m1_occupancy"]
        m1_model = m1["model"]
        classes = [int(v) for v in getattr(m1_model, "classes_", m1.get("classes", [0, 1]))]
        if hasattr(m1_model, "predict_proba") and 1 in classes:
            proba = m1_model.predict_proba(X)[0]
            occupied_probability = float(proba[classes.index(1)])
        else:
            occupied_probability = float(m1_model.predict(X)[0])

        weak_threshold = float(m1.get("weak_threshold", 0.5))
        stable_threshold = float(m1.get("stable_threshold", 0.8))
        occupied_threshold = float(m1.get("threshold", 0.65))
        residual_low_threshold = float(features.get("residual_low_threshold", 0.0))
        residual_energy_total = float(features.get("energy_total", 0.0))
        residual_guard_none = (
            residual_low_threshold > 0.0
            and math.isfinite(residual_energy_total)
            and residual_energy_total < residual_low_threshold
        )
        occupied = occupied_probability >= weak_threshold
        if occupied_probability >= stable_threshold:
            status = "STABLE"
        elif occupied_probability >= weak_threshold:
            status = "WEAK"
        else:
            status = "NONE"
        if residual_guard_none:
            occupied = False
            status = "NONE"

        location_zone: list[dict[str, float]] = []
        position_id = None
        position_probability = None
        if occupied:
            location_zone, position_id, position_probability = _predict_position(
                self._artifact["m3_position"],
                X,
            )
            if not location_zone:
                location_zone = [
                    {
                        "x": round(float(features.get("weighted_x", 0.5)), 4),
                        "y": round(float(features.get("weighted_y", 0.5)), 4),
                    }
                ]

        result = _result(
            0 if residual_guard_none else (1 if occupied_probability >= occupied_threshold else 0),
            status,
            location_zone if occupied else [],
            source="fastmode",
        )
        result.update(
            {
                "model_package": self._artifact.get("model_package"),
                "occupied_probability": round(occupied_probability, 6),
                "active_link_count": int(features.get("active_link_count", 0)),
                "fresh_link_ttl_ms": int(features.get("fresh_link_ttl_ms", 0)),
                "residual_energy_total": round(residual_energy_total, 6),
                "residual_low_threshold": round(residual_low_threshold, 6),
                "residual_guard_none": bool(residual_guard_none),
                "position_id": position_id,
                "position_probability": None if position_probability is None else round(float(position_probability), 6),
            }
        )
        return result


def _read_json(path: Path) -> dict[str, Any]:
    import json

    return json.loads(path.read_text(encoding="utf-8"))


def _predict_position(m3: dict[str, Any], X: np.ndarray) -> tuple[list[dict[str, float]], str | None, float | None]:
    clf = m3.get("classifier")
    reg = m3.get("regressor")
    position_id = None
    position_probability = None
    if clf is not None:
        position_id = str(clf.predict(X)[0])
        if hasattr(clf, "predict_proba"):
            proba = clf.predict_proba(X)[0]
            classes = [str(c) for c in clf.classes_]
            idx = classes.index(position_id) if position_id in classes else int(np.argmax(proba))
            position_probability = float(proba[idx])

    xy = None
    if reg is not None:
        xy = np.clip(reg.predict(X)[0], 0.0, 1.0)
    if xy is None and position_id:
        center = (m3.get("position_centers") or {}).get(position_id) or {}
        if "x" in center and "y" in center:
            xy = np.asarray([float(center["x"]), float(center["y"])], dtype=float)
    if xy is None:
        return [], position_id, position_probability
    return [{"x": round(float(xy[0]), 4), "y": round(float(xy[1]), 4)}], position_id, position_probability


def _extract_features(engine: Any, baseline: dict[str, Any], layout: dict | None, artifact: dict[str, Any]) -> dict[str, float] | None:
    link_order = [str(link) for link in baseline.get("link_order") or []]
    if len(link_order) != int((artifact.get("runtime") or {}).get("baseline_link_count") or len(link_order)):
        return None

    if hasattr(engine, "active_buffers"):
        buffers = engine.active_buffers(max_age_ms=_LIVE_LINK_TTL_MS)
    else:
        buffers = getattr(engine, "_bufs", {})
    if not buffers:
        return None

    link_index = {link: idx for idx, link in enumerate(link_order)}
    mean = np.asarray(baseline.get("mean_amplitude") or [], dtype=np.float32)
    modes = np.asarray(baseline.get("environmental_modes") or [], dtype=np.float32)
    if mean.ndim != 2:
        return None

    positions = _node_positions(layout or baseline.get("layout_snapshot") or {})
    midpoints = _link_midpoints(link_order, positions)
    energies = np.zeros(len(link_order), dtype=np.float32)
    active_indices: list[int] = []

    for key, buf in buffers.items():
        if not buf:
            continue
        try:
            tx, rx = int(key[0]), int(key[1])
        except (TypeError, ValueError, IndexError):
            continue
        link_id = f"tx{tx:02d}-rx{rx:02d}"
        idx = link_index.get(link_id)
        if idx is None or idx >= len(mean):
            continue
        avg_amp = np.mean(np.asarray(list(buf), dtype=np.float32), axis=0)
        if avg_amp.shape[0] != mean.shape[1]:
            continue
        residual = avg_amp - mean[idx]
        body = _remove_env(residual, modes)
        energies[idx] = float(np.sum(body ** 2))
        active_indices.append(idx)

    min_active_links = int(artifact.get("min_active_links") or 2)
    if len(active_indices) < min_active_links:
        return None

    active = energies[active_indices].astype(float)
    total = float(active.sum())
    if not math.isfinite(total):
        return None
    nonzero_total = total if total > 1e-9 else 1e-9
    top = np.sort(active)[::-1]

    frame_count_seen = 0
    if hasattr(engine, "frames_seen"):
        try:
            frame_count_seen = int(engine.frames_seen())
        except TypeError:
            frame_count_seen = 0
    if frame_count_seen <= 0:
        frame_count_seen = sum(len(buf) for buf in buffers.values())

    out: dict[str, float] = {
        "active_link_count": float(len(active_indices)),
        "fresh_link_ttl_ms": float(_LIVE_LINK_TTL_MS),
        "frame_count_seen": float(frame_count_seen),
        "energy_total": total,
        "residual_low_threshold": float((baseline.get("residual_energy_thresholds") or {}).get("low", 0.0) or 0.0),
        "residual_high_threshold": float((baseline.get("residual_energy_thresholds") or {}).get("high", 0.0) or 0.0),
        "energy_mean": float(np.mean(active)),
        "energy_std": float(np.std(active)),
        "energy_p50": float(np.percentile(active, 50)),
        "energy_p75": float(np.percentile(active, 75)),
        "energy_p90": float(np.percentile(active, 90)),
        "energy_p95": float(np.percentile(active, 95)),
        "energy_p99": float(np.percentile(active, 99)),
        "energy_top1_ratio": float(top[0] / nonzero_total) if len(top) else 0.0,
        "energy_top3_ratio": float(top[:3].sum() / nonzero_total) if len(top) else 0.0,
        "rssi_mean": 0.0,
        "rssi_std": 0.0,
        "csi_len_64_ratio": 0.0,
        "csi_len_128_ratio": 0.0,
    }
    for rank in range(8):
        out[f"energy_top{rank + 1}"] = float(top[rank]) if rank < len(top) else 0.0

    max_idx = active_indices[int(np.argmax(active))]
    weighted_x = 0.0
    weighted_y = 0.0
    for idx in active_indices:
        weight = float(energies[idx])
        weighted_x += weight * midpoints[idx][0]
        weighted_y += weight * midpoints[idx][1]
    out["weighted_x"] = float(weighted_x / nonzero_total)
    out["weighted_y"] = float(weighted_y / nonzero_total)
    out["top_link_x"] = float(midpoints[max_idx][0])
    out["top_link_y"] = float(midpoints[max_idx][1])

    for idx, value in enumerate(energies):
        out[f"link_energy_{idx:02d}"] = float(value)
        out[f"link_present_{idx:02d}"] = 1.0 if idx in active_indices else 0.0
    return out


def _remove_env(residual: np.ndarray, modes: np.ndarray) -> np.ndarray:
    if modes.size == 0:
        return residual
    proj = np.zeros_like(residual)
    for mode in modes:
        denom = float(np.dot(mode, mode))
        if denom > 0:
            proj += (float(np.dot(mode, residual)) / denom) * mode
    return residual - proj


def _node_positions(layout: dict[str, Any]) -> dict[int, tuple[float, float]]:
    out: dict[int, tuple[float, float]] = {}
    for node in layout.get("esp_nodes") or []:
        try:
            out[int(node["esp_num"])] = (float(node["x"]), float(node["y"]))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _link_midpoints(link_order: list[str], positions: dict[int, tuple[float, float]]) -> list[tuple[float, float]]:
    midpoints: list[tuple[float, float]] = []
    for link_id in link_order:
        try:
            parts = link_id.replace("tx", "").replace("rx", "").split("-")
            tx = int(parts[0])
            rx = int(parts[1])
        except (ValueError, IndexError):
            midpoints.append((0.5, 0.5))
            continue
        a = positions.get(tx, (0.5, 0.5))
        b = positions.get(rx, (0.5, 0.5))
        midpoints.append(((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0))
    return midpoints


def _result(
    person_count: int,
    status: str,
    location_zone: list[dict[str, float]],
    *,
    source: str,
    reason: str | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "person_count": int(person_count),
        "status": status,
        "location_zone": location_zone,
        "source": source,
    }
    if reason:
        result["reason"] = reason
    return result
