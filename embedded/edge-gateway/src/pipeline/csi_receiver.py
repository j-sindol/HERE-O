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
        record_queue: asyncio.Queue,
        on_resolved_frame=None,
    ):
        self._tracker = node_tracker
        self._registry = registry
        self._engine = engine
        self._state = state
        self._ws_queue = ws_queue
        self._record_queue = record_queue
        self._on_resolved_frame = on_resolved_frame

    def datagram_received(self, data: bytes, addr):
        try:
            frame = json.loads(data)
        except json.JSONDecodeError:
            return

        tx = str(frame.get("tx_mac", "")).strip().upper()
        rx = str(frame.get("rx_mac", "")).strip().upper()
        csi = frame.get("raw_csi")

        if not tx or not rx or not csi:
            return

        tx_esp = self._registry.resolve_esp_num(tx)
        rx_esp = self._registry.resolve_esp_num(rx)
        if tx_esp is None or rx_esp is None:
            return

        self._tracker.update(rx_esp)
        self._engine.push(tx_esp, rx_esp, csi)
        if self._on_resolved_frame is not None:
            self._on_resolved_frame(tx_esp, rx_esp, frame)

        if self._state.mode == Mode.BASELINE_LEARNING:
            link_id = f"node_{tx_esp}_to_node_{rx_esp}"
            frame["tx_esp_num"] = tx_esp
            frame["rx_esp_num"] = rx_esp
            frame["tx_node_id"] = tx_esp
            frame["rx_node_id"] = rx_esp
            frame["link_id"] = link_id
            frame["legacy_link_id"] = f"link_{tx_esp}_to_{rx_esp}"
            frame["cycle_index"] = self._state.baseline_cycle_index
            frame["cycle_tx_mac"] = self._state.baseline_current_tx_mac or tx
            try:
                self._ws_queue.put_nowait(frame)
            except asyncio.QueueFull:
                log.debug("ws_queue full - frame dropped")
            try:
                self._record_queue.put_nowait(frame.copy())
            except asyncio.QueueFull:
                log.debug("record_queue full - frame dropped")

    def error_received(self, exc):
        log.error("UDP error: %s", exc)


async def start_csi_receiver(
    node_tracker: NodeTracker,
    registry: NodeRegistry,
    engine: InferenceEngine,
    state: State,
    ws_queue: asyncio.Queue,
    record_queue: asyncio.Queue,
    on_resolved_frame=None,
):
    loop = asyncio.get_running_loop()
    await loop.create_datagram_endpoint(
        lambda: _CsiProtocol(
            node_tracker,
            registry,
            engine,
            state,
            ws_queue,
            record_queue,
            on_resolved_frame=on_resolved_frame,
        ),
        local_addr=("0.0.0.0", CSI_UDP_PORT),
    )
    log.info("CSI receiver on UDP %d", CSI_UDP_PORT)
