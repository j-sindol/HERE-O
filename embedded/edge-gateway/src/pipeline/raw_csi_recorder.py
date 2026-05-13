import asyncio
import json
import logging
import os
import socket
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from core.config import (
    AP_SSID,
    CSI_UDP_PORT,
    DEVICE_SERIAL,
    FREQ_MHZ,
    RAW_CSI_COLLECTIONS_DIR,
    RAW_CSI_NODE_ID,
    RAW_CSI_ROOM_ID,
    RAW_CSI_ROTATE_MB,
)
from core.state import State
from nodes.node_registry import NodeRegistry

log = logging.getLogger(__name__)

_LOCAL_TZ = datetime.now().astimezone().tzinfo or timezone.utc


@dataclass
class _OpenFile:
    date_key: str
    file_index: int
    path: Path
    handle: object
    frames_written: int = 0


class RawCsiRecorder:
    def __init__(self, state: State, registry: NodeRegistry):
        self._state = state
        self._registry = registry
        self._root = RAW_CSI_COLLECTIONS_DIR
        self._max_bytes = max(1, RAW_CSI_ROTATE_MB) * 1024 * 1024
        self._current: _OpenFile | None = None
        self._last_room_id: str | None = None
        self._run_meta_path: Path | None = None

    async def run(self, queue: asyncio.Queue) -> None:
        self._root.mkdir(parents=True, exist_ok=True)
        log.info(
            "raw CSI recorder enabled: root=%s rotate_mb=%d udp_port=%d",
            self._root,
            RAW_CSI_ROTATE_MB,
            CSI_UDP_PORT,
        )
        while True:
            frame = await queue.get()
            if frame is None:
                self._close_current(reason="shutdown")
                return

            try:
                self._write_frame(frame)
            except Exception as exc:
                log.error("raw CSI record write failed: %s", exc, exc_info=True)

    def _write_frame(self, frame: dict) -> None:
        timestamp_ms = int(frame["timestamp_ms"])
        room_id = self._room_id()
        date_key = datetime.fromtimestamp(
            timestamp_ms / 1000.0, tz=_LOCAL_TZ
        ).strftime("%Y%m%d")

        if (
            self._current is None
            or self._current.date_key != date_key
            or self._last_room_id != room_id
            or self._current.path.stat().st_size >= self._max_bytes
        ):
            self._rotate_file(date_key, room_id)

        record = self._build_record(frame, room_id)
        line = json.dumps(record, ensure_ascii=True, separators=(",", ":"))
        assert self._current is not None
        self._current.handle.write(line + "\n")
        self._current.handle.flush()
        self._current.frames_written += 1

    def _build_record(self, frame: dict, room_id: str) -> dict:
        timestamp_ms = int(frame["timestamp_ms"])
        timestamp_iso = datetime.fromtimestamp(
            timestamp_ms / 1000.0, tz=timezone.utc
        ).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        rpi_received_at_ms = frame.get("rpi_received_at_ms")
        rpi_received_at = None
        if rpi_received_at_ms is not None:
            rpi_received_at = datetime.fromtimestamp(
                int(rpi_received_at_ms) / 1000.0, tz=timezone.utc
            ).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        esp_timestamp_ms = frame.get("esp_timestamp_ms")
        esp_timestamp = None
        if esp_timestamp_ms is not None:
            esp_timestamp = datetime.fromtimestamp(
                int(esp_timestamp_ms) / 1000.0, tz=timezone.utc
            ).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        raw_csi = frame.get("raw_csi") or []
        csi_pairs = [
            [int(raw_csi[i]), int(raw_csi[i + 1])]
            for i in range(0, max(0, len(raw_csi) - 1), 2)
        ]
        n_antennas = max(1, int(frame.get("n_antennas") or 1))
        subcarrier_count = max(1, int(len(csi_pairs) / n_antennas))
        tx_esp_num = frame.get("tx_esp_num")
        rx_esp_num = frame.get("rx_esp_num")
        run_id = self._run_id(room_id, self._current.date_key if self._current else "")
        return {
            "timestamp_ms": timestamp_ms,
            "timestamp": timestamp_iso,
            "timestamp_source": frame.get("timestamp_source"),
            "esp_timestamp_ms": esp_timestamp_ms,
            "esp_timestamp": esp_timestamp,
            "rpi_received_at_ms": rpi_received_at_ms,
            "rpi_received_at": rpi_received_at,
            "rpi_to_esp_delta_ms": frame.get("rpi_to_esp_delta_ms"),
            "run_id": run_id,
            "room_id": room_id,
            "node_id": RAW_CSI_NODE_ID,
            "device_serial": DEVICE_SERIAL,
            "home_id": self._state.home_id,
            "mode": self._state.mode.value,
            "link_id": frame.get("link_id") or self._link_id(tx_esp_num, rx_esp_num, frame),
            "tx_esp_num": tx_esp_num,
            "rx_esp_num": rx_esp_num,
            "tx_mac": frame.get("tx_mac"),
            "rx_mac": frame.get("rx_mac"),
            "fs_hz": float(frame.get("fs_hz") or 0.0),
            "seq": int(frame.get("sequence") or 0),
            "rssi": int(frame.get("rssi") or 0),
            "noise_floor": int(frame.get("noise_floor") or 0),
            "freq_mhz": int(frame.get("freq_mhz") or FREQ_MHZ),
            "rx_antenna_index": int(frame.get("rx_antenna_index") or 0),
            "n_antennas": n_antennas,
            "csi": {
                "format": "complex_iq",
                "subcarrier_count": subcarrier_count,
                "values": csi_pairs,
            },
        }

    def _rotate_file(self, date_key: str, room_id: str) -> None:
        self._close_current(reason="rotate")
        day_dir = self._root / "service_raw" / room_id / date_key
        day_dir.mkdir(parents=True, exist_ok=True)
        file_index = self._next_file_index(day_dir)
        path = day_dir / f"csi_stream_{file_index:04d}.jsonl"
        handle = path.open("a", encoding="utf-8")
        self._current = _OpenFile(
            date_key=date_key,
            file_index=file_index,
            path=path,
            handle=handle,
        )
        self._last_room_id = room_id
        self._run_meta_path = day_dir / "run_meta.json"
        self._write_run_meta(day_dir, room_id, date_key, current_path=path)
        log.info("raw CSI file opened: %s", path)

    def _write_run_meta(
        self,
        day_dir: Path,
        room_id: str,
        date_key: str,
        *,
        current_path: Path | None = None,
    ) -> None:
        started_at = datetime.now(_LOCAL_TZ).isoformat(timespec="seconds")
        meta = {
            "run_id": self._run_id(room_id, date_key),
            "room_id": room_id,
            "started_at": started_at,
            "ended_at": None,
            "closed_reason": None,
            "current_raw_csi_path": str(current_path) if current_path else None,
            "current_raw_csi_size_bytes": 0,
            "current_raw_csi_frames": 0,
            "rpi": {
                "device_serial": DEVICE_SERIAL,
                "node_id": RAW_CSI_NODE_ID,
                "ip": self._resolve_ip(),
            },
            "wifi": {
                "ssid": AP_SSID,
                "channel_mhz": FREQ_MHZ,
                "udp_port": CSI_UDP_PORT,
            },
            "nodes": [
                {
                    "node_id": f"esp-{node.esp_num:02d}" if node.esp_num is not None else None,
                    "esp_num": node.esp_num,
                    "mac": node.mac,
                    "role": node.role.value,
                    "position_memo": "",
                }
                for node in sorted(
                    self._registry.all_nodes(),
                    key=lambda node: (node.esp_num is None, node.esp_num or 0, node.mac),
                )
            ],
            "memo": "service raw CSI collection",
        }
        (day_dir / "run_meta.json").write_text(
            json.dumps(meta, ensure_ascii=True, indent=2) + "\n",
            encoding="utf-8",
        )

    def _close_current(self, reason: str = "closed") -> None:
        if self._current is None:
            return
        current = self._current
        try:
            current.handle.flush()
            os.fsync(current.handle.fileno())
        except OSError as exc:
            log.warning("raw CSI fsync failed: path=%s error=%s", current.path, exc)
        self._mark_run_ended(current, reason)
        current.handle.close()
        log.info(
            "raw CSI file closed: path=%s frames=%d size_bytes=%d reason=%s",
            current.path,
            current.frames_written,
            current.path.stat().st_size if current.path.exists() else 0,
            reason,
        )
        self._current = None

    def _mark_run_ended(self, current: _OpenFile, reason: str) -> None:
        if self._run_meta_path is None:
            return
        try:
            meta = json.loads(self._run_meta_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return

        ended_at = datetime.now(_LOCAL_TZ).isoformat(timespec="seconds")
        meta["ended_at"] = ended_at
        meta["closed_reason"] = reason
        meta["current_raw_csi_path"] = str(current.path)
        meta["current_raw_csi_size_bytes"] = (
            current.path.stat().st_size if current.path.exists() else 0
        )
        meta["current_raw_csi_frames"] = current.frames_written
        self._run_meta_path.write_text(
            json.dumps(meta, ensure_ascii=True, indent=2) + "\n",
            encoding="utf-8",
        )

    def _room_id(self) -> str:
        if RAW_CSI_ROOM_ID:
            return RAW_CSI_ROOM_ID
        if self._state.home_id:
            return self._state.home_id
        return "unassigned"

    def _run_id(self, room_id: str, date_key: str) -> str:
        return f"{room_id}_{date_key}_service_raw_01"

    def _next_file_index(self, day_dir: Path) -> int:
        indexes: list[int] = []
        for path in day_dir.glob("csi_stream_*.jsonl"):
            try:
                indexes.append(int(path.stem.split("_")[-1]))
            except ValueError:
                continue
        return max(indexes, default=0) + 1

    def _resolve_ip(self) -> str:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return ""

    def _link_id(self, tx_esp_num: int | None, rx_esp_num: int | None, frame: dict) -> str:
        if tx_esp_num is not None and rx_esp_num is not None:
            return f"tx{int(tx_esp_num):02d}-rx{int(rx_esp_num):02d}"
        tx_mac = str(frame.get("tx_mac") or "").replace(":", "").lower()
        rx_mac = str(frame.get("rx_mac") or "").replace(":", "").lower()
        return f"{tx_mac}-{rx_mac}"
