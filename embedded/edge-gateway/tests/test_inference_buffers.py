from pathlib import Path
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from pipeline.inference import InferenceEngine


class InferenceBufferTests(unittest.TestCase):
    def test_active_buffers_excludes_stale_links(self) -> None:
        engine = InferenceEngine()
        raw_csi = [1, 0] * 64

        engine.push(1, 2, raw_csi, timestamp_ms=1)
        self.assertEqual(engine.active_buffers(max_age_ms=1), {})

        engine.push(2, 3, raw_csi, timestamp_ms=int(time.time() * 1000))
        self.assertEqual(set(engine.active_buffers(max_age_ms=1000)), {(2, 3)})

    def test_reset_clears_buffers_and_frame_count(self) -> None:
        engine = InferenceEngine()

        engine.push(1, 2, [1, 0] * 64)
        self.assertEqual(engine.frames_seen(), 1)

        engine.reset()

        self.assertEqual(engine.frames_seen(), 0)
        self.assertEqual(engine.active_buffers(), {})


if __name__ == "__main__":
    unittest.main()
