import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs

from core.config import (
    COLLECTION_EVENT_GUARD_SECONDS,
    COLLECTION_UI_HOST,
    COLLECTION_UI_PORT,
    RAW_CSI_COLLECTIONS_DIR,
    RAW_CSI_ROOM_ID,
)
from core.state import State
from nodes.node_registry import NodeRegistry
from nodes.node_tracker import NodeTracker

log = logging.getLogger(__name__)

_LOCAL_TZ = datetime.now().astimezone().tzinfo or timezone.utc
_JSON_HEADERS = {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
}
_HTML_HEADERS = {
    "Content-Type": "text/html; charset=utf-8",
    "Cache-Control": "no-store",
}

_DEFAULT_SCENARIO_ID = "m1_occupancy_basic"
_SCENARIOS = [
    {
        "id": "m1_occupancy_basic",
        "name": "M1 occupancy basic",
        "description": "Vacant, one-person occupied, and vacant-after-exit labels.",
        "steps": [
            {
                "id": "vacant_before",
                "title": "Vacant before entry",
                "duration_seconds": 120,
                "event": {
                    "event_type": "vacant_start",
                    "occupancy_label": 0,
                    "person_count": 0,
                    "memo": "scenario step: vacant before entry",
                },
            },
            {
                "id": "person_entered",
                "title": "One person enters",
                "duration_seconds": 15,
                "event": {
                    "event_type": "person_entered",
                    "occupancy_label": 1,
                    "person_count": 1,
                    "memo": "scenario step: person entered",
                },
            },
            {
                "id": "occupied_static",
                "title": "Occupied static",
                "duration_seconds": 180,
                "event": {
                    "event_type": "occupied_static",
                    "occupancy_label": 1,
                    "person_count": 1,
                    "memo": "scenario step: occupied static",
                },
            },
            {
                "id": "person_exited",
                "title": "Person exits",
                "duration_seconds": 15,
                "event": {
                    "event_type": "person_exited",
                    "occupancy_label": 0,
                    "person_count": 0,
                    "memo": "scenario step: person exited",
                },
            },
            {
                "id": "vacant_after",
                "title": "Vacant after exit",
                "duration_seconds": 120,
                "event": {
                    "event_type": "vacant_after",
                    "occupancy_label": 0,
                    "person_count": 0,
                    "memo": "scenario step: vacant after exit",
                },
            },
        ],
    },
    {
        "id": "m3_location_3x3",
        "name": "M3 location 3x3",
        "description": "One person stands in each grid cell.",
        "steps": [
            {
                "id": f"grid_{idx}",
                "title": f"Stand on grid {idx}",
                "duration_seconds": 120,
                "event": {
                    "event_type": f"location_grid_{idx}",
                    "occupancy_label": 1,
                    "location_label": idx,
                    "person_count": 1,
                    "posture": "standing",
                    "memo": f"scenario step: grid {idx}",
                },
            }
            for idx in range(9)
        ],
    },
    {
        "id": "m2_breathing_basic",
        "name": "M2 breathing basic",
        "description": "Normal, deep, hold, and recovery breathing labels.",
        "steps": [
            {
                "id": "breathing_normal",
                "title": "Normal breathing",
                "duration_seconds": 180,
                "event": {
                    "event_type": "breathing_normal",
                    "occupancy_label": 1,
                    "person_count": 1,
                    "breathing_label": "normal",
                    "posture": "sitting",
                    "memo": "scenario step: normal breathing",
                },
            },
            {
                "id": "breathing_deep",
                "title": "Deep breathing",
                "duration_seconds": 120,
                "event": {
                    "event_type": "breathing_deep",
                    "occupancy_label": 1,
                    "person_count": 1,
                    "breathing_label": "deep",
                    "posture": "sitting",
                    "memo": "scenario step: deep breathing",
                },
            },
            {
                "id": "breathing_hold",
                "title": "Breath hold",
                "duration_seconds": 30,
                "event": {
                    "event_type": "breathing_hold",
                    "occupancy_label": 1,
                    "person_count": 1,
                    "breathing_label": "hold",
                    "posture": "sitting",
                    "memo": "scenario step: breath hold",
                },
            },
            {
                "id": "breathing_recovery",
                "title": "Normal recovery",
                "duration_seconds": 180,
                "event": {
                    "event_type": "breathing_recovery",
                    "occupancy_label": 1,
                    "person_count": 1,
                    "breathing_label": "normal",
                    "posture": "sitting",
                    "memo": "scenario step: normal recovery",
                },
            },
        ],
    },
    {
        "id": "baseline_duration_sweep",
        "name": "Baseline duration sweep",
        "description": "Checkpoint labels for 10m through 72h baseline comparisons.",
        "steps": [
            {
                "id": "baseline_start",
                "title": "Baseline start",
                "duration_seconds": 0,
                "event": {
                    "event_type": "baseline_sweep_start",
                    "occupancy_label": 0,
                    "person_count": 0,
                    "memo": "scenario step: baseline sweep start",
                },
            },
            *[
                {
                    "id": f"baseline_{label}",
                    "title": f"Baseline checkpoint {title}",
                    "duration_seconds": seconds,
                    "event": {
                        "event_type": "baseline_checkpoint",
                        "occupancy_label": 0,
                        "person_count": 0,
                        "baseline_window_seconds": seconds,
                        "memo": f"scenario step: baseline checkpoint {title}",
                    },
                }
                for label, title, seconds in [
                    ("10m", "10 minutes", 600),
                    ("30m", "30 minutes", 1800),
                    ("1h", "1 hour", 3600),
                    ("3h", "3 hours", 10800),
                    ("6h", "6 hours", 21600),
                    ("12h", "12 hours", 43200),
                    ("24h", "24 hours", 86400),
                    ("72h", "72 hours", 259200),
                ]
            ],
        ],
    },
]


