import json
import logging
import socket
import threading

from core.config import DEVICE_SERIAL, DISCOVERY_PORT
from nodes.node_registry import NodeRegistry, NodeRole

logger = logging.getLogger(__name__)


class NodeDiscovery:
    """Listen for HELLO / BUTTON_EVENT / PROVISION_AND_PAIR_REQUEST on UDP 9000."""

    def __init__(
        self,
        registry: NodeRegistry,
        on_pairing_signal=None,
        on_hello=None,
        on_provision_request=None,
        on_ready=None,
    ) -> None:
        self._registry = registry
        self._on_pairing_signal = on_pairing_signal
        self._on_hello = on_hello
        self._on_provision_request = on_provision_request
        self._on_ready = on_ready
        self._sock: socket.socket | None = None
        self._running = False

    @staticmethod
    def _parse(payload: str, src_ip: str):
        try:
            data = json.loads(payload)
            msg_type = str(data.get("type", "HELLO")).upper()
            mac = str(data.get("mac", "")).strip().upper()
            if msg_type == "PROVISION_AND_PAIR_REQUEST":
                return {"type": msg_type, "mac": mac, "ip": src_ip}
            if msg_type == "READY_FOR_TX":
                tx_mac = str(data.get("tx_mac", "")).strip().upper()
                device_serial = str(data.get("device_serial", "")).strip()
                return {"type": msg_type, "mac": mac, "tx_mac": tx_mac, "device_serial": device_serial}
            if msg_type in {"PAIRING_SIGNAL", "BUTTON_EVENT"}:
                device_serial = str(data.get("device_serial", "")).strip()
                return {"type": msg_type, "mac": mac, "device_serial": device_serial}
            role_str = str(data.get("role", "")).upper()
            role = NodeRole.TX if role_str == "TX" else NodeRole.RX
            return {"type": msg_type, "ip": src_ip, "mac": mac, "role": role}
        except (json.JSONDecodeError, TypeError, ValueError):
            return None

    def _recv_loop(self) -> None:
        assert self._sock is not None
        while self._running:
            try:
                data, (src_ip, _) = self._sock.recvfrom(512)
                payload = data.decode(errors="ignore").strip()
                msg = self._parse(payload, src_ip)
                if not msg:
                    continue

                msg_type = msg["type"]

                if msg_type == "PROVISION_AND_PAIR_REQUEST":
                    logger.info("provision request: mac=%s ip=%s", msg["mac"], msg["ip"])
                    if self._on_provision_request:
                        self._on_provision_request(msg["mac"], msg["ip"])
                    continue

                if msg_type == "READY_FOR_TX":
                    mac = msg.get("mac", "")
                    tx_mac = msg.get("tx_mac", "")
                    ds = msg.get("device_serial", "")
                    if ds and ds.lower() != DEVICE_SERIAL.lower():
                        continue
                    if mac and tx_mac and self._on_ready:
                        self._on_ready(mac, tx_mac)
                    continue

                if msg_type in {"PAIRING_SIGNAL", "BUTTON_EVENT"}:
                    ds = msg.get("device_serial", "")
                    if ds and ds.lower() != DEVICE_SERIAL.lower():
                        logger.debug(
                            "button event ignored: device_serial mismatch (got=%s)", ds
                        )
                        continue
                    if self._on_pairing_signal:
                        self._on_pairing_signal(msg["mac"])
                    continue

                ip = msg["ip"]
                mac = msg["mac"]
                role = msg["role"]
                if ip and mac:
                    self._registry.register(ip, mac, role)
                    esp_num = self._registry.resolve_esp_num(mac)
                    if self._on_hello:
                        self._on_hello(mac, role)
                    logger.info(
                        "node registered: ip=%s mac=%s role=%s esp_num=%s",
                        ip,
                        mac,
                        role.value,
                        esp_num,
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
