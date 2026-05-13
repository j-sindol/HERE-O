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
    TX_REBOOT_BUDGET_S,
)
from core.state import State
from nodes.node_registry import NodeRegistry, NodeRole

logger = logging.getLogger(__name__)
SET_ROLE_RETRY_COUNT = 3
SET_ROLE_RETRY_DELAY_SECS = 0.15
TIME_SYNC_MIN_INTERVAL_SECS = 3.0


def _ctrl_broadcast() -> str:
    try:
        out = subprocess.check_output(
            ["ip", "-4", "addr", "show", "wlan0"],
            text=True, stderr=subprocess.DEVNULL,
        )
        for line in out.splitlines():
            parts = line.split()
            if "inet" in parts and "brd" in parts:
                return parts[parts.index("brd") + 1]
    except Exception:
        pass
    return CTRL_BROADCAST


class RoleController:
    """Broadcast SWITCH_ROLE and STOP commands to ESP nodes."""

    def __init__(self, registry: NodeRegistry, state: State) -> None:
        self._registry = registry
        self._state = state
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        self._lock = threading.Lock()
        self._pending_tx_mac: str | None = None
        self._pending_deadline: float = 0.0
        self._pending_tx_observed = False
        self._pending_expected_rx: set[str] = set()
        self._pending_ready_rx: set[str] = set()
        self._ready_rx_by_tx: dict[str, set[str]] = {}
        self._last_time_sync_sent = 0.0

    def sync_time(self, *, force: bool = False, reason: str = "manual") -> bool:
        now = time.monotonic()
        with self._lock:
            if not force and now - self._last_time_sync_sent < TIME_SYNC_MIN_INTERVAL_SECS:
                return False
            self._last_time_sync_sent = now

        server_time_ms = int(time.time() * 1000)
        payload = json.dumps(
            {
                "cmd": "TIMESYNC",
                "server_time_ms": server_time_ms,
                "device_serial": DEVICE_SERIAL,
            }
        ).encode()
        try:
            self._sock.sendto(payload, (_ctrl_broadcast(), CONTROL_PORT))
            logger.info(
                "TIMESYNC broadcast sent: reason=%s server_time_ms=%d",
                reason,
                server_time_ms,
            )
            return True
        except OSError as exc:
            logger.error("TIMESYNC broadcast failed: %s", exc)
            return False

    def switch_role(
        self,
        tx_mac: str,
        rx_macs: list[str],
        packet_count: int = TDM_PACKET_COUNT,
        interval_ms: int = TDM_INTERVAL_MS,
        guard_time_ms: int = TDM_GUARD_TIME_MS,
    ) -> None:
        tx_mac = tx_mac.strip().upper()
        rx_macs = [mac.strip().upper() for mac in rx_macs]
        payload = json.dumps(
            {
                "cmd": "SWITCH_ROLE",
                "current_tx_mac": tx_mac,
                "current_rx_macs": rx_macs,
                "packet_count": packet_count,
                "interval_ms": interval_ms,
                "guard_time_ms": guard_time_ms,
                "server_time_ms": int(time.time() * 1000),
                "scan_active": self._state.is_scanning,
                "device_serial": DEVICE_SERIAL,
            }
        ).encode()
        try:
            self._sock.sendto(payload, (_ctrl_broadcast(), CONTROL_PORT))
            logger.info(
                "SWITCH_ROLE: tx=%s rx=%s pkts=%d ivl=%dms guard=%dms",
                tx_mac,
                rx_macs,
                packet_count,
                interval_ms,
                guard_time_ms,
            )
            with self._lock:
                self._pending_tx_mac = tx_mac
                self._pending_deadline = time.monotonic() + TX_REBOOT_BUDGET_S
                self._pending_tx_observed = False
                self._pending_expected_rx = set(rx_macs)
                self._pending_ready_rx = set()
                self._ready_rx_by_tx[tx_mac] = set()
        except OSError as exc:
            logger.error("SWITCH_ROLE broadcast failed: %s", exc)

    def stop_all(self) -> None:
        payload = json.dumps({"cmd": "STOP", "device_serial": DEVICE_SERIAL}).encode()
        try:
            self._sock.sendto(payload, (_ctrl_broadcast(), CONTROL_PORT))
            logger.info("STOP broadcast sent")
        except OSError as exc:
            logger.error("STOP broadcast failed: %s", exc)

    def set_scan_active(self, active: bool) -> None:
        payload = json.dumps(
            {
                "cmd": "SET_SCAN_ACTIVE",
                "active": active,
                "device_serial": DEVICE_SERIAL,
            }
        ).encode()
        try:
            self._sock.sendto(payload, (_ctrl_broadcast(), CONTROL_PORT))
            logger.info("SET_SCAN_ACTIVE broadcast sent: active=%s", active)
        except OSError as exc:
            logger.error("SET_SCAN_ACTIVE broadcast failed: %s", exc)

    def set_role(self, target_mac: str, role: NodeRole, persistent: bool = True) -> None:
        target_mac = target_mac.strip().upper()
        payload = json.dumps(
            {
                "cmd": "SET_ROLE",
                "target_mac": target_mac,
                "role": role.value,
                "persist": persistent,
                "scan_active": self._state.is_scanning,
                "device_serial": DEVICE_SERIAL,
            }
        ).encode()
        try:
            for attempt in range(SET_ROLE_RETRY_COUNT):
                self._sock.sendto(payload, (_ctrl_broadcast(), CONTROL_PORT))
                if attempt < SET_ROLE_RETRY_COUNT - 1:
                    time.sleep(SET_ROLE_RETRY_DELAY_SECS)
            logger.info(
                "SET_ROLE: mac=%s role=%s persist=%s retries=%d",
                target_mac,
                role.value,
                persistent,
                SET_ROLE_RETRY_COUNT,
            )
        except OSError as exc:
            logger.error("SET_ROLE broadcast failed: %s", exc)

    def observe_role(self, mac: str, role: NodeRole) -> None:
        mac = mac.strip().upper()
        with self._lock:
            if role == NodeRole.TX and self._pending_tx_mac == mac:
                logger.info("handoff observed via HELLO: tx=%s", mac)
                self._pending_tx_observed = True
                self._state.observe_baseline_tx(mac)
                self._maybe_finish_pending_switch_locked()

    def observe_ready(self, rx_mac: str, tx_mac: str) -> None:
        rx_mac = rx_mac.strip().upper()
        tx_mac = tx_mac.strip().upper()
        with self._lock:
            ready = self._ready_rx_by_tx.setdefault(tx_mac, set())
            if rx_mac not in ready:
                ready.add(rx_mac)
                logger.info("RX ready observed: tx=%s rx=%s", tx_mac, rx_mac)

            if self._pending_tx_mac != tx_mac:
                return

            self._pending_ready_rx.add(rx_mac)
            self._maybe_finish_pending_switch_locked()

    def ready_rx_macs(self, tx_mac: str) -> set[str]:
        tx_mac = tx_mac.strip().upper()
        with self._lock:
            return set(self._ready_rx_by_tx.get(tx_mac, set()))

    def reconcile_alive_nodes(self, alive_macs: set[str]) -> bool:
        alive_macs = {mac.strip().upper() for mac in alive_macs}
        with self._lock:
            if not self._pending_tx_mac:
                return False

            if self._pending_tx_mac not in alive_macs:
                logger.warning(
                    "pending switch cleared: target tx dropped tx=%s alive=%s",
                    self._pending_tx_mac,
                    sorted(alive_macs),
                )
                self._clear_pending_switch_locked()
                return True

            dropped_rx = sorted(self._pending_expected_rx - alive_macs)
            if not dropped_rx:
                return False

            self._pending_expected_rx &= alive_macs
            self._pending_ready_rx &= alive_macs
            logger.warning(
                "pending switch pruned dropped rx: tx=%s dropped_rx=%s remaining_expected_rx=%s",
                self._pending_tx_mac,
                dropped_rx,
                sorted(self._pending_expected_rx),
            )
            self._maybe_finish_pending_switch_locked()
            return True

    def is_switch_in_progress(self) -> bool:
        return self._switch_in_progress()

    def _switch_in_progress(self) -> bool:
        with self._lock:
            pending_tx_mac = self._pending_tx_mac
            pending_deadline = self._pending_deadline

        if not pending_tx_mac:
            return False

        if time.monotonic() <= pending_deadline:
            with self._lock:
                missing_ready = sorted(self._pending_expected_rx - self._pending_ready_rx)
                tx_observed = self._pending_tx_observed
            logger.info(
                "rotate_tx: waiting for handoff/ready tx=%s tx_observed=%s missing_ready=%s",
                pending_tx_mac,
                tx_observed,
                missing_ready,
            )
            return True

        with self._lock:
            missing_ready = sorted(self._pending_expected_rx - self._pending_ready_rx)
        logger.warning("rotate_tx: AP handoff timeout for tx=%s missing_ready=%s", pending_tx_mac, missing_ready)
        with self._lock:
            if self._pending_tx_mac == pending_tx_mac:
                self._clear_pending_switch_locked()
        return False

    def rotate_tx(self) -> str | None:
        if self._switch_in_progress():
            return None

        alive_nodes = [
            node
            for node in self._registry.alive_nodes(ROLE_SWITCH_NODE_TIMEOUT_SECS)
            if node.esp_num is not None
        ]
        if not alive_nodes:
            logger.warning("rotate_tx: no alive paired nodes")
            return None

        if len(alive_nodes) < 2:
            logger.debug("rotate_tx: only 1 paired node, skipping rotation")
            return None

        # esp_num 순서로 정렬, None은 뒤로
        sorted_nodes = sorted(
            alive_nodes,
            key=lambda n: (n.esp_num is None, n.esp_num or 0, n.mac),
        )

        old_tx = self._registry.get_tx()
        if old_tx is None:
            new_tx = sorted_nodes[0]
        else:
            # 현재 TX의 다음 인덱스 → round-robin
            indices = [i for i, n in enumerate(sorted_nodes) if n.mac == old_tx.mac]
            cur_idx = indices[0] if indices else -1
            new_tx = sorted_nodes[(cur_idx + 1) % len(sorted_nodes)]

        new_rx_macs = [n.mac for n in alive_nodes if n.mac != new_tx.mac]
        self.switch_role(new_tx.mac, new_rx_macs)
        logger.info("TX rotated: %s -> %s", old_tx.mac if old_tx else "none", new_tx.mac)
        return new_tx.mac

    def _maybe_finish_pending_switch_locked(self) -> None:
        if not self._pending_tx_mac:
            return

        if not self._pending_expected_rx.issubset(self._pending_ready_rx):
            return

        logger.info(
            "handoff ready complete: tx=%s ready_rx=%s tx_observed=%s",
            self._pending_tx_mac,
            sorted(self._pending_ready_rx),
            self._pending_tx_observed,
        )
        self._clear_pending_switch_locked()

    def _clear_pending_switch_locked(self) -> None:
        self._pending_tx_mac = None
        self._pending_deadline = 0.0
        self._pending_tx_observed = False
        self._pending_expected_rx = set()
        self._pending_ready_rx = set()
