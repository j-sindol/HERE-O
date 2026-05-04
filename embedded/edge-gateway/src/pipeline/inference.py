import logging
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

    def push(self, tx: int, rx: int, raw_csi: list[int]):
        iq = np.array(raw_csi, dtype=np.float32)
        amplitude = np.sqrt(iq[0::2] ** 2 + iq[1::2] ** 2)
        if len(amplitude) > 64:
            amplitude = amplitude[:64]  # HT40(256B): use LLTF portion only
        if len(amplitude) == 64:
            amplitude = amplitude[_HT20_ACTIVE]  # 64 → 56 active subcarriers
        self._bufs[(tx, rx)].append(amplitude)

    def detect(self, baseline: dict | None, layout: dict | None) -> dict:
        if not self._bufs or baseline is None:
            return _result(0, "UNKNOWN", [])

        mean_amp  = np.array(baseline["mean_amplitude"])       # [n_links][n_sub]
        env_modes = np.array(baseline["environmental_modes"])  # [n_modes][n_sub]
        node_pos  = _node_positions(layout)

        sorted_links   = sorted(self._bufs)
        link_energies  = {}
        link_midpoints = {}

        for idx, (tx, rx) in enumerate(sorted_links):
            buf = self._bufs[(tx, rx)]
            if not buf or idx >= len(mean_amp):
                continue
            avg_amp   = np.mean(list(buf), axis=0)
            residual  = avg_amp - mean_amp[idx]
            body_pert = _remove_env(residual, env_modes)
            link_energies[(tx, rx)]  = float(np.sum(body_pert ** 2))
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


def _result(person_count: int, status: str, location_zone: list) -> dict:
    return {"person_count": person_count, "status": status, "location_zone": location_zone}
