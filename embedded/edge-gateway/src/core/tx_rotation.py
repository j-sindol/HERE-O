import logging

from core.config import TX_ROTATION_FRAME_THRESHOLD
from core.state import State
from nodes.node_registry import NodeRegistry
from nodes.role_controller import RoleController

log = logging.getLogger(__name__)


class FrameRotationController:
    def __init__(self, state: State, registry: NodeRegistry, role_controller: RoleController):
        self._state = state
        self._registry = registry
        self._role_controller = role_controller
        self._current_tx_mac: str | None = None
        self._current_tx_cycles = 0
        self._seen_rx_esp_nums: set[int] = set()

    def reset(self) -> None:
        self._current_tx_mac = None
        self._current_tx_cycles = 0
        self._seen_rx_esp_nums.clear()

    def observe_frame(self, tx_esp_num: int, rx_esp_num: int) -> None:
        if TX_ROTATION_FRAME_THRESHOLD <= 0 or not self._state.rotates_tx:
            return
        if self._role_controller.is_switch_in_progress():
            return

        current_tx = self._registry.get_tx()
        if current_tx is None or current_tx.esp_num is None:
            log.info("frame-rotation skip: no current TX in registry")
            return
        if current_tx.esp_num != tx_esp_num:
            log.info(
                "frame-rotation skip: frame tx_esp=%s does not match current tx_esp=%s",
                tx_esp_num,
                current_tx.esp_num,
            )
            return

        if current_tx.mac != self._current_tx_mac:
            self._current_tx_mac = current_tx.mac
            self._current_tx_cycles = 0
            self._seen_rx_esp_nums.clear()
            log.info("frame-rotation tracking new TX: mac=%s esp_num=%s", current_tx.mac, current_tx.esp_num)

        expected_rx_esp_nums = {
            node.esp_num
            for node in self._registry.alive_nodes()
            if node.esp_num is not None and node.mac != current_tx.mac
        }
        if not expected_rx_esp_nums:
            log.info("frame-rotation skip: no alive RX nodes for current TX=%s", current_tx.mac)
            return

        self._seen_rx_esp_nums.add(rx_esp_num)
        log.info(
            "frame-rotation progress: tx=%s rx=%s seen=%s expected=%s",
            current_tx.mac,
            rx_esp_num,
            sorted(self._seen_rx_esp_nums),
            sorted(expected_rx_esp_nums),
        )
        if not expected_rx_esp_nums.issubset(self._seen_rx_esp_nums):
            return

        self._current_tx_cycles += 1
        self._seen_rx_esp_nums.clear()
        log.info(
            "frame-rotation cycle complete: tx=%s cycles=%d threshold=%d",
            current_tx.mac,
            self._current_tx_cycles,
            TX_ROTATION_FRAME_THRESHOLD,
        )
        if self._current_tx_cycles < TX_ROTATION_FRAME_THRESHOLD:
            return

        rotated_to = self._role_controller.rotate_tx()
        if rotated_to is not None:
            log.info(
                "frame-based TX rotation triggered: tx=%s cycles=%d threshold=%d rx_count=%d",
                current_tx.mac,
                self._current_tx_cycles,
                TX_ROTATION_FRAME_THRESHOLD,
                len(expected_rx_esp_nums),
            )
            self.reset()
