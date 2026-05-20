import logging
import time
from collections import defaultdict, deque

import numpy as np

log = logging.getLogger(__name__)

_BUFFER     = 10    # 링크당 평균할 최근 프레임 수
_HIGH_THRESH = 50.0  # 배포 후 실험으로 튜닝
_LOW_THRESH  = 10.0  # 배포 후 실험으로 튜닝

# HT20 802.11n: 64 subcarriers total, 56 active (exclude 4 lower guards, DC, 3 upper guards)
_HT20_NULL = {0, 1, 2, 3, 32, 61, 62, 63}
_HT20_ACTIVE = np.array([i for i in range(64) if i not in _HT20_NULL])


class InferenceEngine:
    """
    에너지 기반 재실 감지 stub.
    알고리즘 확정 시 detect() 내부만 교체하면 됨.

    링크 순서 규칙: sorted((tx_node_id, rx_node_id)) — GPU 서버와 반드시 동일해야 함.
    """

    def __init__(self):
        self._bufs: dict[tuple[int, int], deque] = defaultdict(
            lambda: deque(maxlen=_BUFFER)
        )
        self._last_seen_ms: dict[tuple[int, int], int] = {}
        self._frames_seen = 0

    def reset(self) -> None:
        self._bufs.clear()
        self._last_seen_ms.clear()
        self._frames_seen = 0

    def frames_seen(self) -> int:
        return self._frames_seen

    def push(self, tx: int, rx: int, raw_csi: list[int], timestamp_ms: int | None = None):
        iq = np.array(raw_csi, dtype=np.float32)
        amplitude = np.sqrt(iq[0::2] ** 2 + iq[1::2] ** 2)
        if len(amplitude) > 64:
            amplitude = amplitude[:64]  # HT40(256B): use LLTF portion only
        if len(amplitude) == 64:
            amplitude = amplitude[_HT20_ACTIVE]  # 64 → 56 active subcarriers
        key = (tx, rx)
        self._bufs[key].append(amplitude)
        self._last_seen_ms[key] = int(timestamp_ms or time.time() * 1000)
        self._frames_seen += 1

    def active_buffers(self, max_age_ms: int | None = None) -> dict[tuple[int, int], deque]:
        if max_age_ms is None or max_age_ms <= 0:
            return {key: buf for key, buf in self._bufs.items() if buf}
        now_ms = int(time.time() * 1000)
        return {
            key: buf
            for key, buf in self._bufs.items()
            if buf and now_ms - self._last_seen_ms.get(key, 0) <= max_age_ms
        }

    def detect(self, baseline: dict | None, layout: dict | None) -> dict:
        if not self._bufs or baseline is None:
            return _result(0, "UNKNOWN", [])

        mean_amp  = np.array(baseline["mean_amplitude"])       # [n_links][n_sub]
        env_modes = np.array(baseline["environmental_modes"])  # [n_modes][n_sub]
        node_pos  = _node_positions(layout)
        baseline_by_link = {
            str(link): mean_amp[idx]
            for idx, link in enumerate(baseline.get("link_order") or [])
            if idx < len(mean_amp)
        }

        sorted_links   = sorted(self.active_buffers())
        link_energies  = {}
        link_midpoints = {}

        for idx, (tx, rx) in enumerate(sorted_links):
            buf = self._bufs[(tx, rx)]
            if not buf:
                continue
            baseline_mean = baseline_by_link.get(f"tx{tx:02d}-rx{rx:02d}")
            if baseline_mean is None:
                if idx >= len(mean_amp):
                    continue
                baseline_mean = mean_amp[idx]
            avg_amp   = np.mean(list(buf), axis=0)
            if len(avg_amp) != len(baseline_mean):
                continue
            residual  = avg_amp - baseline_mean
            body_pert = _remove_env(residual, env_modes)
            link_energies[(tx, rx)]  = float(np.sum(body_pert ** 2))
            link_midpoints[(tx, rx)] = _midpoint(
                node_pos.get(tx, (0.0, 0.0)),
                node_pos.get(rx, (0.0, 0.0)),
            )

        if not link_energies:
            return _result(0, "UNKNOWN", [])

        total = sum(link_energies.values())
        low_thresh, high_thresh = _thresholds(baseline)

        if total >= high_thresh:
            status, count = "STABLE", 1
        elif total >= low_thresh:
            status, count = "WEAK", 1
        else:
            return _result(0, "NONE", [])

        x = sum(link_energies[k] * link_midpoints[k][0] for k in link_energies) / total
        y = sum(link_energies[k] * link_midpoints[k][1] for k in link_energies) / total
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
    return {n["esp_num"]: (n["x"], n["y"]) for n in layout.get("esp_nodes", [])}


def _midpoint(a: tuple, b: tuple) -> tuple:
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def _thresholds(baseline: dict) -> tuple[float, float]:
    spec = baseline.get("residual_energy_thresholds") or {}
    try:
        low = float(spec.get("low", _LOW_THRESH))
    except (TypeError, ValueError):
        low = _LOW_THRESH
    try:
        high = float(spec.get("high", _HIGH_THRESH))
    except (TypeError, ValueError):
        high = _HIGH_THRESH
    if high < low:
        high = low
    return low, high


def _result(person_count: int, status: str, location_zone: list) -> dict:
    return {"person_count": person_count, "status": status, "location_zone": location_zone}
