import logging

from core.store import load_pairing, save_pairing
from nodes.node_registry import NodeRegistry, NodeRole
from nodes.role_controller import RoleController

log = logging.getLogger(__name__)


class PairingManager:
    def __init__(self, registry: NodeRegistry, role_controller: RoleController) -> None:
        self._registry = registry
        self._role_controller = role_controller
        self._home_id: str | None = None
        self._assigned: dict[int, str] = {}
        self._active = False
        self._await_initial_tx = False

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
            self._await_initial_tx = False
            log.info(
                "pairing restored (%s, %d nodes)",
                self._home_id,
                len(saved),
            )
            return

        if self._active or self._await_initial_tx or self._assigned:
            return

        log.info("pairing armed (%s): press new ESP buttons in FE order", self._home_id)
        self._active = True

    def handle_signal(self, mac: str) -> None:
        if not self._home_id:
            return

        mac = mac.strip().upper()
        if not mac:
            return

        if self._await_initial_tx and mac in self._assigned.values():
            log.info("initial TX candidate button detected from %s - waiting for HELLO role=TX", mac)
            return

        if self._active and mac in self._assigned.values():
            log.info("pairing ignored duplicate signal from %s", mac)
            return

    def handle_hello(self, mac: str, role: NodeRole) -> None:
        mac = mac.strip().upper()
        if not mac or role != NodeRole.TX:
            return
        if self._active:
            if self._await_initial_tx and mac in self._assigned.values():
                self._active = False
                self._await_initial_tx = False
                log.info("initial TX selected: esp_num=%d mac=%s", self._find_esp_num(mac), mac)
                return
            if mac in self._assigned.values():
                return
            self._pair_tx_node(mac)

    def _pair_tx_node(self, mac: str) -> None:
        if not self._home_id:
            return
        esp_num = len(self._assigned) + 1
        self._assigned[esp_num] = mac
        self._registry.assign_esp_num(mac, esp_num)
        log.info("paired esp_num=%d -> mac=%s", esp_num, mac)
        self._role_controller.set_role(mac, NodeRole.RX)
        save_pairing(self._home_id, self._assigned)
        self._await_initial_tx = True
        log.info(
            "pairing progress (%s): %d node(s) paired - press a new ESP button to continue, or press a paired ESP button again to select initial TX",
            self._home_id,
            len(self._assigned),
        )

    def _find_esp_num(self, mac: str) -> int:
        for esp_num, saved_mac in self._assigned.items():
            if saved_mac == mac:
                return esp_num
        return -1