class CollectionEventLogger:
    """Append-only sidecar labels for raw CSI collection sessions."""

    def __init__(
        self,
        state: State,
        registry: NodeRegistry,
        tracker: NodeTracker,
    ) -> None:
        self._state = state
        self._registry = registry
        self._tracker = tracker
        self._last_event: dict | None = None
        self._active_session: dict | None = None
        self._recover_recent_state()

    def status(self) -> dict:
        room_id = self._room_id()
        date_key = self._date_key()
        day_dir = self._day_dir(room_id, date_key)
        raw_summary = self._raw_summary(day_dir)
        return {
            "timestamp": _utc_ts(),
            "home_id": self._state.home_id,
            "room_id": room_id,
            "run_id": self._run_id(room_id, date_key),
            "mode": self._state.mode.value,
            "events_path": str(day_dir / "events.jsonl"),
            "raw_dir": str(day_dir),
            "raw": raw_summary,
            "active_rx_nodes": self._safe_alive_rx_nodes(),
            "registered_nodes": self._registered_nodes(),
            "last_event": self._last_event,
            "active_session": self._active_session,
            "guard_seconds": COLLECTION_EVENT_GUARD_SECONDS,
        }

    def scenarios(self) -> list[dict]:
        return _SCENARIOS

    def handle_session(self, payload: dict) -> dict:
        action = _clean_str(payload.get("action")).lower()
        if action == "start":
            return self.start_session(payload)
        if action == "next_step":
            return self.advance_step(payload)
        if action == "end":
            return self.end_session(payload)
        raise ValueError("session action must be start, next_step, or end")

    def start_session(self, payload: dict) -> dict:
        if self._active_session is not None:
            raise ValueError("a collection session is already active")

        scenario_id = _clean_str(payload.get("scenario_id")) or _DEFAULT_SCENARIO_ID
        scenario = _scenario_by_id(scenario_id)
        now = _utc_ts()
        self._active_session = {
            "session_id": _new_session_id(),
            "scenario_id": scenario["id"],
            "scenario_name": scenario["name"],
            "started_at": now,
            "ended_at": None,
            "operator": _clean_str(payload.get("operator")) or None,
            "memo": _clean_str(payload.get("memo")) or "",
            "current_step_index": -1,
            "step_started_at": None,
            "step_count": len(scenario["steps"]),
        }

        start_event = self.append_event(
            {
                "event_type": "session_start",
                "memo": _clean_str(payload.get("memo")) or f"scenario={scenario['id']}",
            }
        )
        step_event = self.advance_step({"memo": "first scenario step"})
        return {
            "ok": True,
            "session": self._active_session,
            "start_event": start_event["event"],
            "step_event": step_event["event"],
        }

    def advance_step(self, payload: dict) -> dict:
        if self._active_session is None:
            raise ValueError("no active collection session")

        scenario = _scenario_by_id(self._active_session["scenario_id"])
        next_index = int(self._active_session["current_step_index"]) + 1
        if next_index >= len(scenario["steps"]):
            raise ValueError("scenario has no more steps; end the session")

        step = scenario["steps"][next_index]
        self._active_session["current_step_index"] = next_index
        self._active_session["step_started_at"] = _utc_ts()

        event_payload = dict(step["event"])
        event_payload["event_phase"] = "step_start"
        if _clean_str(payload.get("memo")):
            event_payload["memo"] = _clean_str(payload.get("memo"))
        return self.append_event(event_payload)

    def end_session(self, payload: dict) -> dict:
        if self._active_session is None:
            raise ValueError("no active collection session")

        session = self._active_session
        session["ended_at"] = _utc_ts()
        result = self.append_event(
            {
                "event_type": "session_end",
                "event_phase": "session_end",
                "memo": _clean_str(payload.get("memo")) or "session ended",
            }
        )
        self._active_session = None
        return {"ok": True, "session": session, "event": result["event"]}

    def append_event(self, payload: dict) -> dict:
        event_type = _clean_str(payload.get("event_type") or payload.get("event"))
        if not event_type:
            raise ValueError("event_type is required")

        room_id = self._room_id()
        date_key = self._date_key()
        day_dir = self._day_dir(room_id, date_key)
        day_dir.mkdir(parents=True, exist_ok=True)
        session_context = self._session_context(payload)
        raw_summary = self._raw_summary(day_dir)

        record = {
            "event_id": uuid.uuid4().hex,
            "timestamp": _utc_ts(),
            "event_type": event_type,
            "event_phase": _clean_str(payload.get("event_phase")) or None,
            "room_id": room_id,
            "home_id": self._state.home_id,
            "run_id": self._run_id(room_id, date_key),
            "mode": self._state.mode.value,
            "label_source": "operator",
            **session_context,
            "transition_guard_seconds": _int_or_default(
                payload.get("transition_guard_seconds"),
                COLLECTION_EVENT_GUARD_SECONDS,
            ),
            "occupancy_label": _optional_int(payload.get("occupancy_label")),
            "location_label": _optional_int(payload.get("location_label")),
            "breathing_label": _clean_str(payload.get("breathing_label")) or None,
            "baseline_window_seconds": _optional_int(payload.get("baseline_window_seconds")),
            "posture": _clean_str(payload.get("posture")) or None,
            "person_count": _optional_int(payload.get("person_count")),
            "memo": _clean_str(payload.get("memo")) or "",
            "raw_csi_file_count": raw_summary["file_count"],
            "latest_raw_csi_path": raw_summary["latest_path"],
            "active_rx_nodes": self._safe_alive_rx_nodes(),
            "registered_nodes": self._registered_nodes(),
        }
        _validate_label_ranges(record)

        path = day_dir / "events.jsonl"
        with path.open("a", encoding="utf-8") as fp:
            fp.write(json.dumps(record, ensure_ascii=True, separators=(",", ":")) + "\n")

        self._last_event = record
        log.info("collection event recorded: type=%s path=%s", event_type, path)
        return {"ok": True, "event": record, "path": str(path)}

    def recent_events(self, limit: int = 30) -> list[dict]:
        path = self._day_dir(self._room_id(), self._date_key()) / "events.jsonl"
        if not path.exists():
            return []
        lines = path.read_text(encoding="utf-8").splitlines()[-limit:]
        events = []
        for line in lines:
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return events

    def _room_id(self) -> str:
        if RAW_CSI_ROOM_ID:
            return RAW_CSI_ROOM_ID
        if self._state.home_id:
            return self._state.home_id
        return "unassigned"

    def _date_key(self) -> str:
        return datetime.now(_LOCAL_TZ).strftime("%Y%m%d")

    def _day_dir(self, room_id: str, date_key: str) -> Path:
        return RAW_CSI_COLLECTIONS_DIR / "service_raw" / room_id / date_key

    def _run_id(self, room_id: str, date_key: str) -> str:
        return f"{room_id}_{date_key}_service_raw_01"

    def _session_context(self, payload: dict) -> dict:
        session = self._active_session
        scenario = _scenario_by_id(session["scenario_id"]) if session else None
        step = None
        if session and scenario:
            index = int(session["current_step_index"])
            if 0 <= index < len(scenario["steps"]):
                step = scenario["steps"][index]

        return {
            "session_id": _clean_str(payload.get("session_id"))
            or (session.get("session_id") if session else None),
            "scenario_id": _clean_str(payload.get("scenario_id"))
            or (session.get("scenario_id") if session else None),
            "scenario_name": session.get("scenario_name") if session else None,
            "step_index": _optional_int(payload.get("step_index"))
            if _clean_str(payload.get("step_index")) != ""
            else (session.get("current_step_index") if session else None),
            "step_id": _clean_str(payload.get("step_id"))
            or (step.get("id") if step else None),
            "step_title": _clean_str(payload.get("step_title"))
            or (step.get("title") if step else None),
            "step_duration_seconds": _optional_int(payload.get("step_duration_seconds"))
            if _clean_str(payload.get("step_duration_seconds")) != ""
            else (step.get("duration_seconds") if step else None),
            "step_started_at": session.get("step_started_at") if session else None,
            "operator": session.get("operator") if session else None,
        }

    def _raw_summary(self, day_dir: Path) -> dict:
        files = sorted(day_dir.glob("csi_stream_*.jsonl")) if day_dir.exists() else []
        if not files:
            return {
                "file_count": 0,
                "latest_path": None,
                "latest_size_bytes": 0,
                "latest_modified_at": None,
            }
        latest = max(files, key=lambda path: path.stat().st_mtime)
        stat = latest.stat()
        return {
            "file_count": len(files),
            "latest_path": str(latest),
            "latest_size_bytes": stat.st_size,
            "latest_modified_at": datetime.fromtimestamp(
                stat.st_mtime, tz=timezone.utc
            ).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]
            + "Z",
        }

    def _recover_recent_state(self) -> None:
        try:
            events = self.recent_events(limit=200)
        except Exception:
            return
        active: dict | None = None
        for event in events:
            event_type = event.get("event_type")
            if event_type == "session_start":
                active = {
                    "session_id": event.get("session_id"),
                    "scenario_id": event.get("scenario_id") or _DEFAULT_SCENARIO_ID,
                    "scenario_name": event.get("scenario_name"),
                    "started_at": event.get("timestamp"),
                    "ended_at": None,
                    "operator": event.get("operator"),
                    "memo": event.get("memo") or "",
                    "current_step_index": -1,
                    "step_started_at": None,
                    "step_count": len(
                        _scenario_by_id(
                            event.get("scenario_id") or _DEFAULT_SCENARIO_ID
                        )["steps"]
                    ),
                }
            elif event_type == "session_end":
                if active and active.get("session_id") == event.get("session_id"):
                    active = None
            elif active and event.get("session_id") == active.get("session_id"):
                if event.get("step_index") is not None:
                    active["current_step_index"] = int(event["step_index"])
                    active["step_started_at"] = event.get("step_started_at")
            self._last_event = event
        self._active_session = active

    def _safe_alive_rx_nodes(self) -> list[int]:
        try:
            return self._tracker.alive_nodes()
        except Exception:
            return []

    def _registered_nodes(self) -> list[dict]:
        nodes = []
        for node in self._registry.all_nodes():
            nodes.append(
                {
                    "esp_num": node.esp_num,
                    "mac": node.mac,
                    "role": node.role.value,
                }
            )
        return sorted(nodes, key=lambda item: (item["esp_num"] is None, item["esp_num"] or 0))


