import logging
import os
from pathlib import Path

from core.state import Mode

log = logging.getLogger(__name__)

_GPIO_BASE = Path("/sys/class/gpio")


class RelayController:
    def __init__(self, gpio_pin: int = 23, active_high: bool = True) -> None:
        self._gpio_pin = gpio_pin
        self._active_high = active_high
        self._gpio_dir = _GPIO_BASE / f"gpio{gpio_pin}"
        self._value_path = self._gpio_dir / "value"
        self._enabled = False

    def setup(self) -> None:
        if os.name != "posix":
            log.warning("relay disabled: non-posix environment")
            return

        try:
            if not self._gpio_dir.exists():
                (_GPIO_BASE / "export").write_text(f"{self._gpio_pin}", encoding="utf-8")
            (_GPIO_BASE / f"gpio{self._gpio_pin}" / "direction").write_text("out", encoding="utf-8")
            self._enabled = True
            self.set_mode(Mode.IDLE)
            log.info("relay ready on GPIO%d", self._gpio_pin)
        except OSError as exc:
            log.warning("relay disabled on GPIO%d: %s", self._gpio_pin, exc)

    def set_mode(self, mode: str) -> None:
        if not self._enabled:
            return
        active = mode in (Mode.FIRE, Mode.RESCUE, Mode.BASELINE_LEARNING)
        self._write(active)

    def cleanup(self) -> None:
        if not self._enabled:
            return
        try:
            self._write(False)
        except OSError:
            pass

    def _write(self, active: bool) -> None:
        level = "1" if active == self._active_high else "0"
        self._value_path.write_text(level, encoding="utf-8")
        log.info("relay GPIO%d -> %s", self._gpio_pin, "ON" if active else "OFF")
