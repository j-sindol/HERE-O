import sys
import unittest
from pathlib import Path


SRC_DIR = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

from nodes.node_discovery import NodeDiscovery
from nodes.node_registry import NodeRegistry, NodeRole


class NodeDiscoveryTest(unittest.TestCase):
    def test_ready_for_tx_is_parsed_without_registering_as_hello(self):
        seen_ready = []
        seen_hello = []
        registry = NodeRegistry()
        discovery = NodeDiscovery(
            registry,
            on_hello=lambda mac, role: seen_hello.append((mac, role)),
            on_ready=lambda switch_id, rx_mac, tx_mac: seen_ready.append((switch_id, rx_mac, tx_mac)),
        )

        msg = NodeDiscovery._parse(
            '{"type":"READY_FOR_TX","switch_id":17,"mac":"aa:aa:aa:aa:aa:01","tx_mac":"bb:bb:bb:bb:bb:02"}',
            "192.168.0.101",
        )
        discovery._handle_message(msg)

        self.assertEqual(seen_ready, [(17, "AA:AA:AA:AA:AA:01", "BB:BB:BB:BB:BB:02")])
        self.assertEqual(seen_hello, [])
        self.assertEqual(registry.all_nodes(), [])

    def test_hello_still_registers_node(self):
        registry = NodeRegistry()
        discovery = NodeDiscovery(registry)

        msg = NodeDiscovery._parse(
            '{"type":"HELLO","mac":"aa:aa:aa:aa:aa:01","role":"TX"}',
            "192.168.0.101",
        )
        discovery._handle_message(msg)

        nodes = registry.all_nodes()
        self.assertEqual(len(nodes), 1)
        self.assertEqual(nodes[0].mac, "AA:AA:AA:AA:AA:01")
        self.assertEqual(nodes[0].role, NodeRole.TX)


if __name__ == "__main__":
    unittest.main()
