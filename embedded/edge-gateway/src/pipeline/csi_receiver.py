import asyncio
import json
import logging
from collections import Counter
from datetime import datetime, timezone

from core.config import (
    BASELINE_SAMPLING_RATE_HZ,
    CSI_STATS_LOG_INTERVAL_S,
    CSI_UDP_PORT,
    DEVICE_SERIAL,
)
from core.state import Mode, State
from nodes.node_registry import NodeRegistry
from nodes.node_tracker import NodeTracker
from pipeline.inference import InferenceEngine

log = logging.getLogger(__name__)


def _now_ms() -> int:
    return int(datetime.now(tz=timezone.utc).timestamp() * 1000)


def _timestamp_to_ms(value) -> int | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return int(
            datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp() * 1000
        )
    except ValueError:
        return None


class _CsiProtocol(asyncio.DatagramProtocol):
    def __init__(
        self,
        node_tracker: NodeTracker,
        registry: NodeRegistry,
        engine: InferenceEngine,
        state: State,
        ws_queue: asyncio.Queue,
        raw_queue: asyncio.Queue | None = None,
        frame_grouper=None,
        breathing_engine=None,
        breathing_queue: asyncio.Queue | None = None,
        on_csi_rx=None,
    ):
        self._tracker = node_tracker
        self._registry = registry
        self._engine = engine
        self._state = state
        self._ws_queue = ws_queue
        self._raw_queue = raw_queue
        self._frame_grouper = frame_grouper
        self._breathing_engine = breathing_engine
        self._breathing_queue = breathing_queue
        self._on_csi_rx = on_csi_rx
        self._received_frames = 0
        self._reject_counts = Counter()
        self._accepted_by_rx = Counter()
        self._accepted_by_link = Counter()

    def _reject(self, reason: str) -> None:
        self._reject_counts[reason] += 1

    def datagram_received(self, data: bytes, addr):
        rpi_received_at_ms = _now_ms()
        try:
            frame = json.loads(data)
        except json.JSONDecodeError:
            self._reject("bad_json")
            return

        tx = str(frame.get("tx_mac", "")).strip().upper()
        rx = str(frame.get("rx_mac", "")).strip().upper()
        csi = frame.get("raw_csi")

        if not tx:
            self._reject("missing_tx_mac")
            return
        if not rx:
            self._reject("missing_rx_mac")
            return
        if not csi:
            self._reject("missing_raw_csi")
            return

        ds = str(frame.get("device_serial", "")).strip()
        if ds and ds.lower() != DEVICE_SERIAL.lower():
            self._reject("device_serial_mismatch")
            log.debug("CSI rejected: device_serial mismatch (got=%s)", ds)
            return

        sequence = frame.get("sequence")
        if sequence is None:
            self._reject("missing_sequence")
            log.debug("CSI rejected: missing sequence field (tx=%s rx=%s)", tx, rx)
            return

        tx_esp = self._registry.resolve_esp_num(tx)
        rx_esp = self._registry.resolve_esp_num(rx)
        if tx_esp is None:
            self._reject("unknown_tx_mac")
            return
        if rx_esp is None:
            self._reject("unknown_rx_mac")
            return

        esp_timestamp_ms = _timestamp_to_ms(frame.get("timestamp"))
        frame["timestamp_ms"] = esp_timestamp_ms or rpi_received_at_ms
        frame["timestamp_source"] = "esp" if esp_timestamp_ms is not None else "rpi_received"
        frame["esp_timestamp_ms"] = esp_timestamp_ms
        frame["rpi_received_at_ms"] = rpi_received_at_ms
        frame["rpi_to_esp_delta_ms"] = (
            rpi_received_at_ms - esp_timestamp_ms if esp_timestamp_ms is not None else None
        )
        frame["tx_esp_num"] = tx_esp
        frame["rx_esp_num"] = rx_esp
        frame["link_id"] = f"tx{tx_esp:02d}-rx{rx_esp:02d}"
        frame["node_id"] = DEVICE_SERIAL
        frame["fs_hz"] = float(
            frame.get("sampling_rate_hz")
            or frame.get("sample_rate_hz")
            or BASELINE_SAMPLING_RATE_HZ
        )

        self._received_frames += 1
        self._tracker.update(rx_esp)
        self._accepted_by_rx[str(rx_esp)] += 1
        self._accepted_by_link[frame["link_id"]] += 1
        log.debug("CSI rx: tx_esp=%d rx_esp=%d len=%d seq=%s", tx_esp, rx_esp, len(csi), sequence)

        if self._on_csi_rx is not None:
            self._on_csi_rx(rx, tx)

        self._engine.push(tx_esp, rx_esp, csi, timestamp_ms=rpi_received_at_ms)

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

        if self._raw_queue is not None and self._state.is_scanning:
            self._raw_queue.put_nowait(dict(frame))

        if self._state.mode == Mode.BASELINE_LEARNING:
            frame["cycle_index"] = self._state.baseline_cycle_index
            frame["cycle_tx_mac"] = self._state.baseline_current_tx_mac or tx
            try:
                self._ws_queue.put_nowait(frame)
            except asyncio.QueueFull:
                log.debug("ws_queue full - frame dropped")

    def error_received(self, exc):
        log.error("UDP error: %s", exc)

    def consume_stats(self) -> dict:
        stats = {
            "received": self._received_frames,
            "rejects": dict(self._reject_counts),
            "accepted_by_rx": dict(self._accepted_by_rx),
            "accepted_by_link": dict(self._accepted_by_link),
        }
        self._received_frames = 0
        self._reject_counts.clear()
        self._accepted_by_rx.clear()
        self._accepted_by_link.clear()
        return stats


async def _csi_stats_loop(protocol: _CsiProtocol, tracker: NodeTracker):
    while True:
        await asyncio.sleep(CSI_STATS_LOG_INTERVAL_S)
        stats = protocol.consume_stats()
        active_nodes = tracker.alive_nodes()
        received = stats["received"]
        rejects = stats["rejects"]
        accepted_by_rx = stats["accepted_by_rx"]
        accepted_by_link = stats["accepted_by_link"]
        link_top = dict(
            sorted(accepted_by_link.items(), key=lambda item: item[1], reverse=True)[:8]
        )
        if received == 0 and not active_nodes and not rejects:
            continue
        log.info(
            "csi rx stats: interval_s=%.1f accepted=%d active_rx=%s accepted_by_rx=%s link_top=%s rejects=%s",
            CSI_STATS_LOG_INTERVAL_S,
            received,
            active_nodes,
            accepted_by_rx,
            link_top,
            rejects,
        )


async def start_csi_receiver(
    node_tracker: NodeTracker,
    registry: NodeRegistry,
    engine: InferenceEngine,
    state: State,
    ws_queue: asyncio.Queue,
    raw_queue: asyncio.Queue | None = None,
    frame_grouper=None,
    breathing_engine=None,
    breathing_queue: asyncio.Queue | None = None,
    on_csi_rx=None,
):
    loop = asyncio.get_running_loop()
    _, protocol = await loop.create_datagram_endpoint(
        lambda: _CsiProtocol(
            node_tracker, registry, engine, state, ws_queue, raw_queue, frame_grouper,
            breathing_engine, breathing_queue, on_csi_rx,
        ),
        local_addr=("0.0.0.0", CSI_UDP_PORT),
    )
    log.info("CSI receiver on UDP %d", CSI_UDP_PORT)
    asyncio.create_task(_csi_stats_loop(protocol, node_tracker))
