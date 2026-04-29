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

    def set_home_id(self, home_id: str):
        self.home_id = home_id
        self._home_event.set()

    async def wait_home_id(self):
        await self._home_event.wait()

    def transition(self, command: str, mode: str) -> bool:
        if (command, mode) not in _VALID:
            return False
        self.mode = Mode(mode)
        return True

    @property
    def is_scanning(self) -> bool:
        return self.mode in (Mode.FIRE, Mode.RESCUE)
