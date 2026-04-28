import json
import logging
import socket
import threading
from dataclasses import dataclass
from typing import Callable, List, Optional

from .config import CSI_PORT

logger = logging.getLogger(__name__)


@dataclass
class CsiFrame:
    rx_node_id: int
    tx_node_id: int
    raw_csi: List[int]   # [I,Q,I,Q,...] flat int8 array
    rssi: int
    timestamp: int       # Unix ms from ESP32 (NTP-corrected via server_time_ms)


CsiCallback = Callable[[str, CsiFrame], None]  # (src_ip, frame) -> None


class CsiCollector:
    """Receives CSI JSON packets from RX nodes on UDP port 5001.

    ESP32 payload format:
      {"rx_node_id":2,"tx_node_id":1,"rssi":-42,"timestamp":1713781200000,"raw_csi":[12,-4,...]}
    """

    def __init__(self, callback: CsiCallback) -> None:
        self._callback = callback
        self._sock: Optional[socket.socket] = None
        self._running = False

    @staticmethod
    def _parse(payload: str) -> Optional[CsiFrame]:
        try:
            data = json.loads(payload)
            return CsiFrame(
                rx_node_id=int(data["rx_node_id"]),
                tx_node_id=int(data["tx_node_id"]),
                raw_csi=list(data["raw_csi"]),
                rssi=int(data["rssi"]),
                timestamp=int(data["timestamp"]),
            )
        except (json.JSONDecodeError, KeyError, ValueError, TypeError):
            return None

    def _recv_loop(self) -> None:
        while self._running:
            try:
                data, (src_ip, _) = self._sock.recvfrom(4096)
                payload = data.decode(errors="ignore").strip()
                frame = self._parse(payload)
                if frame:
                    self._callback(src_ip, frame)
            except OSError:
                break

    def start(self) -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("", CSI_PORT))
        self._running = True
        threading.Thread(target=self._recv_loop, daemon=True, name="csi_collector").start()
        logger.info("CSI collector listening on :%d", CSI_PORT)

    def stop(self) -> None:
        self._running = False
        if self._sock:
            self._sock.close()
