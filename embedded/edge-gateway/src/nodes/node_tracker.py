import logging
import time

from core.config import CSI_RX_ACTIVE_TIMEOUT_SECS

log = logging.getLogger(__name__)


class NodeTracker:
    def __init__(self):
        self._last_seen: dict[int, float] = {}
        self._active_nodes: set[int] = set()

    def update(self, rx_node_id: int):
        if rx_node_id not in self._active_nodes:
            self._active_nodes.add(rx_node_id)
            log.info("rx active: esp_num=%d", rx_node_id)
        self._last_seen[rx_node_id] = time.monotonic()

    def alive_nodes(
        self,
        stale_threshold_s: float = CSI_RX_ACTIVE_TIMEOUT_SECS,
    ) -> list[int]:
        cutoff = time.monotonic() - stale_threshold_s
        alive = {node_id for node_id, ts in self._last_seen.items() if ts >= cutoff}
        expired = sorted(self._active_nodes - alive)
        for node_id in expired:
            self._active_nodes.remove(node_id)
            log.warning(
                "rx inactive(timeout): esp_num=%d timeout_s=%.1f",
                node_id,
                stale_threshold_s,
            )
        return sorted(alive)

    def is_alive(
        self,
        node_id: int,
        stale_threshold_s: float = CSI_RX_ACTIVE_TIMEOUT_SECS,
    ) -> bool:
        ts = self._last_seen.get(node_id)
        return ts is not None and (time.monotonic() - ts) < stale_threshold_s
