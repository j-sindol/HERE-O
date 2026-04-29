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
    esp_num: int | None = None
    last_seen: float = field(default_factory=time.time)

    def touch(self) -> None:
        self.last_seen = time.time()


class NodeRegistry:
    """Thread-safe registry of discovered ESP nodes."""

    def __init__(self) -> None:
        self._by_mac: dict[str, Node] = {}
        self._by_id: dict[int, Node] = {}
        self._esp_num_by_mac: dict[str, int] = {}
        self._lock = threading.Lock()

    def register(self, ip: str, mac: str, node_id: int, role: NodeRole) -> None:
        mac = mac.strip().upper()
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
            node.esp_num = self._esp_num_by_mac.get(mac)
            node.touch()
            self._by_id[node_id] = node

    def assign_esp_num(self, mac: str, esp_num: int) -> None:
        mac = mac.strip().upper()
        with self._lock:
            self._esp_num_by_mac[mac] = esp_num
            node = self._by_mac.get(mac)
            if node is not None:
                node.esp_num = esp_num

    def apply_esp_num_mappings(self, mappings: dict[int, str]) -> None:
        with self._lock:
            self._esp_num_by_mac.clear()
            for esp_num, mac in mappings.items():
                norm = mac.strip().upper()
                self._esp_num_by_mac[norm] = esp_num
                node = self._by_mac.get(norm)
                if node is not None:
                    node.esp_num = esp_num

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

    def alive_nodes(self, stale_threshold_s: float = 60.0) -> list[Node]:
        cutoff = time.time() - stale_threshold_s
        with self._lock:
            return [node for node in self._by_mac.values() if node.last_seen >= cutoff]

    def alive_node_ids(self, stale_threshold_s: float = 60.0) -> list[int]:
        return [node.node_id for node in self.alive_nodes(stale_threshold_s)]

    def resolve_esp_num(self, node_id: int) -> int:
        with self._lock:
            node = self._by_id.get(node_id)
            if node is None:
                return node_id
            return node.esp_num if node.esp_num is not None else node.node_id

    def resolve_node_id(self, esp_num: int) -> int | None:
        with self._lock:
            for node in self._by_mac.values():
                if node.esp_num == esp_num:
                    return node.node_id
        return None

    def __len__(self) -> int:
        with self._lock:
            return len(self._by_mac)
