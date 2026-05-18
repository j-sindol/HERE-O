import json
import logging
import socket
import threading

from core.config import DEVICE_SERIAL, DISCOVERY_PORT
from nodes.node_registry import NodeRegistry, NodeRole

logger = logging.getLogger(__name__)


class NodeDiscovery:
    """Listen for HELLO / READY / BUTTON / provisioning messages on UDP 9000."""

    def __init__(
        self,
        registry: NodeRegistry,
        on_pairing_signal=None,
        on_hello=None,
        on_ready=None,
        on_provision_request=None,
    ) -> None:
        self._registry = registry
        self._on_pairing_signal = on_pairing_signal
        self._on_hello = on_hello
        self._on_ready = on_ready
        self._on_provision_request = on_provision_request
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
                switch_id = int(data.get("switch_id") or 0)
                return {
                    "type": msg_type,
                    "mac": mac,
                    "tx_mac": tx_mac,
                    "switch_id": switch_id,
                    "device_serial": device_serial,
                }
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
                self._handle_message(msg)
            except OSError:
                break

    def _handle_message(self, msg) -> None:
        msg_type = msg["type"]

        if msg_type == "PROVISION_AND_PAIR_REQUEST":
            logger.info("provision request: mac=%s ip=%s", msg["mac"], msg["ip"])
            if self._on_provision_request:
                self._on_provision_request(msg["mac"], msg["ip"])
            return

        if msg_type == "READY_FOR_TX":
            ds = msg.get("device_serial", "")
            if ds and ds.lower() != DEVICE_SERIAL.lower():
                logger.debug("ready ignored: device_serial mismatch (got=%s)", ds)
                return
            if msg.get("mac") and msg.get("tx_mac") and self._on_ready:
                self._on_ready(msg.get("switch_id", 0), msg["mac"], msg["tx_mac"])
            return

        if msg_type in {"PAIRING_SIGNAL", "BUTTON_EVENT"}:
            ds = msg.get("device_serial", "")
            if ds and ds.lower() != DEVICE_SERIAL.lower():
                logger.debug(
                    "button event ignored: device_serial mismatch (got=%s)", ds
                )
                return
            if self._on_pairing_signal:
                self._on_pairing_signal(msg["mac"])
            return

        ip = msg["ip"]
        mac = msg["mac"]
        role = msg["role"]
        if ip and mac:
            self._registry.register(ip, mac, role)
            if self._on_hello:
                self._on_hello(mac, role)
            logger.info(
                "node registered: ip=%s mac=%s role=%s",
                ip,
                mac,
                role.value,
            )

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
