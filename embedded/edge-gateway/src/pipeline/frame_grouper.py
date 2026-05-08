import logging
import threading
import time

from core.config import FRAME_GROUPER_WARMUP_MS, TDM_GUARD_TIME_MS, TDM_INTERVAL_MS, TDM_PACKET_COUNT
from nodes.node_registry import NodeRegistry
from nodes.node_tracker import NodeTracker

log = logging.getLogger(__name__)

# spec §12: timeout_ms = guard_time_ms + (packet_count * interval_ms) + 500
_TIMEOUT_MS = TDM_GUARD_TIME_MS + (TDM_PACKET_COUNT * TDM_INTERVAL_MS) + 500
_TIMEOUT_S = _TIMEOUT_MS / 1000.0
_WARMUP_S = FRAME_GROUPER_WARMUP_MS / 1000.0


class _FrameSet:
    """Accumulates RX contributions for one (tx_mac, sequence) key."""

    def __init__(self, tx_mac: str, sequence: int) -> None:
        self.tx_mac = tx_mac
        self.sequence = sequence
        self.rx_macs: set[str] = set()
        self.expected_rx_macs: set[str] = set()
        self.created_at = time.monotonic()

    def add(self, rx_mac: str) -> None:
        self.rx_macs.add(rx_mac)

    def is_expired(self) -> bool:
        return time.monotonic() - self.created_at > _TIMEOUT_S


class FrameGrouper:
    """Groups CSI frames by (current_tx_mac, sequence).

    A frame set is complete when every expected RX node has contributed.
    Expired sets are dropped with a diagnostic log.
    """

    def __init__(self, registry: NodeRegistry, node_tracker: NodeTracker, ready_rx_provider=None, on_complete=None) -> None:
        self._registry = registry
        self._node_tracker = node_tracker
        self._ready_rx_provider = ready_rx_provider
        self._on_complete = on_complete
        self._lock = threading.Lock()
        self._sets: dict[tuple[str, int], _FrameSet] = {}
        self._current_tx_mac: str | None = None
        self._warmup_until = 0.0

    def push(self, tx_mac: str, rx_mac: str, sequence: int) -> None:
        key = (tx_mac, sequence)
        with self._lock:
            self._expire_stale()
            self._update_tx_window(tx_mac)

            if self._is_warming_up():
                return

            if key not in self._sets:
                self._sets[key] = _FrameSet(tx_mac, sequence)

            frame_set = self._sets[key]
            frame_set.add(rx_mac)

            expected_rx = self._expected_rx_macs(tx_mac)
            frame_set.expected_rx_macs = set(expected_rx)
            if not expected_rx:
                return

            if frame_set.rx_macs >= expected_rx:
                del self._sets[key]
                log.info(
                    "frame set complete: tx=%s seq=%d rx_count=%d expected_rx=%s",
                    tx_mac,
                    sequence,
                    len(frame_set.rx_macs),
                    sorted(expected_rx),
                )
                if self._on_complete:
                    self._on_complete(frame_set)

    def _alive_rx_macs(self, tx_mac: str) -> set[str]:
        return {
            node.mac
            for node in self._registry.alive_nodes()
            if node.mac != tx_mac and node.esp_num is not None
        }

    def _active_csi_rx_macs(self, tx_mac: str) -> set[str]:
        active_rx_macs: set[str] = set()
        for esp_num in self._node_tracker.alive_nodes():
            mac = self._registry.resolve_mac(esp_num)
            if mac is not None and mac != tx_mac:
                active_rx_macs.add(mac)
        return active_rx_macs

    def _expected_rx_macs(self, tx_mac: str) -> set[str]:
        """Prefer CSI-active RX nodes over stale READY state, then fall back to HELLO-alive nodes."""
        alive_rx = self._alive_rx_macs(tx_mac)
        ready_rx = set(self._ready_rx_provider(tx_mac)) if self._ready_rx_provider else set()
        active_csi_rx = self._active_csi_rx_macs(tx_mac)
        if active_csi_rx:
            active_alive_rx = alive_rx & active_csi_rx
            if active_alive_rx:
                return active_alive_rx
        if ready_rx:
            return alive_rx & ready_rx
        return alive_rx

    def _update_tx_window(self, tx_mac: str) -> None:
        now = time.monotonic()
        if tx_mac == self._current_tx_mac:
            return

        dropped_count = len(self._sets)
        self._sets.clear()
        self._current_tx_mac = tx_mac
        self._warmup_until = now + _WARMUP_S
        log.info(
            "frame grouper tx changed: tx=%s warmup_ms=%d dropped_pending_sets=%d",
            tx_mac,
            FRAME_GROUPER_WARMUP_MS,
            dropped_count,
        )

    def _is_warming_up(self) -> bool:
        return time.monotonic() < self._warmup_until

    def _expire_stale(self) -> None:
        expired = [key for key, fs in self._sets.items() if fs.is_expired()]
        for key in expired:
            fs = self._sets.pop(key)
            missing_rx = sorted(fs.expected_rx_macs - fs.rx_macs)
            log.warning(
                "frame set timeout: tx=%s seq=%d expected_rx=%s arrived_rx=%s missing_rx=%s",
                fs.tx_mac,
                fs.sequence,
                sorted(fs.expected_rx_macs),
                fs.rx_macs,
                missing_rx,
            )
