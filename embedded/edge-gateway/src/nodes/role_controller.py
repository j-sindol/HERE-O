import json
import logging
import socket
import subprocess
import threading
import time

from core.config import (
    CONTROL_PORT,
    CTRL_BROADCAST,
    TDM_GUARD_TIME_MS,
    TDM_INTERVAL_MS,
    TDM_PACKET_COUNT,
    TX_REBOOT_BUDGET_S,
)
from core.state import Mode, State
from nodes.node_registry import NodeRegistry, NodeRole

logger = logging.getLogger(__name__)
SET_ROLE_RETRY_COUNT = 3
SET_ROLE_RETRY_DELAY_SECS = 0.15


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
    """Broadcast SWITCH_ROLE and STOP commands to ESP nodes."""

    def __init__(self, registry: NodeRegistry, state: State) -> None:
        self._registry = registry
        self._state = state
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        self._lock = threading.Lock()
        self._pending_tx_mac: str | None = None
        self._pending_deadline: float = 0.0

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
            }
        ).encode()
        try:
            bcast = _ctrl_broadcast()
            for attempt in range(SET_ROLE_RETRY_COUNT):
                self._sock.sendto(payload, (bcast, CONTROL_PORT))
                if attempt < SET_ROLE_RETRY_COUNT - 1:
                    time.sleep(SET_ROLE_RETRY_DELAY_SECS)
            logger.info(
                "SWITCH_ROLE: tx=%s rx=%s pkts=%d ivl=%dms guard=%dms",
                tx_mac,
                rx_macs,
                packet_count,
                interval_ms,
                guard_time_ms,
            )
            current_tx = self._registry.get_tx()
            if current_tx is None or current_tx.mac != tx_mac:
                with self._lock:
                    self._pending_tx_mac = tx_mac
                    self._pending_deadline = time.monotonic() + TX_REBOOT_BUDGET_S
            else:
                self._state.observe_baseline_tx(tx_mac)
        except OSError as exc:
            logger.error("SWITCH_ROLE broadcast failed: %s", exc)

    def stop_all(self) -> None:
        payload = json.dumps({"cmd": "STOP"}).encode()
        try:
            self._sock.sendto(payload, (_ctrl_broadcast(), CONTROL_PORT))
            logger.info("STOP broadcast sent")
        except OSError as exc:
            logger.error("STOP broadcast failed: %s", exc)

    def set_role(self, target_mac: str, role: NodeRole, persistent: bool = True) -> None:
        target_mac = target_mac.strip().upper()
        payload = json.dumps(
            {
                "cmd": "SET_ROLE",
                "target_mac": target_mac,
                "role": role.value,
                "persist": persistent,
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
                self._pending_tx_mac = None
                self._pending_deadline = 0.0
                self._state.observe_baseline_tx(mac)

    def _switch_in_progress(self) -> bool:
        with self._lock:
            pending_tx_mac = self._pending_tx_mac
            pending_deadline = self._pending_deadline

        if not pending_tx_mac:
            return False

        if time.monotonic() <= pending_deadline:
            logger.info("rotate_tx: waiting for AP handoff to tx=%s", pending_tx_mac)
            return True

        logger.warning("rotate_tx: AP handoff timeout for tx=%s", pending_tx_mac)
        with self._lock:
            if self._pending_tx_mac == pending_tx_mac:
                self._pending_tx_mac = None
                self._pending_deadline = 0.0
        return False

    def is_switch_in_progress(self) -> bool:
        with self._lock:
            pending_tx_mac = self._pending_tx_mac
            pending_deadline = self._pending_deadline
        return bool(pending_tx_mac and time.monotonic() <= pending_deadline)

    def rotate_tx(self) -> str | None:
        if self._switch_in_progress():
            return None

        old_tx = self._registry.get_tx()
        selection = self._select_baseline_rotation(old_tx)
        if selection is None:
            selection = self._select_alive_rotation(old_tx)
        if selection is None:
            return None

        new_tx, new_rx_macs = selection
        if not new_rx_macs:
            logger.debug("rotate_tx: no RX nodes available after selection")
            return None

        self.switch_role(new_tx.mac, new_rx_macs)
        logger.info("TX rotated: %s -> %s", old_tx.mac if old_tx else "none", new_tx.mac)
        return new_tx.mac

    def _select_baseline_rotation(self, old_tx):
        if self._state.mode != Mode.BASELINE_LEARNING:
            return None

        baseline_order = [mac.strip().upper() for mac in self._state._baseline_tx_order if mac]
        if len(baseline_order) < 2:
            return None

        alive_by_mac = {
            node.mac: node
            for node in self._registry.alive_nodes()
            if node.esp_num is not None
        }
        ordered_nodes = [alive_by_mac[mac] for mac in baseline_order if mac in alive_by_mac]
        if len(ordered_nodes) < 2:
            logger.warning(
                "baseline rotation fallback: alive baseline nodes=%d order=%s",
                len(ordered_nodes),
                baseline_order,
            )
            return None

        current_mac = old_tx.mac if old_tx else self._state.baseline_current_tx_mac
        indices = [i for i, node in enumerate(ordered_nodes) if node.mac == current_mac]
        cur_idx = indices[0] if indices else -1
        new_tx = ordered_nodes[(cur_idx + 1) % len(ordered_nodes)]
        new_rx_macs = [node.mac for node in ordered_nodes if node.mac != new_tx.mac]
        logger.info("baseline rotation order: %s", [node.mac for node in ordered_nodes])
        return new_tx, new_rx_macs

    def _select_alive_rotation(self, old_tx):
        alive_nodes = [
            node for node in self._registry.alive_nodes() if node.esp_num is not None
        ]
        if not alive_nodes:
            logger.warning("rotate_tx: no alive paired nodes")
            return None
        if len(alive_nodes) < 2:
            logger.debug("rotate_tx: only 1 paired node, skipping rotation")
            return None

        sorted_nodes = sorted(
            alive_nodes,
            key=lambda node: (node.esp_num is None, node.esp_num or 0, node.mac),
        )
        if old_tx is None:
            new_tx = sorted_nodes[0]
        else:
            indices = [i for i, node in enumerate(sorted_nodes) if node.mac == old_tx.mac]
            cur_idx = indices[0] if indices else -1
            new_tx = sorted_nodes[(cur_idx + 1) % len(sorted_nodes)]
        new_rx_macs = [node.mac for node in alive_nodes if node.mac != new_tx.mac]
        return new_tx, new_rx_macs
