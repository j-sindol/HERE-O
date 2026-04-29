import time

from core.config import NODE_TIMEOUT_SECS


class NodeTracker:
    def __init__(self):
        self._last_seen: dict[int, float] = {}

    def update(self, rx_node_id: int):
        self._last_seen[rx_node_id] = time.monotonic()

    def alive_nodes(self) -> list[int]:
        cutoff = time.monotonic() - NODE_TIMEOUT_SECS
        return sorted(node_id for node_id, ts in self._last_seen.items() if ts >= cutoff)

    def is_alive(self, node_id: int) -> bool:
        ts = self._last_seen.get(node_id)
        return ts is not None and (time.monotonic() - ts) < NODE_TIMEOUT_SECS
