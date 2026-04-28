import json
import logging
import socket
import threading
from typing import Optional

from .config import DISCOVERY_PORT
from .node_registry import NodeRegistry, NodeRole

logger = logging.getLogger(__name__)


class NodeDiscovery:
    """Listens for HELLO JSON from ESP32 nodes and registers them.

    ESP32 HELLO format: {"role":"TX","mac":"AA:BB:CC:DD:EE:FF","node_id":1}
    src_ip from recvfrom is used as the node's reachable address.
    """

    def __init__(self, registry: NodeRegistry) -> None:
        self._registry = registry
        self._sock: Optional[socket.socket] = None
        self._running = False

    @staticmethod
    def _parse(payload: str, src_ip: str):
        try:
            data = json.loads(payload)
            role    = NodeRole.TX if data.get("role") == "TX" else NodeRole.RX
            mac     = data.get("mac", "")
            node_id = int(data.get("node_id", 0))
            return src_ip, mac, node_id, role
        except (json.JSONDecodeError, ValueError, KeyError):
            return None, None, None, None

    def _recv_loop(self) -> None:
        while self._running:
            try:
                data, (src_ip, _) = self._sock.recvfrom(256)
                payload = data.decode(errors="ignore").strip()
                ip, mac, node_id, role = self._parse(payload, src_ip)
                if ip and mac and node_id:
                    self._registry.register(ip, mac, node_id, role)
                    logger.info("node registered: ip=%s mac=%s node_id=%d role=%s",
                                ip, mac, node_id, role.value)
            except OSError:
                break

    def start(self) -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("", DISCOVERY_PORT))
        self._running = True
        threading.Thread(target=self._recv_loop, daemon=True, name="discovery").start()
        logger.info("node discovery listening on :%d", DISCOVERY_PORT)

    def stop(self) -> None:
        self._running = False
        if self._sock:
            self._sock.close()
