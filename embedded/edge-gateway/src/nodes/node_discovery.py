import json
import logging
import socket
import threading

from core.config import DISCOVERY_PORT
from nodes.node_registry import NodeRegistry, NodeRole

logger = logging.getLogger(__name__)


class NodeDiscovery:
    """Listen for HELLO packets and keep the node registry fresh."""

    def __init__(self, registry: NodeRegistry) -> None:
        self._registry = registry
        self._sock: socket.socket | None = None
        self._running = False

    @staticmethod
    def _parse(payload: str, src_ip: str):
        try:
            data = json.loads(payload)
            role_str = str(data.get("role", "")).upper()
            role = NodeRole.TX if role_str == "TX" else NodeRole.RX
            mac = str(data.get("mac", "")).strip()
            node_id = int(data.get("node_id", 0))
            return src_ip, mac, node_id, role
        except (json.JSONDecodeError, TypeError, ValueError):
            return None, None, None, None

    def _recv_loop(self) -> None:
        assert self._sock is not None
        while self._running:
            try:
                data, (src_ip, _) = self._sock.recvfrom(256)
                payload = data.decode(errors="ignore").strip()
                ip, mac, node_id, role = self._parse(payload, src_ip)
                if ip and mac and node_id:
                    self._registry.register(ip, mac, node_id, role)
                    logger.info(
                        "node registered: ip=%s mac=%s node_id=%d role=%s",
                        ip,
                        mac,
                        node_id,
                        role.value,
                    )
            except OSError:
                break

    def start(self) -> None:
        if self._running:
            return
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("", DISCOVERY_PORT))
        self._running = True
        threading.Thread(target=self._recv_loop, daemon=True, name="node_discovery").start()
        logger.info("node discovery listening on :%d", DISCOVERY_PORT)

    def stop(self) -> None:
        self._running = False
        if self._sock is not None:
            self._sock.close()
