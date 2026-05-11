import logging
from collections import defaultdict, deque

import numpy as np

log = logging.getLogger(__name__)

_BUFFER = 10
_HIGH_THRESH = 50.0
_LOW_THRESH = 10.0
_FALLBACK_HIGH_THRESH = 0.3
_FALLBACK_LOW_THRESH = 0.05

# HT20 802.11n: 64 subcarriers total, 56 active (exclude 4 lower guards, DC, 3 upper guards)
_HT20_NULL = {0, 1, 2, 3, 32, 61, 62, 63}
_HT20_ACTIVE = np.array([i for i in range(64) if i not in _HT20_NULL])


class InferenceEngine:
    """Lightweight occupancy/location inference using recent CSI amplitude history."""

    def __init__(self):
        self._bufs: dict[tuple[int, int], deque] = defaultdict(
            lambda: deque(maxlen=_BUFFER)
        )

    def push(self, tx: int, rx: int, raw_csi: list[int]):
        iq = np.array(raw_csi, dtype=np.float32)
        amplitude = np.sqrt(iq[0::2] ** 2 + iq[1::2] ** 2)
        if len(amplitude) > 64:
            amplitude = amplitude[:64]
        if len(amplitude) == 64:
            amplitude = amplitude[_HT20_ACTIVE]
        self._bufs[(tx, rx)].append(amplitude)

    def reset(self) -> None:
        self._bufs.clear()

    def detect(self, baseline: dict | None, layout: dict | None) -> dict:
        if not self._bufs:
            return _result(0, "UNKNOWN", [])

        if baseline is None:
            return self._detect_without_baseline(layout)

        mean_amp = np.array(baseline["mean_amplitude"])
        env_modes = np.array(baseline["environmental_modes"])
        node_pos = _node_positions(layout)

        sorted_links = sorted(self._bufs)
        link_energies = {}
        link_midpoints = {}

        for idx, (tx, rx) in enumerate(sorted_links):
            buf = self._bufs[(tx, rx)]
            if not buf or idx >= len(mean_amp):
                continue
            avg_amp = np.mean(list(buf), axis=0)
            residual = avg_amp - mean_amp[idx]
            body_pert = _remove_env(residual, env_modes)
            link_energies[(tx, rx)] = float(np.sum(body_pert ** 2))
            link_midpoints[(tx, rx)] = _midpoint(
                node_pos.get(tx, (0.0, 0.0)),
                node_pos.get(rx, (0.0, 0.0)),
            )

        if not link_energies:
            return _result(0, "UNKNOWN", [])

        total = sum(link_energies.values())
        if total >= _HIGH_THRESH:
            status, count = "STABLE", 1
        elif total >= _LOW_THRESH:
            status, count = "WEAK", 1
        else:
            return _result(0, "NONE", [])

        x = sum(
            link_energies[k] * link_midpoints[k][0] for k in link_energies
        ) / total
        y = sum(
            link_energies[k] * link_midpoints[k][1] for k in link_energies
        ) / total
        return _result(count, status, [{"x": round(x, 2), "y": round(y, 2)}])

    def _detect_without_baseline(self, layout: dict | None) -> dict:
        node_pos = _node_positions(layout)
        link_energies = {}
        link_midpoints = {}

        for (tx, rx), buf in self._bufs.items():
            if len(buf) < 2:
                continue

            samples = np.stack(list(buf), axis=0)
            temporal_std = np.std(samples, axis=0)
            link_energies[(tx, rx)] = float(np.mean(temporal_std))
            link_midpoints[(tx, rx)] = _midpoint(
                node_pos.get(tx, (0.0, 0.0)),
                node_pos.get(rx, (0.0, 0.0)),
            )

        if not link_energies:
            log.info(
                "fallback detect: no usable links (buffered_links=%d)",
                len(self._bufs),
            )
            return _result(0, "UNKNOWN", [])

        total = sum(link_energies.values())
        best_link, best_score = max(
            link_energies.items(),
            key=lambda item: item[1],
        )
        log.info(
            "fallback detect: usable_links=%d total=%.4f best_link=%s->%s best_score=%.4f thresholds(low=%.2f high=%.2f)",
            len(link_energies),
            total,
            best_link[0],
            best_link[1],
            best_score,
            _FALLBACK_LOW_THRESH,
            _FALLBACK_HIGH_THRESH,
        )
        if total >= _FALLBACK_HIGH_THRESH:
            status, count = "STABLE", 1
        elif total >= _FALLBACK_LOW_THRESH:
            status, count = "WEAK", 1
        else:
            return _result(0, "NONE", [])

        x = sum(
            link_energies[k] * link_midpoints[k][0] for k in link_energies
        ) / total
        y = sum(
            link_energies[k] * link_midpoints[k][1] for k in link_energies
        ) / total
        return _result(count, status, [{"x": round(x, 2), "y": round(y, 2)}])


def _remove_env(residual: np.ndarray, modes: np.ndarray) -> np.ndarray:
    proj = np.zeros_like(residual)
    for m in modes:
        d = np.dot(m, m)
        if d > 0:
            proj += (np.dot(m, residual) / d) * m
    return residual - proj


def _node_positions(layout: dict | None) -> dict[int, tuple[float, float]]:
    if not layout:
        return {}
    return {
        int(node["esp_num"]): (float(node["x"]), float(node["y"]))
        for node in layout.get("esp_nodes", [])
    }


def _midpoint(a: tuple[float, float], b: tuple[float, float]) -> tuple[float, float]:
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def _result(person_count: int, status: str, location_zone: list) -> dict:
    return {
        "person_count": person_count,
        "status": status,
        "location_zone": location_zone,
    }
