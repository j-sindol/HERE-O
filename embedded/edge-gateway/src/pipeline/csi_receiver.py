import asyncio
import json
import logging

from core.config import CSI_UDP_PORT, DEVICE_SERIAL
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
        frame_grouper=None,
        on_csi_rx=None,
    ):
        self._tracker = node_tracker
        self._registry = registry
        self._engine = engine
        self._state = state
        self._ws_queue = ws_queue
        self._record_queue = record_queue
        self._frame_grouper = frame_grouper
        self._on_csi_rx = on_csi_rx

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

        # device_serial 소속 검증: onboarding 이후 uplink는 반드시 포함
        ds = str(frame.get("device_serial", "")).strip()
        if ds and ds.lower() != DEVICE_SERIAL.lower():
            log.debug("CSI rejected: device_serial mismatch (got=%s)", ds)
            return

        # sequence 없는 uplink는 v2 기준 거부
        sequence = frame.get("sequence")
        if sequence is None:
            log.debug("CSI rejected: missing sequence field (tx=%s rx=%s)", tx, rx)
            return

        tx_esp = self._registry.resolve_esp_num(tx)
        rx_esp = self._registry.resolve_esp_num(rx)
        if tx_esp is None or rx_esp is None:
            return

        self._tracker.update(rx_esp)
        log.info("CSI rx: tx_esp=%d rx_esp=%d len=%d seq=%s", tx_esp, rx_esp, len(csi), sequence)  # 추가

        if self._on_csi_rx is not None:
            self._on_csi_rx(rx, tx)

        self._engine.push(tx_esp, rx_esp, csi)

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
    frame_grouper=None,
    on_csi_rx=None,
):
    loop = asyncio.get_running_loop()
    await loop.create_datagram_endpoint(
        lambda: _CsiProtocol(
            node_tracker, registry, engine, state, ws_queue, record_queue, frame_grouper, on_csi_rx
        ),
        local_addr=("0.0.0.0", CSI_UDP_PORT),
    )
    log.info("CSI receiver on UDP %d", CSI_UDP_PORT)
