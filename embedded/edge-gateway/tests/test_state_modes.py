from pathlib import Path
import os
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

os.environ.setdefault("STORE_DIR", str(ROOT / ".test-store"))
os.environ.setdefault("DEVICE_SERIAL", "RPI-TEST")

from core.state import Mode, State


class StateModeTests(unittest.TestCase):
    def test_baseline_collects_csi_and_publishes_live_state(self) -> None:
        state = State()
        self.assertTrue(state.transition("START_SCAN", Mode.BASELINE_LEARNING))

        self.assertTrue(state.is_scanning)
        self.assertTrue(state.collects_csi)
        self.assertTrue(state.publishes_live_state)

    def test_fire_and_rescue_remain_operational_scanning_modes(self) -> None:
        for mode in (Mode.FIRE, Mode.RESCUE):
            state = State()
            self.assertTrue(state.transition("START_SCAN", mode))

            self.assertTrue(state.is_scanning)
            self.assertTrue(state.collects_csi)
            self.assertTrue(state.publishes_live_state)


if __name__ == "__main__":
    unittest.main()
