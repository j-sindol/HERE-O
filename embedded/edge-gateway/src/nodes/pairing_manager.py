import json
import logging
import socket
import time

from core.config import AP_BSSID, AP_PASSWORD, AP_SSID, DEVICE_SERIAL, DISCOVERY_PORT
from core.store import load_initial_tx, load_pairing, save_initial_tx, save_pairing
from nodes.node_registry import NodeRegistry, NodeRole
from nodes.role_controller import RoleController

log = logging.getLogger(__name__)
BUTTON_EVENT_TTL_SECS = 5.0


class PairingManager:
    def __init__(self, registry: NodeRegistry, role_controller: RoleController, on_initial_tx_selected=None) -> None:
        self._registry = registry
        self._role_controller = role_controller
        self._on_initial_tx_selected = on_initial_tx_selected
        self._home_id: str | None = None
        self._assigned: dict[int, str] = {}
        self._active = False
        self._eligible_initial_tx: set[str] = set()
        self._eligible_initial_tx_on_disconnect: set[str] = set()
        self._pending_button_macs: dict[str, float] = {}
        self._selected_initial_tx_mac: str | None = None

    @property
    def initial_tx_mac(self) -> str | None:
        return self._selected_initial_tx_mac

    @property
    def has_initial_tx(self) -> bool:
        return self._selected_initial_tx_mac is not None

    def configure(self, home_id: str | None, layout: dict | None) -> None:
        if home_id:
            self._home_id = home_id
        if not self._home_id:
            return

        saved = load_pairing(self._home_id)
        if saved:
            self._registry.apply_esp_num_mappings(saved)
            self._assigned = dict(saved)
            self._active = False
            self._eligible_initial_tx = set(saved.values())
            self._eligible_initial_tx_on_disconnect.clear()
            self._pending_button_macs.clear()
            self._selected_initial_tx_mac = load_initial_tx(self._home_id)
            log.info(
                "pairing restored (%s, %d nodes)",
                self._home_id,
                len(saved),
            )
            if self._selected_initial_tx_mac:
                self._registry.set_role(self._selected_initial_tx_mac, NodeRole.TX)
                if self._on_initial_tx_selected:
                    self._on_initial_tx_selected(self._selected_initial_tx_mac)
                log.info(
                    "initial TX restored (%s -> %s)",
                    self._home_id,
                    self._selected_initial_tx_mac,
                )
            return

        if self._active or self._assigned:
            return

        log.info("pairing armed (%s): press new ESP buttons in FE order", self._home_id)
        self._active = True
        self._eligible_initial_tx.clear()
        self._eligible_initial_tx_on_disconnect.clear()
        self._pending_button_macs.clear()
        self._selected_initial_tx_mac = None

    def _prune_pending_button_macs(self) -> None:
        now = time.monotonic()
        stale = [
            mac for mac, ts in self._pending_button_macs.items()
            if now - ts > BUTTON_EVENT_TTL_SECS
        ]
        for mac in stale:
            self._pending_button_macs.pop(mac, None)

    def _mark_button_event(self, mac: str) -> None:
        self._prune_pending_button_macs()
        self._pending_button_macs[mac] = time.monotonic()

    def _has_recent_button_event(self, mac: str) -> bool:
        self._prune_pending_button_macs()
        return mac in self._pending_button_macs

    def handle_signal(self, mac: str) -> None:
        if not self._home_id:
            return

        mac = mac.strip().upper()
        if not mac:
            return

        self._mark_button_event(mac)
        if self._active and mac in self._assigned.values() and mac not in self._eligible_initial_tx:
            log.info(
                "button event received from already paired mac=%s - waiting for RX restore before TX selection",
                mac,
            )
            return
        log.info("button event received from mac=%s", mac)

    def handle_hello(self, mac: str, role: NodeRole) -> None:
        mac = mac.strip().upper()
        if not mac:
            return

        self._role_controller.observe_role(mac, role)

        if role == NodeRole.RX and mac in self._assigned.values():
            self._eligible_initial_tx.add(mac)
            return

        if role != NodeRole.TX:
            return

        # After pairing ends, the explicitly selected initial TX must stay TX
        # until scan-mode switching takes over.
        if not self._active and self._selected_initial_tx_mac == mac:
            log.info("paired mac=%s remains TX as selected initial TX", mac)
            return

        # After pairing is complete, a restored paired RX can be promoted to
        # the initial TX when the user presses the button again.
        if (
            not self._active
            and self._selected_initial_tx_mac is None
            and mac in self._assigned.values()
            and (
                mac in self._eligible_initial_tx
                or mac in self._eligible_initial_tx_on_disconnect
            )
            and self._has_recent_button_event(mac)
        ):
            self._selected_initial_tx_mac = mac
            self._pending_button_macs.clear()
            self._eligible_initial_tx_on_disconnect.discard(mac)
            save_initial_tx(self._home_id, mac)
            self._role_controller.set_role(mac, NodeRole.TX, persistent=True)
            if self._on_initial_tx_selected:
                self._on_initial_tx_selected(mac)
            log.info("initial TX selected: esp_num=%d mac=%s", self._find_esp_num(mac), mac)
            return

        # While pairing is active, a paired board that is still advertising as TX
        # before becoming eligible for initial selection should be pushed back to RX.
        if mac in self._assigned.values() and mac not in self._eligible_initial_tx:
            current_tx = self._registry.get_tx()
            if current_tx and current_tx.mac == mac:
                self._eligible_initial_tx_on_disconnect.add(mac)
                log.info(
                    "paired mac=%s marked eligible on AP disconnect (current TX cannot emit RX HELLO after demotion)",
                    mac,
                )
            log.info("paired mac=%s is still TX - retrying SET_ROLE -> RX", mac)
            self._role_controller.set_role(mac, NodeRole.RX, persistent=True)
            return

        if self._active and mac not in self._assigned.values():
            self._mark_button_event(mac)

        if not self._has_recent_button_event(mac):
            return

        if self._active:
            if mac in self._assigned.values() and mac in self._eligible_initial_tx:
                self._active = False
                self._selected_initial_tx_mac = mac
                self._pending_button_macs.clear()
                self._eligible_initial_tx_on_disconnect.discard(mac)
                save_initial_tx(self._home_id, mac)
                self._role_controller.set_role(mac, NodeRole.TX, persistent=True)
                if self._on_initial_tx_selected:
                    self._on_initial_tx_selected(mac)
                log.info("initial TX selected: esp_num=%d mac=%s", self._find_esp_num(mac), mac)
                return

            if mac in self._assigned.values():
                log.info("paired mac=%s is still TX - retrying SET_ROLE -> RX", mac)
                self._role_controller.set_role(mac, NodeRole.RX, persistent=True)
                return

            self._pair_tx_node(mac)

    def _pair_tx_node(self, mac: str) -> None:
        if not self._home_id:
            return
        esp_num = len(self._assigned) + 1
        self._assigned[esp_num] = mac
        self._registry.assign_esp_num(mac, esp_num)
        self._pending_button_macs.pop(mac, None)
        log.info("paired esp_num=%d -> mac=%s", esp_num, mac)
        self._role_controller.set_role(mac, NodeRole.RX, persistent=True)
        save_pairing(self._home_id, self._assigned)
        self._eligible_initial_tx.discard(mac)
        log.info(
            "pairing progress (%s): %d node(s) paired - wait for RX restore, then press a new ESP button to continue or press a restored ESP again to select initial TX",
            self._home_id,
            len(self._assigned),
        )

    def handle_provision_request(self, mac: str, src_ip: str) -> None:
        """Respond to an unprovisioned ESP's PROVISION_AND_PAIR_REQUEST."""
        if not self._home_id:
            log.warning("provision request from mac=%s ignored: no home_id configured", mac)
            return

        mac = mac.strip().upper()
        if not mac:
            return

        existing = self._find_esp_num(mac)
        if existing > 0:
            esp_num = existing
            log.info("provision request from already-known mac=%s (esp_num=%d)", mac, esp_num)
        else:
            esp_num = len(self._assigned) + 1
            self._assigned[esp_num] = mac
            self._registry.assign_esp_num(mac, esp_num)
            save_pairing(self._home_id, self._assigned)
            log.info("provision: new esp_num=%d assigned to mac=%s", esp_num, mac)

        payload = json.dumps({
            "type": "PROVISION_AND_PAIR_RESPONSE",
            "mac": mac,
            "ssid": AP_SSID,
            "password": AP_PASSWORD,
            "bssid": AP_BSSID,
            "device_serial": DEVICE_SERIAL,
            "esp_num": esp_num,
        }).encode()

        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            # Unicast to the requesting ESP; also reachable via broadcast if src_ip is unknown.
            dest_ip = src_ip if src_ip else "255.255.255.255"
            sock.sendto(payload, (dest_ip, DISCOVERY_PORT))
            sock.close()
            log.info(
                "PROVISION_AND_PAIR_RESPONSE sent: mac=%s esp_num=%d dest=%s",
                mac, esp_num, dest_ip,
            )
        except OSError as exc:
            log.error("provision response failed: %s", exc)

    def _find_esp_num(self, mac: str) -> int:
        for esp_num, saved_mac in self._assigned.items():
            if saved_mac == mac:
                return esp_num
        return -1
