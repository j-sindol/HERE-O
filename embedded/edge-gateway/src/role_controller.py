import json
import logging
import socket
import time
from typing import List, Optional

from .config import CONTROL_PORT, TDM_GUARD_TIME_MS, TDM_INTERVAL_MS, TDM_PACKET_COUNT
from .node_registry import Node, NodeRegistry, NodeRole

logger = logging.getLogger(__name__)


class RoleController:
    """Sends SWITCH_ROLE JSON commands to ESP32-S3 nodes via UDP broadcast.

    All nodes listen on CONTROL_PORT (5002) and act according to Leader-Follower:
      - node whose node_id == current_tx → sends burst
      - nodes in current_rx list → collect CSI
    """

    def __init__(self, registry: NodeRegistry) -> None:
        self._registry = registry
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)

    def switch_role(
        self,
        tx_node_id: int,
        rx_node_ids: List[int],
        packet_count: int = TDM_PACKET_COUNT,
        interval_ms: int = TDM_INTERVAL_MS,
        guard_time_ms: int = TDM_GUARD_TIME_MS,
    ) -> None:
        """Broadcast SWITCH_ROLE to all ESP32-S3 nodes on the subnet."""
        cmd = {
            "cmd": "SWITCH_ROLE",
            "current_tx": tx_node_id,
            "current_rx": rx_node_ids,
            "packet_count": packet_count,
            "interval_ms": interval_ms,
            "guard_time_ms": guard_time_ms,
            "server_time_ms": int(time.time() * 1000),
        }
        payload = json.dumps(cmd).encode()
        try:
            self._sock.sendto(payload, ("<broadcast>", CONTROL_PORT))
            logger.info("SWITCH_ROLE: tx=%d rx=%s pkts=%d ivl=%dms guard=%dms",
                        tx_node_id, rx_node_ids, packet_count, interval_ms, guard_time_ms)
            # Update local registry roles
            self._registry.set_role(tx_node_id, NodeRole.TX)
            for rx_id in rx_node_ids:
                self._registry.set_role(rx_id, NodeRole.RX)
        except OSError as exc:
            logger.error("SWITCH_ROLE broadcast failed: %s", exc)

    def stop_all(self) -> None:
        """Send STOP to all nodes."""
        payload = json.dumps({"cmd": "STOP"}).encode()
        try:
            self._sock.sendto(payload, ("<broadcast>", CONTROL_PORT))
            logger.info("STOP broadcast sent")
        except OSError as exc:
            logger.error("STOP broadcast failed: %s", exc)

    def rotate_tx(self) -> Optional[int]:
        """Promote the next RX node to TX and demote the current TX to RX.

        Returns the new tx_node_id, or None if no RX nodes are available.
        """
        alive = self._registry.alive_node_ids()
        if not alive:
            logger.warning("rotate_tx: no alive nodes")
            return None

        old_tx = self._registry.get_tx()
        rx_nodes = self._registry.get_rx_nodes()

        if not rx_nodes:
            logger.warning("rotate_tx: no RX nodes to promote")
            return None

        new_tx_id = rx_nodes[0].node_id
        new_rx_ids = [n for n in alive if n != new_tx_id]

        self.switch_role(new_tx_id, new_rx_ids)
        logger.info("TX rotated: %s → %d",
                    old_tx.node_id if old_tx else "none", new_tx_id)
        return new_tx_id
