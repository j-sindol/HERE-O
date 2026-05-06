import threading
import time
from dataclasses import dataclass, field
from enum import Enum

from core.config import NODE_TIMEOUT_SECS


class NodeRole(Enum):
    TX = "TX"
    RX = "RX"


@dataclass
class Node:
    ip: str
    mac: str
    role: NodeRole
    esp_num: int | None = None
    last_seen: float = field(default_factory=time.time)

    def touch(self) -> None:
        self.last_seen = time.time()


class NodeRegistry:
    """Thread-safe registry of discovered ESP nodes."""

    def __init__(self) -> None:
        self._by_mac: dict[str, Node] = {}
        self._esp_num_by_mac: dict[str, int] = {}
        self._lock = threading.Lock()

    def register(self, ip: str, mac: str, role: NodeRole) -> None:
        mac = mac.strip().upper()
        with self._lock:
            node = self._by_mac.get(mac)
            if node is None:
                node = Node(ip=ip, mac=mac, role=role)
                self._by_mac[mac] = node
            else:
                node.ip = ip
                node.role = role
            node.esp_num = self._esp_num_by_mac.get(mac)
            node.touch()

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
                esp_num = int(esp_num)
                self._esp_num_by_mac[norm] = esp_num
                node = self._by_mac.get(norm)
                if node is None:
                    node = Node(ip="", mac=norm, role=NodeRole.RX, esp_num=esp_num)
                    node.last_seen = 0.0  # stale until HELLO arrives
                    self._by_mac[norm] = node
                else:
                    node.esp_num = esp_num

    def set_role(self, mac: str, role: NodeRole) -> None:
        mac = mac.strip().upper()
        with self._lock:
            node = self._by_mac.get(mac)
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

    def alive_nodes(self, stale_threshold_s: float = NODE_TIMEOUT_SECS) -> list[Node]:
        cutoff = time.time() - stale_threshold_s
        with self._lock:
            return [node for node in self._by_mac.values() if node.last_seen >= cutoff]

    def alive_esp_nums(self, stale_threshold_s: float = NODE_TIMEOUT_SECS) -> list[int]:
        return [
            node.esp_num
            for node in self.alive_nodes(stale_threshold_s)
            if node.esp_num is not None
        ]

    def resolve_esp_num(self, mac: str) -> int | None:
        mac = mac.strip().upper()
        with self._lock:
            node = self._by_mac.get(mac)
            if node is None:
                return None
            return node.esp_num

    def resolve_mac(self, esp_num: int) -> str | None:
        with self._lock:
            for node in self._by_mac.values():
                if node.esp_num == esp_num:
                    return node.mac
        return None

    def __len__(self) -> int:
        with self._lock:
            return len(self._by_mac)
