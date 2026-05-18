import asyncio
import json
import logging
from datetime import datetime, timezone

import websockets
import websockets.exceptions

from core.config import (
    BASELINE_DURATION_S,
    BASELINE_FIRST_FRAME_TIMEOUT_S,
    BASELINE_SAMPLING_RATE_HZ,
    FREQ_MHZ,
    WS_SERVER,
)
from nodes.node_registry import NodeRegistry
from core.state import State

log = logging.getLogger(__name__)


def _ts() -> str:
    return (
        datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    )


class BaselineSessionError(Exception):
    """Raised when the server reports a session failure."""


class BaselineUploader:
    def __init__(self, state: State, registry: NodeRegistry):
        self._state = state
        self._registry = registry
        self._seq = 0
        self._sent = 0
        self._duration_s = BASELINE_DURATION_S
        self._first_frame_timeout_s = BASELINE_FIRST_FRAME_TIMEOUT_S

    async def run(self, queue: asyncio.Queue):
        hid = self._state.home_id
        url = f"{WS_SERVER}/ws/baseline/{hid}"
        backoff = 1

        while True:
            try:
                await self._session(url, hid, queue)
                return
            except BaselineSessionError as exc:
                log.error("baseline session failed: %s - not retrying", exc)
                return
            except websockets.exceptions.WebSocketException as exc:
                log.error("WS error: %s - retry in %ds", exc, backoff)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30)
            except Exception as exc:
                log.error("WS unexpected error: %s", exc, exc_info=True)
                return

    async def _session(self, url: str, hid: str, queue: asyncio.Queue):
        initial_frame = await self._await_initial_frame(queue)
        if initial_frame is None:
            log.warning("baseline session aborted before first frame was available")
            return

        async with websockets.connect(url) as ws:
            log.info("WS connected: %s", url)
            session_meta = self._build_session_metadata(initial_frame)
            expected_frames = max(
                1,
                int(self._duration_s * session_meta["sampling_rate_hz"]),
            )

            await ws.send(
                json.dumps(
                    {
                        "type": "session_start",
                        "home_id": hid,
                        "trigger": session_meta["trigger"],
                        "n_nodes": session_meta["n_nodes"],
                        "n_antennas": session_meta["n_antennas"],
                        "n_subcarriers": session_meta["n_subcarriers"],
                        "expected_frames": expected_frames,
                        "sampling_rate_hz": session_meta["sampling_rate_hz"],
                        "started_at": _ts(),
                    }
                )
            )

            ack = json.loads(await asyncio.wait_for(ws.recv(), timeout=10.0))
            if ack.get("type") != "session_ack":
                raise BaselineSessionError(
                    f"expected session_ack, got: {ack.get('type')}"
                )
            log.info("session_ack: %s", ack.get("session_id"))

            recv_task = asyncio.create_task(self._recv_loop(ws))
            self._sent = 0
            loop = asyncio.get_running_loop()
            started_at = loop.time()
            log.info(
                "baseline capture started: duration_s=%.1f expected_frames=%d",
                self._duration_s,
                expected_frames,
            )

            try:
                await ws.send(json.dumps(self._make_frame(initial_frame, hid)))
                self._sent += 1
                while True:
                    elapsed = loop.time() - started_at
                    remaining = self._duration_s - elapsed
                    if remaining <= 0:
                        log.info(
                            "baseline duration reached - ending session (frames=%d)",
                            self._sent,
                        )
                        break

                    try:
                        frame = await asyncio.wait_for(
                            queue.get(),
                            timeout=min(1.0, remaining),
                        )
                    except asyncio.TimeoutError:
                        continue
                    if frame is None:
                        log.info(
                            "baseline session received stop sentinel - ending session (frames=%d)",
                            self._sent,
                        )
                        break
                    await ws.send(json.dumps(self._make_frame(frame, hid)))
                    self._sent += 1
            finally:
                recv_task.cancel()
                try:
                    await recv_task
                except asyncio.CancelledError:
                    pass

            await ws.send(
                json.dumps(
                    {
                        "type": "session_end",
                        "home_id": hid,
                        "total_frames_sent": self._sent,
                        "ended_at": _ts(),
                    }
                )
            )
            log.info("session_end sent (frames=%d)", self._sent)

            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=30.0)
                msg = json.loads(raw)
                msg_type = msg.get("type")
                if msg_type == "session_closed":
                    log.info(
                        "session_closed - server received %d frames",
                        msg.get("received_frames"),
                    )
                elif msg_type == "error":
                    code = msg.get("code", "UNKNOWN")
                    message = msg.get("message", "")
                    log.error(
                        "server error after session_end [%s]: %s",
                        code,
                        message,
                    )
                    raise BaselineSessionError(f"{code}: {message}")
                else:
                    log.warning(
                        "unexpected message after session_end: type=%s",
                        msg_type,
                    )
            except websockets.exceptions.ConnectionClosedError as exc:
                if exc.code == 1011:
                    raise BaselineSessionError(
                        f"server closed with 1011 (internal error): {exc.reason}"
                    )
                log.warning(
                    "WS closed unexpectedly after session_end: code=%s reason=%s",
                    exc.code,
                    exc.reason,
                )

    async def _await_initial_frame(self, queue: asyncio.Queue) -> dict | None:
        loop = asyncio.get_running_loop()
        started_at = loop.time()
        while True:
            remaining = self._first_frame_timeout_s - (loop.time() - started_at)
            if remaining <= 0:
                return None
            try:
                frame = await asyncio.wait_for(queue.get(), timeout=min(1.0, remaining))
            except asyncio.TimeoutError:
                continue
            if frame is None:
                return None
            return frame

    def _build_session_metadata(self, frame: dict) -> dict:
        n_antennas = max(
            1,
            int(
                frame.get("n_antennas")
                or frame.get("num_antennas")
                or 1
            ),
        )
        iq = frame.get("raw_csi") or []
        n_subcarriers = max(1, int(len(iq) / max(1, n_antennas * 2)))
        registered_nodes = {
            node.esp_num
            for node in self._registry.all_nodes()
            if node.esp_num is not None
        }
        frame_nodes = {
            esp_num
            for esp_num in (frame.get("tx_esp_num"), frame.get("rx_esp_num"))
            if esp_num is not None
        }
        n_nodes = max(1, len(registered_nodes or frame_nodes))
        sampling_rate_hz = float(
            frame.get("sampling_rate_hz")
            or frame.get("sample_rate_hz")
            or BASELINE_SAMPLING_RATE_HZ
        )
        trigger = str(frame.get("trigger") or self._state.baseline_trigger)
        return {
            "trigger": trigger,
            "n_nodes": n_nodes,
            "n_antennas": n_antennas,
            "n_subcarriers": n_subcarriers,
            "sampling_rate_hz": sampling_rate_hz,
        }

    async def _recv_loop(self, ws):
        try:
            async for raw in ws:
                msg = json.loads(raw)
                msg_type = msg.get("type")
                if msg_type == "progress":
                    log.info(
                        "progress %d/%d",
                        msg.get("received_frames"),
                        msg.get("expected_frames"),
                    )
                elif msg_type == "error":
                    log.error(
                        "server error [%s]: %s",
                        msg.get("code"),
                        msg.get("message"),
                    )
        except Exception:
            pass

    def _make_frame(self, raw: dict, hid: str) -> dict:
        self._seq += 1
        return {
            "type": "csi_frame",
            "home_id": hid,
            "esp_num": raw.get("tx_esp_num"),
            "sequence": self._seq,
            "freq_mhz": FREQ_MHZ,
            "rssi": raw.get("rssi", 0),
            "noise_floor": raw.get("noise_floor", 0),
            "iq": raw.get("raw_csi", []),
            "timestamp": raw.get("timestamp", _ts()),
            "timestamp_ms": raw.get("timestamp_ms"),
            "timestamp_source": raw.get("timestamp_source"),
            "esp_timestamp_ms": raw.get("esp_timestamp_ms"),
            "rpi_received_at_ms": raw.get("rpi_received_at_ms"),
            "rpi_to_esp_delta_ms": raw.get("rpi_to_esp_delta_ms"),
        }
