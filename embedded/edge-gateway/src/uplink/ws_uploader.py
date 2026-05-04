import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import websockets

from core.config import BASELINE_DURATION_PER_TX_S, FREQ_MHZ, STORE_DIR, WS_SERVER
from core.state import State

log = logging.getLogger(__name__)


def _ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _session_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")


class BaselineUploader:
    def __init__(self, state: State):
        self._state = state
        self._seq = 0
        self._sent = 0
        self._debug_path: Path | None = None

    async def run(self, queue: asyncio.Queue):
        hid = self._state.home_id
        url = f"{WS_SERVER}/ws/baseline/{hid}"
        backoff = 1
        self._debug_path = self._prepare_debug_path(hid)
        self._debug(
            "session_prepare",
            {
                "url": url,
                "home_id": hid,
                "subprotocol": "hereo.baseline.v1",
            },
        )

        while True:
            try:
                await self._session(url, hid, queue)
                return
            except websockets.exceptions.WebSocketException as exc:
                self._debug(
                    "ws_error",
                    {
                        "url": url,
                        "error": str(exc),
                        "retry_in_s": backoff,
                    },
                )
                log.error("WS error: %s - retry in %ds", exc, backoff)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30)
            except Exception as exc:
                self._debug(
                    "ws_unexpected_error",
                    {
                        "url": url,
                        "error": str(exc),
                    },
                )
                log.error("WS unexpected error: %s", exc, exc_info=True)
                return

    async def _session(self, url: str, hid: str, queue: asyncio.Queue):
        tx_count = max(len(self._state._baseline_tx_order), 1)
        expected_frames = int(tx_count * BASELINE_DURATION_PER_TX_S * 20)
        async with websockets.connect(url, subprotocols=["hereo.baseline.v1"]) as ws:
            log.info("WS connected: %s", url)
            self._debug(
                "ws_connected",
                {
                    "url": url,
                    "expected_frames": expected_frames,
                },
            )

            session_start = {
                "type": "session_start",
                "home_id": hid,
                "trigger": "INSTALL",
                "n_nodes": 0,
                "n_antennas": 1,
                "n_subcarriers": 56,
                "expected_frames": expected_frames,
                "sampling_rate_hz": 20.0,
                "started_at": _ts(),
            }
            self._debug("send", session_start)
            await ws.send(json.dumps(session_start))

            ack = json.loads(await asyncio.wait_for(ws.recv(), timeout=10.0))
            self._debug("recv", ack)
            if ack.get("type") != "session_ack":
                log.error("expected session_ack, got: %s", ack.get("type"))
                return
            log.info("session_ack: %s", ack.get("session_id"))

            recv_task = asyncio.create_task(self._recv_loop(ws))
            self._sent = 0

            try:
                while True:
                    frame = await asyncio.wait_for(queue.get(), timeout=60.0)
                    if frame is None:
                        break
                    payload = self._make_frame(frame, hid)
                    self._debug("send", payload)
                    await ws.send(json.dumps(payload))
                    self._sent += 1
            except asyncio.TimeoutError:
                self._debug("queue_timeout", {"timeout_s": 60.0})
                log.warning("CSI queue timeout - ending session")
            finally:
                recv_task.cancel()

            session_end = {
                "type": "session_end",
                "home_id": hid,
                "total_frames_sent": self._sent,
                "ended_at": _ts(),
            }
            self._debug("send", session_end)
            await ws.send(json.dumps(session_end))

            closed = json.loads(await asyncio.wait_for(ws.recv(), timeout=30.0))
            self._debug("recv", closed)
            if closed.get("type") == "session_closed":
                log.info(
                    "session_closed - server received %d frames",
                    closed.get("received_frames"),
                )

    async def _recv_loop(self, ws):
        try:
            async for raw in ws:
                msg = json.loads(raw)
                self._debug("recv", msg)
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

    def _prepare_debug_path(self, hid: str | None) -> Path:
        root = STORE_DIR / "ws-debug"
        root.mkdir(parents=True, exist_ok=True)
        return root / f"{(hid or 'unknown-home')}-{_session_stamp()}.jsonl"

    def _debug(self, event: str, payload: dict) -> None:
        if self._debug_path is None:
            return
        record = {
            "logged_at": _ts(),
            "event": event,
            "payload": payload,
        }
        try:
            with self._debug_path.open("a", encoding="utf-8") as fp:
                fp.write(json.dumps(record, ensure_ascii=True) + "\n")
        except OSError:
            pass

    def _make_frame(self, raw: dict, hid: str) -> dict:
        self._seq += 1
        tx_node_id = raw.get("tx_node_id", raw.get("tx_esp_num"))
        rx_node_id = raw.get("rx_node_id", raw.get("rx_esp_num"))
        return {
            "type": "csi_frame",
            "home_id": hid,
            "esp_num": raw.get("tx_esp_num", tx_node_id),
            "tx_node_id": tx_node_id,
            "rx_node_id": rx_node_id,
            "link_id": raw.get("link_id") or f"node_{tx_node_id}_to_node_{rx_node_id}",
            "sequence": self._seq,
            "freq_mhz": FREQ_MHZ,
            "rssi": raw.get("rssi", 0),
            "iq": raw.get("raw_csi", []),
            "timestamp": raw.get("timestamp", _ts()),
        }
