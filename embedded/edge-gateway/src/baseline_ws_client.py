"""Baseline upload WebSocket client.

Lifecycle:
  1. mode_manager transitions to BASELINE_LEARNING
  2. main.py calls BaselineWsClient.run_session()
  3. session_start → csi_frame × N (fed by CsiCollector) → session_end
  4. Server responds session_closed → client closes WS
  5. mode_manager transitions back to IDLE automatically
  6. Server computes baseline on GPU and sends result via MQTT control/baseline
"""

import asyncio
import json
import logging
import threading
import time
from datetime import datetime, timezone
from typing import Callable, List, Optional

import websockets

from .config import SERVER_WS_URL
from .csi_collector import CsiFrame

logger = logging.getLogger(__name__)

_SAMPLING_RATE_HZ = 20.0
_SESSION_DURATION_S = 600       # 10 minutes → ~12,000 frames
_EXPECTED_FRAMES = int(_SAMPLING_RATE_HZ * _SESSION_DURATION_S)


def _utcnow() -> str:
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


class BaselineWsClient:
    """Streams raw CSI frames to the EC2 server over WebSocket for baseline computation."""

    def __init__(self, home_id: str, n_nodes: int, on_session_closed: Callable[[], None] | None = None) -> None:
        self._home_id  = home_id
        self._n_nodes  = n_nodes
        self._frames: List[CsiFrame] = []
        self._lock = threading.Lock()
        self._session_id: Optional[str] = None
        self._on_session_closed = on_session_closed
        self._thread: Optional[threading.Thread] = None

    def feed_frame(self, frame: CsiFrame) -> None:
        """Called by CsiCollector callback while BASELINE_LEARNING mode is active."""
        with self._lock:
            self._frames.append(frame)

    def run_session(self) -> None:
        """Starts the full WebSocket session in a background thread."""
        if self._thread and self._thread.is_alive():
            logger.warning("baseline WS session already running")
            return
        self._thread = threading.Thread(target=self._run, daemon=True, name="baseline_ws")
        self._thread.start()

    def _run(self) -> None:
        try:
            asyncio.run(self._async_session())
        except Exception as exc:
            logger.error("baseline WS session failed: %s", exc)
        finally:
            if self._on_session_closed:
                self._on_session_closed()

    async def _async_session(self) -> None:
        url = f"{SERVER_WS_URL}/ws/baseline/{self._home_id}"
        logger.info("baseline WS: connecting to %s", url)

        async with websockets.connect(url, subprotocols=["hereo.baseline.v1"]) as ws:
            # 1. session_start
            await ws.send(json.dumps({
                "type":            "session_start",
                "home_id":         self._home_id,
                "trigger":         "MANUAL",
                "n_nodes":         self._n_nodes,
                "n_antennas":      1,
                "n_subcarriers":   56,
                "expected_frames": _EXPECTED_FRAMES,
                "sampling_rate_hz": _SAMPLING_RATE_HZ,
                "started_at":      _utcnow(),
            }))

            # 2. Wait for session_ack
            raw = await asyncio.wait_for(ws.recv(), timeout=10.0)
            ack = json.loads(raw)
            if ack.get("type") != "session_ack":
                logger.error("expected session_ack, got: %s", ack.get("type"))
                return
            self._session_id = ack.get("session_id")
            logger.info("baseline WS: session_id=%s", self._session_id)

            # 3. Stream frames for _SESSION_DURATION_S seconds
            deadline = time.time() + _SESSION_DURATION_S
            sent = 0
            while time.time() < deadline:
                with self._lock:
                    batch = self._frames[:]
                    self._frames.clear()

                for frame in batch:
                    msg = {
                        "type":        "csi_frame",
                        "home_id":     self._home_id,
                        "esp_num":     frame.rx_node_id,
                        "sequence":    sent,
                        "freq_mhz":    2412,
                        "rssi":        frame.rssi,
                        "noise_floor": -90,
                        "iq":          frame.raw_csi,
                        "timestamp":   frame.timestamp,
                    }
                    await ws.send(json.dumps(msg))
                    sent += 1

                # Handle progress messages (non-blocking)
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=0.01)
                    pkt = json.loads(raw)
                    if pkt.get("type") == "progress":
                        logger.debug("progress: %d/%d",
                                     pkt.get("received_frames"), pkt.get("expected_frames"))
                except asyncio.TimeoutError:
                    pass

                await asyncio.sleep(0.05)

            # 4. session_end
            await ws.send(json.dumps({
                "type":               "session_end",
                "home_id":            self._home_id,
                "total_frames_sent":  sent,
                "ended_at":           _utcnow(),
            }))

            # 5. Wait for session_closed
            raw = await asyncio.wait_for(ws.recv(), timeout=30.0)
            closed = json.loads(raw)
            logger.info("baseline WS: %s (received=%d)",
                        closed.get("type"), closed.get("received_frames", 0))

        logger.info("baseline WS session complete: %d frames sent", sent)
