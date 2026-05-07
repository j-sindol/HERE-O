import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from core.config import BASELINE_RECORDINGS_DIR, FREQ_MHZ
from core.state import State

log = logging.getLogger(__name__)


def _ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _session_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")


class BaselineRecorder:
    """Persist raw baseline CSI locally so multi-RX sessions can be replayed offline."""

    def __init__(self, state: State):
        self._state = state
        self._seq = 0
        self._written = 0
        self._session_dir: Path | None = None

    async def run(self, queue: asyncio.Queue):
        hid = self._state.home_id or "unknown-home"
        self._session_dir = self._prepare_session_dir(hid)
        frames_path = self._session_dir / "frames.csi.jsonl"
        meta_path = self._session_dir / "session.json"

        meta = {
            "home_id": hid,
            "trigger": "INSTALL",
            "mode": "BASELINE_LEARNING",
            "started_at": _ts(),
            "freq_mhz": FREQ_MHZ,
            "recording_format": "jsonl",
            "frame_file": frames_path.name,
        }
        meta_path.write_text(json.dumps(meta, ensure_ascii=True, indent=2), encoding="utf-8")

        log.info("baseline recording -> %s", self._session_dir)

        try:
            with frames_path.open("a", encoding="utf-8") as fp:
                while True:
                    frame = await asyncio.wait_for(queue.get(), timeout=60.0)
                    if frame is None:
                        break
                    record = self._make_record(frame, hid)
                    fp.write(json.dumps(record, ensure_ascii=True) + "\n")
                    fp.flush()
                    self._written += 1
        except asyncio.TimeoutError:
            log.warning("baseline recorder timeout - closing session")
        finally:
            meta.update(
                {
                    "ended_at": _ts(),
                    "total_frames": self._written,
                    "session_dir": str(self._session_dir),
                }
            )
            meta_path.write_text(json.dumps(meta, ensure_ascii=True, indent=2), encoding="utf-8")
            log.info("baseline recording closed (%d frames)", self._written)

    def _prepare_session_dir(self, home_id: str) -> Path:
        root = BASELINE_RECORDINGS_DIR / home_id
        root.mkdir(parents=True, exist_ok=True)
        session_dir = root / f"session-{_session_stamp()}"
        session_dir.mkdir(parents=True, exist_ok=True)
        return session_dir

    def _make_record(self, raw: dict, hid: str) -> dict:
        self._seq += 1
        tx_esp = raw.get("tx_esp_num")
        rx_esp = raw.get("rx_esp_num")
        return {
            "type": "csi_frame",
            "home_id": hid,
            "sequence": self._seq,
            "cycle_index": raw.get("cycle_index", 1),
            "cycle_tx_mac": raw.get("cycle_tx_mac"),
            "timestamp": raw.get("timestamp", _ts()),
            "freq_mhz": FREQ_MHZ,
            "rssi": raw.get("rssi", 0),
            "noise_floor": raw.get("noise_floor", 0),
            "tx_mac": raw.get("tx_mac"),
            "rx_mac": raw.get("rx_mac"),
            "tx_esp_num": tx_esp,
            "rx_esp_num": rx_esp,
            "esp_num": tx_esp,
            "link_id": f"link_{tx_esp}_to_{rx_esp}",
            "iq": raw.get("raw_csi", []),
        }
