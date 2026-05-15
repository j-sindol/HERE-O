import asyncio
from enum import Enum


class Mode(str, Enum):
    IDLE              = "IDLE"
    FIRE              = "FIRE"
    RESCUE            = "RESCUE"
    BASELINE_LEARNING = "BASELINE_LEARNING"


_VALID = {
    ("START_SCAN", "FIRE"),
    ("START_SCAN", "RESCUE"),
    ("START_SCAN", "BASELINE_LEARNING"),
    ("STOP_SCAN",  "IDLE"),
}


class State:
    def __init__(self):
        self.home_id: str | None = None
        self.mode: Mode = Mode.IDLE
        self._home_event = asyncio.Event()
        self._baseline_trigger: str = "INSTALL"
        self._baseline_tx_order: list[str] = []
        self._baseline_current_tx_mac: str | None = None
        self._baseline_cycle_index: int = 1

    def set_home_id(self, home_id: str):
        self.home_id = home_id
        self._home_event.set()

    async def wait_home_id(self):
        await self._home_event.wait()

    def transition(self, command: str, mode: str) -> bool:
        if (command, mode) not in _VALID:
            return False
        self.mode = Mode(mode)
        if self.mode == Mode.IDLE:
            self.reset_baseline_cycle()
        return True

    def set_baseline_trigger(self, trigger: str | None) -> None:
        normalized = str(trigger or "").strip().upper()
        self._baseline_trigger = normalized or "INSTALL"

    @property
    def is_scanning(self) -> bool:
        return self.mode in (Mode.FIRE, Mode.RESCUE, Mode.BASELINE_LEARNING)

    @property
    def collects_csi(self) -> bool:
        return self.is_scanning

    @property
    def publishes_live_state(self) -> bool:
        return self.is_scanning

    @property
    def rotates_tx(self) -> bool:
        return self.mode in (Mode.FIRE, Mode.RESCUE, Mode.BASELINE_LEARNING)

    def reset_baseline_cycle(self) -> None:
        self._baseline_tx_order = []
        self._baseline_current_tx_mac = None
        self._baseline_cycle_index = 1

    def begin_baseline_cycle(self, tx_order: list[str], initial_tx_mac: str | None) -> None:
        self._baseline_tx_order = [mac.strip().upper() for mac in tx_order]
        self._baseline_current_tx_mac = initial_tx_mac.strip().upper() if initial_tx_mac else None
        self._baseline_cycle_index = 1

    def observe_baseline_tx(self, tx_mac: str) -> None:
        if self.mode != Mode.BASELINE_LEARNING:
            return
        tx_mac = tx_mac.strip().upper()
        if not self._baseline_tx_order:
            self._baseline_current_tx_mac = tx_mac
            return

        if self._baseline_current_tx_mac is None:
            self._baseline_current_tx_mac = tx_mac
            return

        if tx_mac == self._baseline_current_tx_mac:
            return

        try:
            prev_idx = self._baseline_tx_order.index(self._baseline_current_tx_mac)
            next_idx = self._baseline_tx_order.index(tx_mac)
        except ValueError:
            self._baseline_current_tx_mac = tx_mac
            return

        if prev_idx == len(self._baseline_tx_order) - 1 and next_idx == 0:
            self._baseline_cycle_index += 1

        self._baseline_current_tx_mac = tx_mac

    @property
    def baseline_cycle_index(self) -> int:
        return self._baseline_cycle_index

    @property
    def baseline_current_tx_mac(self) -> str | None:
        return self._baseline_current_tx_mac

    @property
    def baseline_trigger(self) -> str:
        return self._baseline_trigger
