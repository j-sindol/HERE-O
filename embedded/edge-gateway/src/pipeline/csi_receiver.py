import asyncio
import json
import logging

from core.config import CSI_UDP_PORT
from core.state import Mode, State
from nodes.node_registry import NodeRegistry
from nodes.node_tracker import NodeTracker
from pipeline.inference import InferenceEngine

log = logging.getLogger(__name__)


class _CsiProtocol(asyncio.DatagramProtocol):
    def __init__(
        self,
        node_tracker: NodeTracker,
        registry: NodeRegistry,
        engine: InferenceEngine,
        state: State,
        ws_queue: asyncio.Queue,
    ):
        self._tracker = node_tracker
        self._registry = registry
        self._engine = engine
        self._state = state
        self._ws_queue = ws_queue

    def datagram_received(self, data: bytes, addr):
        try:
            frame = json.loads(data)
        except json.JSONDecodeError:
            return

        tx = frame.get("tx_node_id")
        rx = frame.get("rx_node_id")
        csi = frame.get("raw_csi")

        if tx is None or rx is None or not csi:
            return

        tx_esp = self._registry.resolve_esp_num(int(tx))
        rx_esp = self._registry.resolve_esp_num(int(rx))

        self._tracker.update(rx_esp)
        self._engine.push(tx_esp, rx_esp, csi)

        if self._state.mode == Mode.BASELINE_LEARNING:
            frame["tx_node_id"] = tx_esp
            frame["rx_node_id"] = rx_esp
            try:
                self._ws_queue.put_nowait(frame)
            except asyncio.QueueFull:
                log.debug("ws_queue full - frame dropped")

    def error_received(self, exc):
        log.error("UDP error: %s", exc)


async def start_csi_receiver(
    node_tracker: NodeTracker,
    registry: NodeRegistry,
    engine: InferenceEngine,
    state: State,
    ws_queue: asyncio.Queue,
):
    loop = asyncio.get_running_loop()
    await loop.create_datagram_endpoint(
        lambda: _CsiProtocol(node_tracker, registry, engine, state, ws_queue),
        local_addr=("0.0.0.0", CSI_UDP_PORT),
    )
    log.info("CSI receiver on UDP %d", CSI_UDP_PORT)
