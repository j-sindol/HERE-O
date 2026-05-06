import asyncio
import json
import logging

from core.config import CSI_STATS_LOG_INTERVAL_S, CSI_UDP_PORT, DEVICE_SERIAL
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
        frame_grouper=None,
        breathing_engine=None,
        breathing_queue: asyncio.Queue | None = None,
    ):
        self._tracker = node_tracker
        self._registry = registry
        self._engine = engine
        self._state = state
        self._ws_queue = ws_queue
        self._frame_grouper = frame_grouper
        self._breathing_engine = breathing_engine
        self._breathing_queue = breathing_queue
        self._received_frames = 0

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

        ds = str(frame.get("device_serial", "")).strip()
        if ds and ds.lower() != DEVICE_SERIAL.lower():
            log.debug("CSI rejected: device_serial mismatch (got=%s)", ds)
            return

        sequence = frame.get("sequence")
        if sequence is None:
            log.debug("CSI rejected: missing sequence field (tx=%s rx=%s)", tx, rx)
            return

        tx_esp = self._registry.resolve_esp_num(tx)
        rx_esp = self._registry.resolve_esp_num(rx)
        if tx_esp is None or rx_esp is None:
            return

        self._received_frames += 1
        self._tracker.update(rx_esp)
        log.debug("CSI rx: tx_esp=%d rx_esp=%d len=%d seq=%s", tx_esp, rx_esp, len(csi), sequence)

        self._engine.push(tx_esp, rx_esp, csi)

        if self._breathing_engine is not None:
            try:
                br = self._breathing_engine.push(frame)
                if br is not None and self._breathing_queue is not None:
                    try:
                        self._breathing_queue.put_nowait(br)
                    except asyncio.QueueFull:
                        log.debug("breathing_queue full - result dropped")
            except Exception as exc:
                log.warning("BreathingEngine.push error: %s", exc)

        if self._frame_grouper is not None:
            self._frame_grouper.push(tx, rx, int(sequence))

        if self._state.mode == Mode.BASELINE_LEARNING:
            frame["tx_esp_num"] = tx_esp
            frame["rx_esp_num"] = rx_esp
            frame["link_id"] = f"link_{tx_esp}_to_{rx_esp}"
            frame["cycle_index"] = self._state.baseline_cycle_index
            frame["cycle_tx_mac"] = self._state.baseline_current_tx_mac or tx
            try:
                self._ws_queue.put_nowait(frame)
            except asyncio.QueueFull:
                log.debug("ws_queue full - frame dropped")

    def error_received(self, exc):
        log.error("UDP error: %s", exc)

    def consume_stats(self) -> int:
        received = self._received_frames
        self._received_frames = 0
        return received


async def _csi_stats_loop(protocol: _CsiProtocol, tracker: NodeTracker):
    while True:
        await asyncio.sleep(CSI_STATS_LOG_INTERVAL_S)
        received = protocol.consume_stats()
        active_nodes = tracker.alive_nodes()
        if received == 0 and not active_nodes:
            continue
        log.info(
            "csi rx stats: interval_s=%.1f received=%d active_rx=%s",
            CSI_STATS_LOG_INTERVAL_S,
            received,
            active_nodes,
        )


async def start_csi_receiver(
    node_tracker: NodeTracker,
    registry: NodeRegistry,
    engine: InferenceEngine,
    state: State,
    ws_queue: asyncio.Queue,
    frame_grouper=None,
    breathing_engine=None,
    breathing_queue: asyncio.Queue | None = None,
):
    loop = asyncio.get_running_loop()
    _, protocol = await loop.create_datagram_endpoint(
        lambda: _CsiProtocol(
            node_tracker, registry, engine, state, ws_queue, frame_grouper,
            breathing_engine, breathing_queue,
        ),
        local_addr=("0.0.0.0", CSI_UDP_PORT),
    )
    log.info("CSI receiver on UDP %d", CSI_UDP_PORT)
    asyncio.create_task(_csi_stats_loop(protocol, node_tracker))