class CollectionUiServer:
    def __init__(self, logger: CollectionEventLogger) -> None:
        self._logger = logger

    async def run(self) -> None:
        server = await asyncio.start_server(
            self._handle_client,
            COLLECTION_UI_HOST,
            COLLECTION_UI_PORT,
        )
        sockets = ", ".join(str(sock.getsockname()) for sock in server.sockets or [])
        log.info("collection UI listening on %s", sockets)
        async with server:
            await server.serve_forever()

    async def _handle_client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        try:
            request = await _read_request(reader)
            method = request["method"]
            path = request["path"]
            if method == "GET" and path == "/":
                await _send(writer, 200, _HTML_HEADERS, _INDEX_HTML.encode("utf-8"))
            elif method == "GET" and path == "/api/status":
                await self._send_json(writer, 200, self._logger.status())
            elif method == "GET" and path == "/api/scenarios":
                await self._send_json(writer, 200, {"scenarios": self._logger.scenarios()})
            elif method == "GET" and path == "/api/events":
                await self._send_json(writer, 200, {"events": self._logger.recent_events()})
            elif method == "POST" and path == "/api/session":
                payload = _decode_payload(request)
                result = self._logger.handle_session(payload)
                await self._send_json(writer, 200, result)
            elif method == "POST" and path == "/api/events":
                payload = _decode_payload(request)
                result = self._logger.append_event(payload)
                await self._send_json(writer, 200, result)
            else:
                await self._send_json(writer, 404, {"ok": False, "error": "not found"})
        except Exception as exc:
            log.warning("collection UI request failed: %s", exc)
            await self._send_json(writer, 400, {"ok": False, "error": str(exc)})
        finally:
            writer.close()
            await writer.wait_closed()

    async def _send_json(self, writer, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
        await _send(writer, status, _JSON_HEADERS, body)


async def _read_request(reader: asyncio.StreamReader) -> dict:
    head = await reader.readuntil(b"\r\n\r\n")
    lines = head.decode("iso-8859-1").split("\r\n")
    method, raw_path, _ = lines[0].split(" ", 2)
    headers = {}
    for line in lines[1:]:
        if not line or ":" not in line:
            continue
        key, value = line.split(":", 1)
        headers[key.lower()] = value.strip()
    length = int(headers.get("content-length", "0"))
    body = await reader.readexactly(length) if length else b""
    return {
        "method": method.upper(),
        "path": raw_path.split("?", 1)[0],
        "headers": headers,
        "body": body,
    }


def _decode_payload(request: dict) -> dict:
    body = request["body"]
    if not body:
        return {}
    content_type = request["headers"].get("content-type", "")
    if "application/json" in content_type:
        return json.loads(body.decode("utf-8"))
    parsed = parse_qs(body.decode("utf-8"), keep_blank_values=True)
    return {key: values[-1] if values else "" for key, values in parsed.items()}


async def _send(writer, status: int, headers: dict, body: bytes) -> None:
    reason = {
        200: "OK",
        400: "Bad Request",
        404: "Not Found",
    }.get(status, "OK")
    header_lines = [
        f"HTTP/1.1 {status} {reason}",
        f"Content-Length: {len(body)}",
        "Connection: close",
    ]
    header_lines.extend(f"{key}: {value}" for key, value in headers.items())
    writer.write(("\r\n".join(header_lines) + "\r\n\r\n").encode("ascii") + body)
    await writer.drain()


def _scenario_by_id(scenario_id: str) -> dict:
    for scenario in _SCENARIOS:
        if scenario["id"] == scenario_id:
            return scenario
    raise ValueError(f"unknown scenario_id: {scenario_id}")


def _new_session_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]


