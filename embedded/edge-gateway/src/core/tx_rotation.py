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
        self._current_tx_frames = 0

    def reset(self) -> None:
        self._current_tx_mac = None
        self._current_tx_frames = 0

    def observe_frame(self, tx_esp_num: int) -> None:
        if TX_ROTATION_FRAME_THRESHOLD <= 0 or not self._state.rotates_tx:
            return
        if self._role_controller.is_switch_in_progress():
            log.info("observe_frame: switch in progress, skipping (tx_esp=%s)", tx_esp_num)
            return

        current_tx = self._registry.get_tx()
        if current_tx is None or current_tx.esp_num is None:
            log.warning("observe_frame: no TX in registry (tx_esp=%s)", tx_esp_num)
            return
        if current_tx.esp_num != tx_esp_num:
            log.info(
                "observe_frame: esp_num mismatch registry=%s frame=%s",
                current_tx.esp_num,
                tx_esp_num,
            )
            return

        if current_tx.mac != self._current_tx_mac:
            self._current_tx_mac = current_tx.mac
            self._current_tx_frames = 0

        self._current_tx_frames += 1
        if self._current_tx_frames % 20 == 0:
            log.info(
                "observe_frame: frames=%d/%d tx=%s",
                self._current_tx_frames,
                TX_ROTATION_FRAME_THRESHOLD,
                current_tx.mac,
            )
        if self._current_tx_frames < TX_ROTATION_FRAME_THRESHOLD:
            return

        rotated_to = self._role_controller.rotate_tx()
        if rotated_to is not None:
            log.info(
                "frame-based TX rotation triggered: tx=%s frames=%d threshold=%d",
                current_tx.mac,
                self._current_tx_frames,
                TX_ROTATION_FRAME_THRESHOLD,
            )
            self.reset()
        else:
            log.warning(
                "observe_frame: rotate_tx returned None at frames=%d tx=%s",
                self._current_tx_frames,
                current_tx.mac,
            )
