import json
import logging
import socket
import subprocess
import time

from core.config import (
    CONTROL_PORT,
    CTRL_BROADCAST,
    TDM_GUARD_TIME_MS,
    TDM_INTERVAL_MS,
    TDM_PACKET_COUNT,
)
from nodes.node_registry import NodeRegistry, NodeRole

logger = logging.getLogger(__name__)
SET_ROLE_RETRY_COUNT = 3
SET_ROLE_RETRY_DELAY_SECS = 0.15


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

    def __init__(self, registry: NodeRegistry) -> None:
        self._registry = registry
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)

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
            self._sock.sendto(payload, (_ctrl_broadcast(), CONTROL_PORT))
            logger.info(
                "SWITCH_ROLE: tx=%s rx=%s pkts=%d ivl=%dms guard=%dms",
                tx_mac,
                rx_macs,
                packet_count,
                interval_ms,
                guard_time_ms,
            )
            self._registry.set_role(tx_mac, NodeRole.TX)
            for rx_mac in rx_macs:
                self._registry.set_role(rx_mac, NodeRole.RX)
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
            self._registry.set_role(target_mac, role)
        except OSError as exc:
            logger.error("SET_ROLE broadcast failed: %s", exc)

    def rotate_tx(self) -> str | None:
        alive_nodes = self._registry.alive_nodes()
        if not alive_nodes:
            logger.warning("rotate_tx: no alive nodes")
            return None

        old_tx = self._registry.get_tx()
        rx_nodes = [node for node in alive_nodes if old_tx is None or node.mac != old_tx.mac]
        if not rx_nodes:
            logger.warning("rotate_tx: no RX nodes to promote")
            return None

        rx_nodes.sort(key=lambda node: (node.esp_num is None, node.esp_num or 0, node.mac))
        new_tx_mac = rx_nodes[0].mac
        new_rx_macs = [node.mac for node in alive_nodes if node.mac != new_tx_mac]

        self.switch_role(new_tx_mac, new_rx_macs)
        logger.info("TX rotated: %s -> %s", old_tx.mac if old_tx else "none", new_tx_mac)
        return new_tx_mac
