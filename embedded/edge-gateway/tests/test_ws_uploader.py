from pathlib import Path
import asyncio
import os
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

os.environ.setdefault("STORE_DIR", str(ROOT / ".test-store"))
os.environ.setdefault("DEVICE_SERIAL", "RPI-TEST")

from core.state import State
from uplink.ws_uploader import BaselineUploader


class StubRegistry:
    pass


class BaselineUploaderTests(unittest.TestCase):
    def test_initial_frame_wait_uses_short_timeout_independent_of_duration(self) -> None:
        async def run_case() -> tuple[dict | None, float]:
            uploader = BaselineUploader(State(), StubRegistry())
            uploader._duration_s = 3600.0
            uploader._first_frame_timeout_s = 0.02
            queue: asyncio.Queue = asyncio.Queue()
            started = time.monotonic()
            result = await uploader._await_initial_frame(queue)
            return result, time.monotonic() - started

        result, elapsed = asyncio.run(run_case())

        self.assertIsNone(result)
        self.assertLess(elapsed, 0.2)


if __name__ == "__main__":
    unittest.main()
