import logging
import threading
import time
from collections import defaultdict

from core.config import TDM_GUARD_TIME_MS, TDM_INTERVAL_MS, TDM_PACKET_COUNT
from nodes.node_registry import NodeRegistry

log = logging.getLogger(__name__)

# spec §12: timeout_ms = guard_time_ms + (packet_count * interval_ms) + 500
_TIMEOUT_MS = TDM_GUARD_TIME_MS + (TDM_PACKET_COUNT * TDM_INTERVAL_MS) + 500
_TIMEOUT_S = _TIMEOUT_MS / 1000.0


class _FrameSet:
    """Accumulates RX contributions for one (tx_mac, sequence) key."""

    def __init__(self, tx_mac: str, sequence: int) -> None:
        self.tx_mac = tx_mac
        self.sequence = sequence
        self.rx_macs: set[str] = set()
        self.created_at = time.monotonic()

    def add(self, rx_mac: str) -> None:
        self.rx_macs.add(rx_mac)

    def is_expired(self) -> bool:
        return time.monotonic() - self.created_at > _TIMEOUT_S


class FrameGrouper:
    """Groups CSI frames by (current_tx_mac, sequence).

    A frame set is complete when every alive RX node has contributed.
    Expired sets are dropped with a diagnostic log.
    """

    def __init__(self, registry: NodeRegistry, on_complete=None) -> None:
        self._registry = registry
        self._on_complete = on_complete
        self._lock = threading.Lock()
        # key: (tx_mac, sequence) → _FrameSet
        self._sets: dict[tuple[str, int], _FrameSet] = {}

    def push(self, tx_mac: str, rx_mac: str, sequence: int) -> None:
        key = (tx_mac, sequence)
        with self._lock:
            self._expire_stale()

            if key not in self._sets:
                self._sets[key] = _FrameSet(tx_mac, sequence)

            frame_set = self._sets[key]
            frame_set.add(rx_mac)

            alive_rx = self._alive_rx_macs(tx_mac)
            if not alive_rx:
                return

            if frame_set.rx_macs >= alive_rx:
                # Complete: all alive RX nodes have contributed
                del self._sets[key]
                log.info(
                    "frame set complete: tx=%s seq=%d rx_count=%d",
                    tx_mac, sequence, len(frame_set.rx_macs),
                )
                if self._on_complete:
                    self._on_complete(frame_set)

    def _alive_rx_macs(self, tx_mac: str) -> set[str]:
        """Return MAC set of all alive nodes except the current TX."""
        return {
            node.mac
            for node in self._registry.alive_nodes()
            if node.mac != tx_mac and node.esp_num is not None
        }

    def _expire_stale(self) -> None:
        expired = [key for key, fs in self._sets.items() if fs.is_expired()]
        for key in expired:
            fs = self._sets.pop(key)
            log.warning(
                "frame set timeout: tx=%s seq=%d arrived_rx=%s",
                fs.tx_mac, fs.sequence, fs.rx_macs,
            )
