import logging

from core.state import Mode

# 라즈베리파이 5 및 최신 Ubuntu 환경을 위한 표준 라이브러리 활용
try:
    from gpiozero import OutputDevice
except ImportError:
    OutputDevice = None

log = logging.getLogger(__name__)


class RelayController:
    def __init__(self, gpio_pin: int = 23, active_high: bool = True) -> None:
        self._gpio_pin = gpio_pin
        self._active_high = active_high
        self._device = None
        self._enabled = False

    def setup(self) -> None:
        """GPIO 핀 초기화 (gpiozero 사용)"""
        if OutputDevice is None:
            log.warning(
                "Relay disabled: 'gpiozero' library not found. "
                "Please run 'pip install gpiozero lgpio' in your venv."
            )
            return

        try:
            # gpiozero는 내부적으로 SOC base address를 자동으로 탐지하여
            # 기존 RPi.GPIO에서 발생하던 RuntimeError를 방지합니다.
            self._device = OutputDevice(
                self._gpio_pin,
                active_high=self._active_high,
                initial_value=False,
            )
            self._enabled = True
            log.info(
                "Relay ready on GPIO%d using gpiozero (lgpio backend)",
                self._gpio_pin,
            )
            self.set_mode(Mode.IDLE)
        except Exception as exc:
            log.warning(
                "Relay setup failed on GPIO%d: %s", self._gpio_pin, exc
            )

    def set_mode(self, mode: str) -> None:
        """시스템 모드에 따른 릴레이 상태 제어"""
        if not self._enabled or not self._device:
            return

        # FIRE, RESCUE, BASELINE_LEARNING 모드일 때 릴레이 활성화
        active = mode in (Mode.FIRE, Mode.RESCUE, Mode.BASELINE_LEARNING)

        if active:
            self._device.on()
        else:
            self._device.off()

        log.info(
            "Relay GPIO%d -> %s (System Mode: %s)",
            self._gpio_pin,
            "ON" if active else "OFF",
            mode,
        )

    def close_contact(self) -> None:
        log.info(
            "close_contact requested: enabled=%s device_present=%s",
            self._enabled,
            self._device is not None,
        )
        if not self._enabled or not self._device:
            log.warning("close_contact skipped: relay not ready")
            return
        try:
            self._device.off()
        except Exception:
            log.exception("Relay GPIO%d off() failed", self._gpio_pin)
            raise
        log.info("Relay GPIO%d -> OFF (contact closed)", self._gpio_pin)

    def open_contact(self) -> None:
        log.info(
            "open_contact requested: enabled=%s device_present=%s",
            self._enabled,
            self._device is not None,
        )
        if not self._enabled or not self._device:
            log.warning("open_contact skipped: relay not ready")
            return
        try:
            self._device.on()
        except Exception:
            log.exception("Relay GPIO%d on() failed", self._gpio_pin)
            raise
        log.info("Relay GPIO%d -> ON (contact open)", self._gpio_pin)

    def cleanup(self) -> None:
        """프로그램 종료 시 자원 해제"""
        if self._enabled and self._device:
            self._device.close()
            self._enabled = False
            log.info("Relay GPIO%d cleanup complete.", self._gpio_pin)