def _utc_ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _clean_str(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _optional_int(value) -> int | None:
    text = _clean_str(value)
    if text == "":
        return None
    return int(text)


def _int_or_default(value, default: int) -> int:
    parsed = _optional_int(value)
    return default if parsed is None else parsed


def _validate_label_ranges(record: dict) -> None:
    occupancy = record.get("occupancy_label")
    if occupancy is not None and occupancy not in (0, 1):
        raise ValueError("occupancy_label must be 0 or 1")
    location = record.get("location_label")
    if location is not None and not 0 <= location <= 8:
        raise ValueError("location_label must be 0..8")
    guard = record.get("transition_guard_seconds")
    if guard is not None and guard < 0:
        raise ValueError("transition_guard_seconds must be >= 0")


_INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>HERE:O CSI Collection</title>
  <style>
    :root { color-scheme: light; font-family: Arial, sans-serif; }
    body { margin: 0; background: #f7f8fa; color: #20252b; }
    main { max-width: 980px; margin: 0 auto; padding: 18px; }
    h1 { font-size: 24px; margin: 0 0 14px; }
    h2 { font-size: 16px; margin: 0 0 10px; }
    .status, .panel { background: #fff; border: 1px solid #d9dee6; border-radius: 8px; padding: 14px; margin-bottom: 14px; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px; }
    button { min-height: 48px; border: 1px solid #c5ccd6; border-radius: 8px; background: #fff; color: #20252b; font-weight: 700; cursor: pointer; }
    button.primary { background: #145c9e; color: #fff; border-color: #145c9e; }
    button.warn { background: #7a3d10; color: #fff; border-color: #7a3d10; }
    input, select, textarea { width: 100%; box-sizing: border-box; min-height: 40px; border: 1px solid #c5ccd6; border-radius: 6px; padding: 8px; background: #fff; }
    textarea { min-height: 70px; resize: vertical; }
    label { display: block; font-size: 12px; color: #53606d; margin-bottom: 4px; }
    .form-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 10px; }
    .row { display: flex; flex-wrap: wrap; gap: 8px; align-items: end; }
    .row > div { flex: 1 1 180px; }
    .muted { color: #53606d; font-size: 13px; }
    .session { border-left: 4px solid #145c9e; padding-left: 10px; }
    .danger { background: #862929; color: #fff; border-color: #862929; }
    .step-list { display: grid; gap: 6px; margin: 10px 0 0; padding: 0; list-style: none; }
    .step-list li { border: 1px solid #d9dee6; border-radius: 6px; padding: 8px; background: #fbfcfd; }
    .step-list li.active { border-color: #145c9e; background: #edf6ff; }
    pre { white-space: pre-wrap; margin: 0; font-size: 12px; background: #f0f3f6; padding: 10px; border-radius: 6px; max-height: 220px; overflow: auto; }
  </style>
</head>
<body>
<main>
  <h1>HERE:O CSI Collection</h1>
  <section class="status">
    <h2>Status</h2>
    <div id="status" class="muted">Loading...</div>
  </section>

  <section class="panel">
    <h2>Guided Scenario</h2>
    <div class="row">
      <div><label>Scenario</label><select id="scenarioSelect"></select></div>
      <div><label>Operator</label><input id="operator" placeholder="optional"></div>
      <div><label>Session Memo</label><input id="sessionMemo" placeholder="optional"></div>
      <button class="primary" onclick="startSession()">Start</button>
      <button onclick="nextStep()">Next Step</button>
      <button class="danger" onclick="endSession()">End</button>
    </div>
    <div id="session" class="muted session" style="margin-top:12px;">No active session</div>
    <ul id="steps" class="step-list"></ul>
  </section>

  <section class="panel">
    <h2>Quick Events</h2>
    <div class="grid">
      <button onclick="sendEvent({event_type:'vacant_start', occupancy_label:0, person_count:0, memo:'empty room'})">Vacant Start</button>
      <button class="primary" onclick="sendEvent({event_type:'person_entered', occupancy_label:1, person_count:1})">Person Entered</button>
      <button onclick="sendEvent({event_type:'person_exited', occupancy_label:0, person_count:0})">Person Exited</button>
      <button onclick="sendEvent({event_type:'breathing_normal', occupancy_label:1, person_count:1, breathing_label:'normal', posture:'sitting'})">Breathing Normal</button>
      <button onclick="sendEvent({event_type:'breathing_deep', occupancy_label:1, person_count:1, breathing_label:'deep', posture:'sitting'})">Breathing Deep</button>
      <button onclick="sendEvent({event_type:'breathing_hold', occupancy_label:1, person_count:1, breathing_label:'hold', posture:'sitting'})">Breathing Hold</button>
      <button class="warn" onclick="sendEvent({event_type:'bad_segment', memo:'exclude this interval'})">Bad Segment</button>
    </div>
  </section>

  <section class="panel">
    <h2>3x3 Location</h2>
    <div class="grid" id="locationButtons"></div>
  </section>

  <section class="panel">
    <h2>Custom Event</h2>
    <div class="form-grid">
      <div><label>Event Type</label><input id="eventType" value="note"></div>
      <div><label>Occupancy</label><select id="occupancy"><option value="">none</option><option value="0">0 vacant</option><option value="1">1 occupied</option></select></div>
      <div><label>Location</label><select id="location"><option value="">none</option><option>0</option><option>1</option><option>2</option><option>3</option><option>4</option><option>5</option><option>6</option><option>7</option><option>8</option></select></div>
      <div><label>Breathing</label><select id="breathing"><option value="">none</option><option>normal</option><option>deep</option><option>hold</option><option>irregular</option><option>unknown</option></select></div>
      <div><label>Posture</label><select id="posture"><option value="">none</option><option>sitting</option><option>standing</option><option>lying</option><option>moving</option></select></div>
      <div><label>Person Count</label><input id="personCount" type="number" min="0" value=""></div>
    </div>
    <p><label>Memo</label><textarea id="memo"></textarea></p>
    <button class="primary" onclick="sendCustom()">Record Custom Event</button>
  </section>

  <section class="panel">
    <h2>Recent Events</h2>
    <pre id="events"></pre>
  </section>
</main>
<script>
let scenarios = [];
let latestStatus = null;

const locationButtons = document.getElementById('locationButtons');
for (let i = 0; i < 9; i++) {
  const btn = document.createElement('button');
  btn.textContent = 'Grid ' + i;
  btn.onclick = () => sendEvent({event_type:'location_grid_' + i, occupancy_label:1, person_count:1, location_label:i, posture:'standing'});
  locationButtons.appendChild(btn);
}

async function loadScenarios() {
  const data = await (await fetch('/api/scenarios')).json();
  scenarios = data.scenarios || [];
  const select = document.getElementById('scenarioSelect');
  select.innerHTML = '';
  scenarios.forEach(s => {
    const option = document.createElement('option');
    option.value = s.id;
    option.textContent = s.name;
    select.appendChild(option);
  });
}

async function refresh() {
  const status = await (await fetch('/api/status')).json();
  latestStatus = status;
  const raw = status.raw || {};
  document.getElementById('status').innerHTML =
    'Room: <b>' + status.room_id + '</b><br>' +
    'Home: <b>' + (status.home_id || 'unassigned') + '</b><br>' +
    'Run: <b>' + status.run_id + '</b><br>' +
    'Mode: <b>' + status.mode + '</b><br>' +
    'Active RX: <b>' + status.active_rx_nodes.join(', ') + '</b><br>' +
    'Raw CSI files: <b>' + (raw.file_count || 0) + '</b><br>' +
    'Latest CSI: <code>' + (raw.latest_path || 'none yet') + '</code><br>' +
    'Events: <code>' + status.events_path + '</code><br>' +
    'Raw: <code>' + status.raw_dir + '</code>';
  renderSession(status);
  const events = await (await fetch('/api/events')).json();
  document.getElementById('events').textContent = events.events.map(e =>
    e.timestamp + '  ' + e.event_type +
    '  sid=' + (e.session_id || '') +
    '  step=' + (e.step_id || '') +
    '  occ=' + (e.occupancy_label ?? '') +
    '  loc=' + (e.location_label ?? '') +
    '  br=' + (e.breathing_label ?? '') +
    '  ' + (e.memo || '')
  ).join('\\n');
}

function renderSession(status) {
  const session = status.active_session;
  const sessionEl = document.getElementById('session');
  const stepsEl = document.getElementById('steps');
  stepsEl.innerHTML = '';
  if (!session) {
    sessionEl.textContent = 'No active session';
    return;
  }

  const scenario = scenarios.find(s => s.id === session.scenario_id);
  const stepIndex = Number(session.current_step_index);
  const step = scenario && scenario.steps ? scenario.steps[stepIndex] : null;
  let elapsed = 0;
  if (session.step_started_at) {
    elapsed = Math.max(0, Math.floor((Date.now() - Date.parse(session.step_started_at)) / 1000));
  }
  const duration = step ? Number(step.duration_seconds || 0) : 0;
  const remaining = duration > 0 ? Math.max(0, duration - elapsed) : 0;
  sessionEl.innerHTML =
    'Session: <b>' + session.session_id + '</b><br>' +
    'Scenario: <b>' + session.scenario_name + '</b><br>' +
    'Current: <b>' + (step ? step.title : 'none') + '</b><br>' +
    'Elapsed: <b>' + formatSeconds(elapsed) + '</b>' +
    (duration > 0 ? ' / Remaining: <b>' + formatSeconds(remaining) + '</b>' : '');

  if (scenario && scenario.steps) {
    scenario.steps.forEach((item, idx) => {
      const li = document.createElement('li');
      if (idx === stepIndex) li.className = 'active';
      li.textContent = (idx + 1) + '. ' + item.title + ' (' + formatSeconds(item.duration_seconds || 0) + ')';
      stepsEl.appendChild(li);
    });
  }
}

function formatSeconds(total) {
  total = Number(total || 0);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  if (h > 0) return h + 'h ' + m + 'm';
  if (m > 0) return m + 'm ' + s + 's';
  return s + 's';
}

async function postSession(payload) {
  const res = await fetch('/api/session', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload)
  });
  if (!res.ok) alert(await res.text());
  await refresh();
}

async function startSession() {
  await postSession({
    action: 'start',
    scenario_id: document.getElementById('scenarioSelect').value,
    operator: valueOrNull('operator'),
    memo: valueOrNull('sessionMemo') || ''
  });
}

async function nextStep() {
  await postSession({action: 'next_step'});
}

async function endSession() {
  await postSession({action: 'end', memo: valueOrNull('sessionMemo') || ''});
}

async function sendEvent(payload) {
  const res = await fetch('/api/events', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload)
  });
  if (!res.ok) alert(await res.text());
  await refresh();
}

function valueOrNull(id) {
  const value = document.getElementById(id).value;
  return value === '' ? null : value;
}

async function sendCustom() {
  await sendEvent({
    event_type: valueOrNull('eventType') || 'note',
    occupancy_label: valueOrNull('occupancy'),
    location_label: valueOrNull('location'),
    breathing_label: valueOrNull('breathing'),
    posture: valueOrNull('posture'),
    person_count: valueOrNull('personCount'),
    memo: valueOrNull('memo') || ''
  });
}

loadScenarios().then(refresh);
setInterval(refresh, 3000);
</script>
</body>
</html>
"""
