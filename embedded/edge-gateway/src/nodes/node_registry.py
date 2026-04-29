import threading
import time
from dataclasses import dataclass, field
from enum import Enum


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
    """Thread-safe registry of discovered ESP nodes."""

    def __init__(self) -> None:
        self._by_mac: dict[str, Node] = {}
        self._by_id: dict[int, Node] = {}
        self._lock = threading.Lock()

    def register(self, ip: str, mac: str, node_id: int, role: NodeRole) -> None:
        with self._lock:
            node = self._by_mac.get(mac)
            if node is None:
                node = Node(ip=ip, mac=mac, node_id=node_id, role=role)
                self._by_mac[mac] = node
            else:
                old_id = node.node_id
                node.ip = ip
                node.node_id = node_id
                node.role = role
                if old_id != node_id:
                    self._by_id.pop(old_id, None)
            node.touch()
            self._by_id[node_id] = node

    def set_role(self, node_id: int, role: NodeRole) -> None:
        with self._lock:
            node = self._by_id.get(node_id)
            if node is not None:
                node.role = role

    def get_tx(self) -> Node | None:
        with self._lock:
            for node in self._by_mac.values():
                if node.role == NodeRole.TX:
                    return node
        return None

    def get_rx_nodes(self) -> list[Node]:
        with self._lock:
            return [node for node in self._by_mac.values() if node.role == NodeRole.RX]

    def all_nodes(self) -> list[Node]:
        with self._lock:
            return list(self._by_mac.values())

    def alive_node_ids(self, stale_threshold_s: float = 60.0) -> list[int]:
        cutoff = time.time() - stale_threshold_s
        with self._lock:
            return [node.node_id for node in self._by_mac.values() if node.last_seen >= cutoff]

    def __len__(self) -> int:
        with self._lock:
            return len(self._by_mac)
