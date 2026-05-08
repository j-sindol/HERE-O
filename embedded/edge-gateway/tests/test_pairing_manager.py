from pathlib import Path
import os
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

if not hasattr(os, "geteuid"):
    os.geteuid = lambda: 1000  # type: ignore[attr-defined]

os.environ.setdefault("STORE_DIR", str(ROOT / ".test-store"))
os.environ.setdefault("DEVICE_SERIAL", "RPI-TEST")

from nodes.node_registry import NodeRole
from nodes.pairing_manager import PairingManager


class StubRegistry:
    def __init__(self) -> None:
        self.assigned: dict[str, int] = {}

    def assign_esp_num(self, mac: str, esp_num: int) -> None:
        self.assigned[mac] = esp_num


class StubRoleController:
    def __init__(self) -> None:
        self.calls: list[tuple[str, NodeRole, bool]] = []

    def set_role(self, mac: str, role: NodeRole, persistent: bool = True) -> None:
        self.calls.append((mac, role, persistent))

    def observe_role(self, mac: str, role: NodeRole) -> None:
        return


class PairingManagerTests(unittest.TestCase):
    @patch("nodes.pairing_manager.save_pairing", lambda *_args, **_kwargs: None)
    def test_pair_tx_node_clears_pending_button_event_without_crashing(self) -> None:
        registry = StubRegistry()
        role_controller = StubRoleController()
        manager = PairingManager(registry, role_controller)
        manager._home_id = "home-1"
        manager._active = True
        manager._pending_button_macs["AA:BB:CC:DD:EE:FF"] = 123.0

        manager.handle_hello("AA:BB:CC:DD:EE:FF", NodeRole.TX)

        self.assertEqual(manager._assigned, {1: "AA:BB:CC:DD:EE:FF"})
        self.assertNotIn("AA:BB:CC:DD:EE:FF", manager._pending_button_macs)
        self.assertEqual(registry.assigned["AA:BB:CC:DD:EE:FF"], 1)
        self.assertEqual(
            role_controller.calls,
            [("AA:BB:CC:DD:EE:FF", NodeRole.RX, True)],
        )


if __name__ == "__main__":
    unittest.main()
