import asyncio
import logging

from core.config import BASELINE_DURATION_PER_TX_S
from core.state import State

log = logging.getLogger(__name__)


class BaselineSessionController:
    def __init__(self, state: State):
        self._state = state

    async def run(self) -> None:
        tx_count = max(len(self._state._baseline_tx_order), 1)
        total_duration_s = tx_count * BASELINE_DURATION_PER_TX_S
        log.info(
            "baseline session timer started: tx_count=%d total_duration=%.1fs",
            tx_count,
            total_duration_s,
        )
        await asyncio.sleep(total_duration_s)
        log.info("baseline session timer elapsed")
