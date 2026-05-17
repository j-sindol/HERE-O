import json
import sys
import unittest
from dataclasses import dataclass
from pathlib import Path


SRC_DIR = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

import nodes.role_controller as role_controller_module
from nodes.node_registry import NodeRole
from nodes.role_controller import RoleController


@dataclass
class FakeNode:
    ip: str
    mac: str
    role: NodeRole
    esp_num: int


class FakeRegistry:
    def __init__(self, nodes):
        self.nodes = nodes

    def alive_nodes(self, _timeout):
        return self.nodes

    def get_tx(self):
        return next((node for node in self.nodes if node.role == NodeRole.TX), None)

    def set_role(self, mac, role):
        for node in self.nodes:
            if node.mac == mac:
                node.role = role


class FakeState:
    is_scanning = True
    baseline_current_tx_mac = None

    def observe_baseline_tx(self, _mac):
        pass


class FakeSocket:
    def __init__(self):
        self.sent = []

    def setsockopt(self, *_args):
        pass

    def sendto(self, payload, target):
        self.sent.append((json.loads(payload.decode("utf-8")), target))


class RoleControllerTest(unittest.TestCase):
    def test_rotate_tx_preserves_switch_role_payload_and_tracks_single_tx_locally(self):
        nodes = [
            FakeNode("192.168.0.101", "AA:AA:AA:AA:AA:01", NodeRole.TX, 1),
            FakeNode("192.168.0.102", "AA:AA:AA:AA:AA:02", NodeRole.RX, 2),
            FakeNode("192.168.0.103", "AA:AA:AA:AA:AA:03", NodeRole.RX, 3),
        ]
        controller = RoleController(FakeRegistry(nodes), FakeState())
        fake_socket = FakeSocket()
        controller._sock.close()
        controller._sock = fake_socket

        rotated = controller.rotate_tx()

        self.assertEqual(rotated, "AA:AA:AA:AA:AA:02")
        payloads = [payload for payload, _target in fake_socket.sent]
        switch_payloads = [payload for payload in payloads if payload["cmd"] == "SWITCH_ROLE"]
        self.assertEqual(len(switch_payloads), 1)
        self.assertEqual(switch_payloads[0]["current_tx_mac"], "AA:AA:AA:AA:AA:02")
        self.assertEqual(
            switch_payloads[0]["current_rx_macs"],
            ["AA:AA:AA:AA:AA:01", "AA:AA:AA:AA:AA:03"],
        )
        self.assertEqual(
            [(node.mac, node.role) for node in nodes],
            [
                ("AA:AA:AA:AA:AA:01", NodeRole.RX),
                ("AA:AA:AA:AA:AA:02", NodeRole.TX),
                ("AA:AA:AA:AA:AA:03", NodeRole.RX),
            ],
        )

    def test_rotate_tx_can_continue_after_target_tx_csi_from_any_rx(self):
        nodes = [
            FakeNode("192.168.0.101", "AA:AA:AA:AA:AA:01", NodeRole.TX, 1),
            FakeNode("192.168.0.102", "AA:AA:AA:AA:AA:02", NodeRole.RX, 2),
            FakeNode("192.168.0.103", "AA:AA:AA:AA:AA:03", NodeRole.RX, 3),
        ]
        controller = RoleController(FakeRegistry(nodes), FakeState())
        fake_socket = FakeSocket()
        controller._sock.close()
        controller._sock = fake_socket

        first_tx = controller.rotate_tx()
        controller.observe_csi("AA:AA:AA:AA:AA:01", first_tx)

        second_tx = controller.rotate_tx()

        self.assertEqual(second_tx, "AA:AA:AA:AA:AA:03")


if __name__ == "__main__":
    unittest.main()
