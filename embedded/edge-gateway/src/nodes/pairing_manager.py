import logging

from core.store import load_initial_tx, load_pairing, save_initial_tx, save_pairing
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
        self._eligible_initial_tx: set[str] = set()
        self._eligible_initial_tx_on_disconnect: set[str] = set()
        self._pending_button_macs: set[str] = set()
        self._selected_initial_tx_mac: str | None = None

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

    def handle_signal(self, mac: str) -> None:
        if not self._home_id:
            return

        mac = mac.strip().upper()
        if not mac:
            return

        if not self._active and mac in self._assigned.values():
            self._pending_button_macs.add(mac)
            if (
                mac in self._eligible_initial_tx
                or mac in self._eligible_initial_tx_on_disconnect
            ):
                self._active = False
                self._selected_initial_tx_mac = mac
                self._pending_button_macs.clear()
                self._eligible_initial_tx_on_disconnect.discard(mac)
                save_initial_tx(self._home_id, mac)
                self._role_controller.set_role(mac, NodeRole.TX, persistent=True)
                log.info("initial TX selected: esp_num=%d mac=%s", self._find_esp_num(mac), mac)
            else:
                log.info(
                    "button event received from paired mac=%s - waiting for RX restore before initial TX selection",
                    mac,
                )
            return

        self._pending_button_macs.add(mac)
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

        # After pairing is complete, a paired RX can still become initial TX
        # when the button event arrived slightly before RX restore was observed.
        if (
            not self._active
            and self._selected_initial_tx_mac is None
            and mac in self._assigned.values()
            and (
                mac in self._eligible_initial_tx
                or mac in self._eligible_initial_tx_on_disconnect
            )
            and mac in self._pending_button_macs
        ):
            self._selected_initial_tx_mac = mac
            self._pending_button_macs.clear()
            self._eligible_initial_tx_on_disconnect.discard(mac)
            save_initial_tx(self._home_id, mac)
            self._role_controller.set_role(mac, NodeRole.TX, persistent=True)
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
            self._pending_button_macs.add(mac)

        if mac not in self._pending_button_macs:
            return

        if self._active:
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
        self._pending_button_macs.discard(mac)
        log.info("paired esp_num=%d -> mac=%s", esp_num, mac)
        self._role_controller.set_role(mac, NodeRole.RX, persistent=True)
        save_pairing(self._home_id, self._assigned)
        self._eligible_initial_tx.discard(mac)
        log.info(
            "pairing progress (%s): %d node(s) paired - wait for RX restore, then press a new ESP button to continue or press a restored ESP again to select initial TX",
            self._home_id,
            len(self._assigned),
        )

    def _find_esp_num(self, mac: str) -> int:
        for esp_num, saved_mac in self._assigned.items():
            if saved_mac == mac:
                return esp_num
        return -1
