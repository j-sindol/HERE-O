import json
import logging
import socket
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


class RoleController:
    """Broadcast SWITCH_ROLE and STOP commands to ESP nodes."""

    def __init__(self, registry: NodeRegistry) -> None:
        self._registry = registry
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)

    def switch_role(
        self,
        tx_node_id: int,
        rx_node_ids: list[int],
        packet_count: int = TDM_PACKET_COUNT,
        interval_ms: int = TDM_INTERVAL_MS,
        guard_time_ms: int = TDM_GUARD_TIME_MS,
    ) -> None:
        payload = json.dumps(
            {
                "cmd": "SWITCH_ROLE",
                "current_tx": tx_node_id,
                "current_rx": rx_node_ids,
                "packet_count": packet_count,
                "interval_ms": interval_ms,
                "guard_time_ms": guard_time_ms,
                "server_time_ms": int(time.time() * 1000),
            }
        ).encode()
        try:
            self._sock.sendto(payload, (CTRL_BROADCAST, CONTROL_PORT))
            logger.info(
                "SWITCH_ROLE: tx=%d rx=%s pkts=%d ivl=%dms guard=%dms",
                tx_node_id,
                rx_node_ids,
                packet_count,
                interval_ms,
                guard_time_ms,
            )
            self._registry.set_role(tx_node_id, NodeRole.TX)
            for rx_id in rx_node_ids:
                self._registry.set_role(rx_id, NodeRole.RX)
        except OSError as exc:
            logger.error("SWITCH_ROLE broadcast failed: %s", exc)

    def stop_all(self) -> None:
        payload = json.dumps({"cmd": "STOP"}).encode()
        try:
            self._sock.sendto(payload, (CTRL_BROADCAST, CONTROL_PORT))
            logger.info("STOP broadcast sent")
        except OSError as exc:
            logger.error("STOP broadcast failed: %s", exc)

    def rotate_tx(self) -> int | None:
        alive_nodes = self._registry.alive_nodes()
        if not alive_nodes:
            logger.warning("rotate_tx: no alive nodes")
            return None

        old_tx = self._registry.get_tx()
        rx_nodes = [node for node in alive_nodes if old_tx is None or node.node_id != old_tx.node_id]
        if not rx_nodes:
            logger.warning("rotate_tx: no RX nodes to promote")
            return None

        rx_nodes.sort(key=lambda node: (node.esp_num is None, node.esp_num or node.node_id))
        new_tx_id = rx_nodes[0].node_id
        new_rx_ids = [node.node_id for node in alive_nodes if node.node_id != new_tx_id]

        self.switch_role(new_tx_id, new_rx_ids)
        logger.info(
            "TX rotated: %s -> %d",
            old_tx.node_id if old_tx else "none",
            new_tx_id,
        )
        return new_tx_id
