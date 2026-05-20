from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from pipeline.occupancy_stabilizer import OccupancyStabilizer


class OccupancyStabilizerTests(unittest.TestCase):
    def test_empty_votes_stabilize_none(self) -> None:
        stabilizer = OccupancyStabilizer(window_size=3, empty_min_votes=2)

        first = stabilizer.update({"person_count": 0, "status": "NONE", "location_zone": []}, mode="RESCUE")
        second = stabilizer.update({"person_count": 0, "status": "NONE", "location_zone": []}, mode="RESCUE")

        self.assertEqual(first["phase"], "warmup_empty")
        self.assertEqual(second["phase"], "stable_empty")
        self.assertEqual(second["stabilized"]["person_count"], 0)
        self.assertEqual(second["stabilized"]["status"], "NONE")

    def test_occupied_votes_average_location(self) -> None:
        stabilizer = OccupancyStabilizer(window_size=3, occupied_min_votes=2)

        stabilizer.update(
            {"person_count": 1, "status": "WEAK", "location_zone": [{"x": 0.2, "y": 0.4}]},
            mode="FIRE",
        )
        result = stabilizer.update(
            {"person_count": 1, "status": "STABLE", "location_zone": [{"x": 0.4, "y": 0.6}]},
            mode="FIRE",
        )

        self.assertEqual(result["phase"], "stable_occupied")
        self.assertEqual(result["stabilized"]["person_count"], 1)
        self.assertEqual(result["stabilized"]["status"], "STABLE")
        self.assertEqual(result["stabilized"]["location_zone"], [{"x": 0.3, "y": 0.5}])


if __name__ == "__main__":
    unittest.main()
