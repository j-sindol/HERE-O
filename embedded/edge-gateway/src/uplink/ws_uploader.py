import asyncio
import json
import logging
from datetime import datetime, timezone

import websockets
import websockets.exceptions

from core.config import FREQ_MHZ, WS_SERVER
from core.state import State

log = logging.getLogger(__name__)


def _ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class BaselineSessionError(Exception):
    """Raised when the server reports a session failure."""


class BaselineUploader:
    def __init__(self, state: State):
        self._state = state
        self._seq = 0
        self._sent = 0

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
        async with websockets.connect(url) as ws:
            log.info("WS connected: %s", url)

            await ws.send(
                json.dumps(
                    {
                        "type": "session_start",
                        "home_id": hid,
                        "trigger": "INSTALL",
                        "n_nodes": 0,
                        "n_antennas": 1,
                        "n_subcarriers": 56,
                        "expected_frames": 12000,
                        "sampling_rate_hz": 20.0,
                        "started_at": _ts(),
                    }
                )
            )

            ack = json.loads(await asyncio.wait_for(ws.recv(), timeout=10.0))
            if ack.get("type") != "session_ack":
                raise BaselineSessionError(f"expected session_ack, got: {ack.get('type')}")
            log.info("session_ack: %s", ack.get("session_id"))

            recv_task = asyncio.create_task(self._recv_loop(ws))
            self._sent = 0

            try:
                while True:
                    frame = await asyncio.wait_for(queue.get(), timeout=60.0)
                    if frame is None:
                        break
                    await ws.send(json.dumps(self._make_frame(frame, hid)))
                    self._sent += 1
            except asyncio.TimeoutError:
                log.warning("CSI queue timeout - ending session")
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
                    log.error("server error after session_end [%s]: %s", code, message)
                    raise BaselineSessionError(f"{code}: {message}")
                else:
                    log.warning("unexpected message after session_end: type=%s", msg_type)
            except websockets.exceptions.ConnectionClosedError as exc:
                if exc.code == 1011:
                    raise BaselineSessionError(f"server closed with 1011 (internal error): {exc.reason}")
                log.warning("WS closed unexpectedly after session_end: code=%s reason=%s", exc.code, exc.reason)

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
                    log.error("server error [%s]: %s", msg.get("code"), msg.get("message"))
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
        }
