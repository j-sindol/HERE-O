import logging
import threading
from enum import Enum
from typing import Callable, Optional

logger = logging.getLogger(__name__)


class GatewayMode(Enum):
    IDLE               = "IDLE"
    FIRE               = "FIRE"
    RESCUE             = "RESCUE"
    BASELINE_LEARNING  = "BASELINE_LEARNING"


ModeChangeCallback = Callable[[GatewayMode, GatewayMode], None]  # (old, new)


class ModeManager:
    """Tracks the RPi operating mode driven by control/system MQTT commands.

    Valid transitions from control/system:
      START_SCAN + FIRE              -> FIRE
      START_SCAN + RESCUE            -> RESCUE
      START_SCAN + BASELINE_LEARNING -> BASELINE_LEARNING
      STOP_SCAN  + IDLE              -> IDLE
    """

    def __init__(self) -> None:
        self._mode = GatewayMode.IDLE
        self._lock = threading.Lock()
        self._callback: Optional[ModeChangeCallback] = None

    def set_callback(self, cb: ModeChangeCallback) -> None:
        self._callback = cb

    def on_control_system(self, payload: dict) -> None:
        command = payload.get("command", "")
        mode_str = payload.get("mode", "")

        new_mode = {
            ("START_SCAN", "FIRE"):               GatewayMode.FIRE,
            ("START_SCAN", "RESCUE"):             GatewayMode.RESCUE,
            ("START_SCAN", "BASELINE_LEARNING"):  GatewayMode.BASELINE_LEARNING,
            ("STOP_SCAN",  "IDLE"):               GatewayMode.IDLE,
        }.get((command, mode_str))

        if new_mode is None:
            logger.warning("control/system: invalid combination cmd=%r mode=%r", command, mode_str)
            return

        with self._lock:
            old = self._mode
            if old == new_mode:
                return
            self._mode = new_mode

        logger.info("mode: %s -> %s", old.value, new_mode.value)
        if self._callback:
            self._callback(old, new_mode)

    def get_mode(self) -> GatewayMode:
        with self._lock:
            return self._mode

    def is_scanning(self) -> bool:
        return self.get_mode() in (GatewayMode.FIRE, GatewayMode.RESCUE)

    def set_mode(self, new_mode: GatewayMode) -> None:
        with self._lock:
            old = self._mode
            if old == new_mode:
                return
            self._mode = new_mode

        logger.info("mode: %s -> %s", old.value, new_mode.value)
        if self._callback:
            self._callback(old, new_mode)
