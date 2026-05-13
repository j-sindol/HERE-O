import json
import logging
import socket
import subprocess
import threading
import time

from core.config import (
    CONTROL_PORT,
    CTRL_BROADCAST,
    DEVICE_SERIAL,
    ROLE_SWITCH_NODE_TIMEOUT_SECS,
    TDM_GUARD_TIME_MS,
    TDM_INTERVAL_MS,
    TDM_PACKET_COUNT,
    TX_FAIL_BLACKLIST_SECS,
    TX_FAIL_BLACKLIST_THRESHOLD,
    TX_HANDOFF_RETRY_LIMIT,
    TX_REBOOT_BUDGET_S,
)
from core.state import State
from nodes.node_registry import NodeRegistry, NodeRole

log = logging.getLogger(__name__)
SET_ROLE_RETRY_COUNT = 3
SET_ROLE_RETRY_DELAY_SECS = 0.15
TIME_SYNC_MIN_INTERVAL_SECS = 3.0


def _ctrl_broadcast() -> str:
    try:
        out = subprocess.check_output(
            ["ip", "-4", "addr", "show", "wlan0"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        for line in out.splitlines():
            parts = line.split()
            if "inet" in parts and "brd" in parts:
                return parts[parts.index("brd") + 1]
    except Exception:
        pass
    return CTRL_BROADCAST


class RoleController:
    def __init__(self, registry: NodeRegistry, state: State) -> None:
        self._registry = registry
        self._state = state
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        self._lock = threading.Lock()
        self._pending_tx_mac: str | None = None
        self._pending_deadline = 0.0
        self._pending_tx_observed = False
        self._pending_expected_rx: set[str] = set()
        self._pending_ready_rx: set[str] = set()
        self._pending_retry_count = 0
        self._pending_packet_count = TDM_PACKET_COUNT
        self._pending_interval_ms = TDM_INTERVAL_MS
        self._pending_guard_ms = TDM_GUARD_TIME_MS
        self._ready_rx_by_tx: dict[str, set[str]] = {}
        self._tx_fail_counts: dict[str, int] = {}
        self._tx_blacklist_until: dict[str, float] = {}
        self._last_time_sync_sent = 0.0

    def _send(self, payload: dict) -> None:
        self._sock.sendto(
            json.dumps(payload).encode(),
            (_ctrl_broadcast(), CONTROL_PORT),
        )

    def _pending_timeout_s(self) -> float:
        burst_s = (
            self._pending_packet_count * self._pending_interval_ms
            + self._pending_guard_ms
        ) / 1000.0
        return max(ROLE_SWITCH_NODE_TIMEOUT_SECS, burst_s + TX_REBOOT_BUDGET_S)

    def _mark_tx_failure_locked(self, tx_mac: str, reason: str) -> None:
        tx_mac = tx_mac.strip().upper()
        next_count = self._tx_fail_counts.get(tx_mac, 0) + 1
        self._tx_fail_counts[tx_mac] = next_count
        if next_count < TX_FAIL_BLACKLIST_THRESHOLD:
            log.warning(
                "tx handoff failure recorded: tx=%s count=%d threshold=%d reason=%s",
                tx_mac,
                next_count,
                TX_FAIL_BLACKLIST_THRESHOLD,
                reason,
            )
            return

        until = time.monotonic() + TX_FAIL_BLACKLIST_SECS
        self._tx_blacklist_until[tx_mac] = until
        self._tx_fail_counts[tx_mac] = 0
        log.warning(
            "tx blacklisted after repeated handoff failures: tx=%s blacklist_s=%ds reason=%s",
            tx_mac,
            TX_FAIL_BLACKLIST_SECS,
            reason,
        )

    def _clear_tx_failure_locked(self, tx_mac: str) -> None:
        tx_mac = tx_mac.strip().upper()
        self._tx_fail_counts.pop(tx_mac, None)
        self._tx_blacklist_until.pop(tx_mac, None)

    def is_tx_blacklisted(self, mac: str) -> bool:
        mac = mac.strip().upper()
        if not mac:
            return False
        with self._lock:
            until = self._tx_blacklist_until.get(mac)
            if until is None:
                return False
            if until <= time.monotonic():
                self._tx_blacklist_until.pop(mac, None)
                return False
            return True

    def filter_tx_candidates(self, nodes):
        allowed = []
        blacklisted = []
        for node in nodes:
            if self.is_tx_blacklisted(node.mac):
                blacklisted.append(node)
            else:
                allowed.append(node)
        return allowed or nodes, blacklisted

    def sync_time(self, *, force: bool = False, reason: str = "manual") -> bool:
        now = time.monotonic()
        with self._lock:
            if (
                not force
                and now - self._last_time_sync_sent < TIME_SYNC_MIN_INTERVAL_SECS
            ):
                return False
            self._last_time_sync_sent = now

        server_time_ms = int(time.time() * 1000)
        try:
            self._send(
                {
                    "cmd": "TIMESYNC",
                    "server_time_ms": server_time_ms,
                    "device_serial": DEVICE_SERIAL,
                }
            )
            log.info(
                "TIMESYNC broadcast sent: reason=%s server_time_ms=%d",
                reason,
                server_time_ms,
            )
            return True
        except OSError as exc:
            log.error("TIMESYNC broadcast failed: %s", exc)
            return False

    def timesync(self) -> None:
        self.sync_time(force=False, reason="manual")

    def stop_all(self) -> None:
        with self._lock:
            self._clear_pending_switch_locked()
        try:
            self._send({"cmd": "STOP", "device_serial": DEVICE_SERIAL})
            log.info("STOP broadcast sent")
        except OSError as exc:
            log.error("STOP broadcast failed: %s", exc)

    def set_scan_active(self, enabled: bool) -> None:
        try:
            self._send(
                {
                    "cmd": "SET_SCAN_ACTIVE",
                    "device_serial": DEVICE_SERIAL,
                    "active": bool(enabled),
                }
            )
            log.info("SET_SCAN_ACTIVE broadcast sent: active=%s", bool(enabled))
        except OSError as exc:
            log.error("SET_SCAN_ACTIVE broadcast failed: %s", exc)

    def set_role(self, mac: str, role: NodeRole, persistent: bool = False) -> None:
        mac = mac.strip().upper()
        payload = {
            "cmd": "SET_ROLE",
            "device_serial": DEVICE_SERIAL,
            "target_mac": mac,
            "role": role.value,
            "persist": bool(persistent),
            "scan_active": bool(self._state.is_scanning),
        }
        try:
            for attempt in range(SET_ROLE_RETRY_COUNT):
                self._send(payload)
                if attempt < SET_ROLE_RETRY_COUNT - 1:
                    time.sleep(SET_ROLE_RETRY_DELAY_SECS)
            log.info(
                "SET_ROLE: mac=%s role=%s persist=%s retries=%d",
                mac,
                role.value,
                bool(persistent),
                SET_ROLE_RETRY_COUNT,
            )
        except OSError as exc:
            log.error("SET_ROLE broadcast failed: %s", exc)

    def switch_role(
        self,
        tx_mac: str,
        rx_macs: list[str],
        packet_count: int = TDM_PACKET_COUNT,
        interval_ms: int = TDM_INTERVAL_MS,
        guard_ms: int = TDM_GUARD_TIME_MS,
    ) -> None:
        tx_mac = tx_mac.strip().upper()
        normalized_rx = [mac.strip().upper() for mac in rx_macs if mac.strip()]
        payload = {
            "cmd": "SWITCH_ROLE",
            "device_serial": DEVICE_SERIAL,
            "current_tx_mac": tx_mac,
            "current_rx_macs": normalized_rx,
            "packet_count": int(packet_count),
            "interval_ms": int(interval_ms),
            "guard_time_ms": int(guard_ms),
            "scan_active": bool(self._state.is_scanning),
            "server_time_ms": int(time.time() * 1000),
        }
        with self._lock:
            self._pending_tx_mac = tx_mac
            self._pending_packet_count = int(packet_count)
            self._pending_interval_ms = int(interval_ms)
            self._pending_guard_ms = int(guard_ms)
            self._pending_deadline = time.monotonic() + self._pending_timeout_s()
            self._pending_tx_observed = False
            self._pending_expected_rx = set(normalized_rx)
            self._pending_ready_rx = set()
            self._pending_retry_count = 0
            self._ready_rx_by_tx[tx_mac] = set()
        self._send(payload)
        log.info(
            "SWITCH_ROLE: tx=%s rx=%s pkts=%d ivl=%dms guard=%dms",
            tx_mac,
            normalized_rx,
            packet_count,
            interval_ms,
            guard_ms,
        )

    def _retry_pending_switch_locked(self, reason: str) -> bool:
        if self._pending_tx_mac is None:
            return False
        if self._pending_retry_count >= TX_HANDOFF_RETRY_LIMIT:
            return False

        tx_mac = self._pending_tx_mac
        rx_macs = list(self._pending_expected_rx)
        self._pending_retry_count += 1
        self._pending_deadline = time.monotonic() + self._pending_timeout_s()
        self._pending_tx_observed = False
        self._pending_ready_rx = set()
        self._ready_rx_by_tx[tx_mac] = set()

        self.sync_time(force=True, reason=f"handoff-retry:{reason}")
        self._send(
            {
                "cmd": "SWITCH_ROLE",
                "device_serial": DEVICE_SERIAL,
                "current_tx_mac": tx_mac,
                "current_rx_macs": rx_macs,
                "packet_count": self._pending_packet_count,
                "interval_ms": self._pending_interval_ms,
                "guard_time_ms": self._pending_guard_ms,
                "scan_active": bool(self._state.is_scanning),
                "server_time_ms": int(time.time() * 1000),
            }
        )
        log.warning(
            "retrying pending tx handoff: tx=%s retry=%d/%d reason=%s",
            tx_mac,
            self._pending_retry_count,
            TX_HANDOFF_RETRY_LIMIT,
            reason,
        )
        return True

    def observe_role(self, mac: str, role: NodeRole) -> None:
        mac = mac.strip().upper()
        with self._lock:
            if role == NodeRole.TX and self._pending_tx_mac == mac:
                self._pending_tx_observed = True
                self._clear_tx_failure_locked(mac)
            if role == NodeRole.TX:
                self._state.observe_baseline_tx(mac)
            self._maybe_finish_pending_switch_locked()

    def observe_ready(self, mac: str, tx_mac: str) -> None:
        mac = mac.strip().upper()
        tx_mac = tx_mac.strip().upper()
        if not mac or not tx_mac:
            return
        with self._lock:
            ready = self._ready_rx_by_tx.setdefault(tx_mac, set())
            ready.add(mac)
            if self._pending_tx_mac == tx_mac and mac in self._pending_expected_rx:
                self._pending_ready_rx.add(mac)
            self._maybe_finish_pending_switch_locked()

    def ready_rx_macs(self, tx_mac: str) -> set[str]:
        tx_mac = tx_mac.strip().upper()
        with self._lock:
            return set(self._ready_rx_by_tx.get(tx_mac, set()))

    def reconcile_alive_nodes(self, alive_macs: set[str]) -> None:
        normalized_alive = {mac.strip().upper() for mac in alive_macs if mac.strip()}
        with self._lock:
            expired = [
                mac for mac, until in self._tx_blacklist_until.items()
                if until <= time.monotonic()
            ]
            for mac in expired:
                self._tx_blacklist_until.pop(mac, None)

            for tx_mac in list(self._ready_rx_by_tx):
                if tx_mac not in normalized_alive:
                    self._ready_rx_by_tx.pop(tx_mac, None)
                    continue
                self._ready_rx_by_tx[tx_mac].intersection_update(normalized_alive)

            if self._pending_tx_mac and self._pending_tx_mac not in normalized_alive:
                log.warning(
                    "pending switch cleared: target tx dropped tx=%s alive=%s",
                    self._pending_tx_mac,
                    sorted(normalized_alive),
                )
                self._mark_tx_failure_locked(self._pending_tx_mac, "target_tx_dropped")
                self._clear_pending_switch_locked()
                return

            self._pending_expected_rx.intersection_update(normalized_alive)
            self._pending_ready_rx.intersection_update(normalized_alive)
            self._maybe_finish_pending_switch_locked()

    def is_switch_in_progress(self) -> bool:
        with self._lock:
            return self._switch_in_progress_locked()

    def _switch_in_progress_locked(self) -> bool:
        if self._pending_tx_mac is None:
            return False
        if time.monotonic() <= self._pending_deadline:
            return True

        missing_ready = sorted(self._pending_expected_rx - self._pending_ready_rx)
        if not self._pending_tx_observed:
            if self._retry_pending_switch_locked("tx_not_observed"):
                return True
            log.warning(
                "rotate_tx: AP handoff timeout for tx=%s missing_ready=%s",
                self._pending_tx_mac,
                missing_ready,
            )
            self._mark_tx_failure_locked(self._pending_tx_mac, "tx_not_observed")
            self._clear_pending_switch_locked()
            return False

        log.warning(
            "rotate_tx: RX ready timeout for tx=%s missing_ready=%s",
            self._pending_tx_mac,
            missing_ready,
        )
        self._mark_tx_failure_locked(self._pending_tx_mac, "rx_not_ready")
        self._clear_pending_switch_locked()
        return False

    def rotate_tx(self) -> None:
        nodes = self._registry.alive_nodes(ROLE_SWITCH_NODE_TIMEOUT_SECS)
        nodes = [node for node in nodes if node.esp_num is not None]
        if len(nodes) < 2:
            return

        with self._lock:
            if self._switch_in_progress_locked():
                missing_ready = sorted(self._pending_expected_rx - self._pending_ready_rx)
                log.info(
                    "rotate_tx: waiting for handoff/ready tx=%s tx_observed=%s missing_ready=%s",
                    self._pending_tx_mac,
                    self._pending_tx_observed,
                    missing_ready,
                )
                return

        nodes = sorted(nodes, key=lambda node: (node.esp_num or 0, node.mac))
        candidates, blacklisted = self.filter_tx_candidates(nodes)
        current_tx = next((node for node in candidates if node.role == NodeRole.TX), None)
        if current_tx is None and blacklisted:
            current_tx = next((node for node in blacklisted if node.role == NodeRole.TX), None)
        if current_tx is None:
            current_tx = candidates[0]

        if len(candidates) < 2:
            log.warning(
                "rotate_tx skipped: no alternate tx candidates available after blacklist current_tx=%s blacklisted=%s",
                current_tx.mac if current_tx else "none",
                [node.mac for node in blacklisted],
            )
            return

        try:
            current_idx = next(
                idx for idx, node in enumerate(candidates) if node.mac == current_tx.mac
            )
        except StopIteration:
            current_idx = -1

        next_tx = candidates[(current_idx + 1) % len(candidates)]
        if next_tx.mac == current_tx.mac and len(candidates) > 1:
            next_tx = candidates[(current_idx + 2) % len(candidates)]

        rx_macs = [node.mac for node in nodes if node.mac != next_tx.mac]
        self.switch_role(next_tx.mac, rx_macs)

    def _maybe_finish_pending_switch_locked(self) -> None:
        if self._pending_tx_mac is None:
            return
        if not self._pending_tx_observed:
            return
        if self._pending_ready_rx != self._pending_expected_rx:
            return

        log.info(
            "SWITCH_ROLE complete: tx=%s ready_rx=%s",
            self._pending_tx_mac,
            sorted(self._pending_ready_rx),
        )
        self._clear_tx_failure_locked(self._pending_tx_mac)
        self._clear_pending_switch_locked()

    def _clear_pending_switch_locked(self) -> None:
        self._pending_tx_mac = None
        self._pending_deadline = 0.0
        self._pending_tx_observed = False
        self._pending_expected_rx = set()
        self._pending_ready_rx = set()
        self._pending_retry_count = 0
        self._pending_packet_count = TDM_PACKET_COUNT
        self._pending_interval_ms = TDM_INTERVAL_MS
        self._pending_guard_ms = TDM_GUARD_TIME_MS
