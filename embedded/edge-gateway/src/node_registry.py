import time
import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional


class NodeRole(Enum):
    TX = "TX"
    RX = "RX"


@dataclass
class Node:
    ip: str
    mac: str
    node_id: int
    role: NodeRole
    last_seen: float = field(default_factory=time.time)

    def touch(self) -> None:
        self.last_seen = time.time()


class NodeRegistry:
    """Thread-safe registry of all known ESP32-S3 nodes."""

    def __init__(self) -> None:
        self._by_mac: Dict[str, Node] = {}
        self._by_id:  Dict[int, Node] = {}
        self._lock = threading.Lock()

    def register(self, ip: str, mac: str, node_id: int, role: NodeRole) -> None:
        with self._lock:
            node = self._by_mac.get(mac)
            if node:
                node.ip      = ip
                node.node_id = node_id
                node.role    = role
                node.touch()
            else:
                node = Node(ip=ip, mac=mac, node_id=node_id, role=role)
                self._by_mac[mac] = node
                self._by_id[node_id] = node

    def set_role(self, node_id: int, role: NodeRole) -> None:
        with self._lock:
            node = self._by_id.get(node_id)
            if node:
                node.role = role

    def get_tx(self) -> Optional[Node]:
        with self._lock:
            for node in self._by_mac.values():
                if node.role == NodeRole.TX:
                    return node
        return None

    def get_rx_nodes(self) -> List[Node]:
        with self._lock:
            return [n for n in self._by_mac.values() if n.role == NodeRole.RX]

    def all_nodes(self) -> List[Node]:
        with self._lock:
            return list(self._by_mac.values())

    def alive_node_ids(self, stale_threshold_s: float = 60.0) -> List[int]:
        """Returns node_ids seen within the last stale_threshold_s seconds."""
        cutoff = time.time() - stale_threshold_s
        with self._lock:
            return [n.node_id for n in self._by_mac.values() if n.last_seen >= cutoff]

    def __len__(self) -> int:
        with self._lock:
            return len(self._by_mac)
