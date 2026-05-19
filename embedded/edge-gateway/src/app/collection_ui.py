import asyncio
import json
import logging
import time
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

_LIVE_RAW_STALE_SECONDS = 10.0
_LIVE_NODE_READY_MIN_COUNT = 8
_LIVE_NODE_STALE_SECONDS = 90.0
_EVENT_MATCH_WINDOW_MS = 10000
_EVENT_MATCH_CONTEXT_LIMIT = 24
_RAW_OPTIONAL_EVENT_TYPES = {
    "baseline_rest_start",
    "baseline_rest_end",
    "control_timesync",
    "control_scan_active",
    "control_stop",
    "control_start_scan",
    "control_stop_scan",
    "control_prepare_scan",
    "control_role_resync",
    "control_hello_probe",
}

_DEFAULT_SCENARIO_ID = "m1_vacant"
_SCENARIOS = [
    {
        "id": "m1_vacant",
        "name": "M1 공실 수집",
        "description": "사람이 없는 상태를 별도 라벨로 수집합니다.",
        "steps": [
            {
                "id": "m1_vacant_collect",
                "title": "공실 상태 유지",
                "duration_seconds": 600,
                "event": {
                    "event_type": "m1_vacant_start",
                    "state_label": "vacant_stable",
                    "motion_state": "stationary",
                    "transition_phase": "stable",
                    "occupancy_label": 0,
                    "person_count": 0,
                    "memo": "M1 공실 수집 시작",
                },
            },
        ],
    },
    {
        "id": "m1_occupied",
        "name": "M1 재실 수집",
        "description": "1인 재실 상태를 별도 라벨로 수집합니다.",
        "steps": [
            {
                "id": "m1_occupied_collect",
                "title": "1인 재실 상태 유지",
                "duration_seconds": 600,
                "event": {
                    "event_type": "m1_occupied_start",
                    "state_label": "occupied_stationary",
                    "motion_state": "stationary",
                    "transition_phase": "stable",
                    "occupancy_label": 1,
                    "person_count": 1,
                    "posture": "standing",
                    "memo": "M1 재실 수집 시작",
                },
            },
        ],
    },
    {
        "id": "m1_legacy_occupancy_basic",
        "name": "M1 재실 여부 기본 수집",
        "description": "빈 방, 1인 재실, 퇴실 후 빈 방 라벨을 수집합니다.",
        "steps": [
            {
                "id": "vacant_before",
                "title": "입실 전 빈 방",
                "duration_seconds": 120,
                "event": {
                    "event_type": "vacant_start",
                    "occupancy_label": 0,
                    "person_count": 0,
                    "memo": "시나리오 단계: 입실 전 빈 방",
                },
            },
            {
                "id": "person_entered",
                "title": "1명 입실",
                "duration_seconds": 15,
                "event": {
                    "event_type": "person_entered",
                    "occupancy_label": 1,
                    "person_count": 1,
                    "memo": "시나리오 단계: 1명 입실",
                },
            },
            {
                "id": "occupied_static",
                "title": "재실 상태 유지",
                "duration_seconds": 180,
                "event": {
                    "event_type": "occupied_static",
                    "occupancy_label": 1,
                    "person_count": 1,
                    "memo": "시나리오 단계: 재실 상태 유지",
                },
            },
            {
                "id": "person_exited",
                "title": "퇴실",
                "duration_seconds": 15,
                "event": {
                    "event_type": "person_exited",
                    "occupancy_label": 0,
                    "person_count": 0,
                    "memo": "시나리오 단계: 퇴실",
                },
            },
            {
                "id": "vacant_after",
                "title": "퇴실 후 빈 방",
                "duration_seconds": 120,
                "event": {
                    "event_type": "vacant_after",
                    "occupancy_label": 0,
                    "person_count": 0,
                    "memo": "시나리오 단계: 퇴실 후 빈 방",
                },
            },
        ],
    },
    {
        "id": "m3_location_3x3",
        "name": "M3 위치 3x3 수집",
        "description": "1명이 3x3 격자 각 위치에 서 있는 라벨을 수집합니다.",
        "steps": [
            {
                "id": f"grid_{idx}",
                "title": f"{idx}번 위치에 서기",
                "duration_seconds": 120,
                "event": {
                    "event_type": f"location_grid_{idx}",
                    "occupancy_label": 1,
                    "location_label": idx,
                    "location_schema": "3x3",
                    "grid_shape": [3, 3],
                    "person_count": 1,
                    "posture": "standing",
                    "memo": f"시나리오 단계: {idx}번 위치",
                },
            }
            for idx in range(9)
        ],
    },
    {
        "id": "m3_location_2x2",
        "name": "M3 위치 2x2 수집",
        "description": "작은 방용 2x2 위치 라벨을 수집합니다.",
        "steps": [
            {
                "id": f"grid_2x2_{idx}",
                "title": f"{idx}번 2x2 위치에 서기",
                "duration_seconds": 120,
                "event": {
                    "event_type": f"location_grid_2x2_{idx}",
                    "occupancy_label": 1,
                    "location_label": idx,
                    "location_schema": "2x2",
                    "grid_shape": [2, 2],
                    "person_count": 1,
                    "posture": "standing",
                    "memo": f"시나리오 단계: 2x2 {idx}번 위치",
                },
            }
            for idx in range(4)
        ],
    },
    {
        "id": "m2_breathing_basic",
        "name": "M2 호흡 기본 수집",
        "description": "일반 호흡, 깊은 호흡, 숨 참기, 회복 호흡 라벨을 수집합니다.",
        "steps": [
            {
                "id": "breathing_subject_ready",
                "title": "측정자 입실 및 착석",
                "duration_seconds": 15,
                "event": {
                    "event_type": "person_entered",
                    "occupancy_label": 1,
                    "person_count": 1,
                    "posture": "sitting",
                    "memo": "시나리오 단계: 측정자 입실 및 착석",
                },
            },
            {
                "id": "breathing_normal",
                "title": "일반 호흡",
                "duration_seconds": 180,
                "event": {
                    "event_type": "breathing_normal",
                    "occupancy_label": 1,
                    "person_count": 1,
                    "breathing_label": "normal",
                    "posture": "sitting",
                    "memo": "시나리오 단계: 일반 호흡",
                },
            },
            {
                "id": "breathing_deep",
                "title": "깊은 호흡",
                "duration_seconds": 120,
                "event": {
                    "event_type": "breathing_deep",
                    "occupancy_label": 1,
                    "person_count": 1,
                    "breathing_label": "deep",
                    "posture": "sitting",
                    "memo": "시나리오 단계: 깊은 호흡",
                },
            },
            {
                "id": "breathing_hold",
                "title": "숨 참기",
                "duration_seconds": 30,
                "event": {
                    "event_type": "breathing_hold",
                    "occupancy_label": 1,
                    "person_count": 1,
                    "breathing_label": "hold",
                    "posture": "sitting",
                    "memo": "시나리오 단계: 숨 참기",
                },
            },
            {
                "id": "breathing_recovery",
                "title": "일반 호흡 회복",
                "duration_seconds": 180,
                "event": {
                    "event_type": "breathing_recovery",
                    "occupancy_label": 1,
                    "person_count": 1,
                    "breathing_label": "normal",
                    "posture": "sitting",
                    "memo": "시나리오 단계: 일반 호흡 회복",
                },
            },
        ],
    },
    {
        "id": "baseline_duration_sweep",
        "name": "Baseline 시간 비교 수집",
        "description": "10분부터 72시간까지 baseline 성능 비교용 체크포인트를 기록합니다.",
        "steps": [
            {
                "id": "baseline_start",
                "title": "Baseline 시작",
                "duration_seconds": 0,
                "event": {
                    "event_type": "baseline_sweep_start",
                    "occupancy_label": 0,
                    "person_count": 0,
                    "memo": "시나리오 단계: baseline 시작",
                },
            },
            *[
                {
                    "id": f"baseline_{label}",
                    "title": f"Baseline 체크포인트 {title}",
                    "duration_seconds": seconds,
                    "event": {
                        "event_type": "baseline_checkpoint",
                        "occupancy_label": 0,
                        "person_count": 0,
                        "baseline_window_seconds": seconds,
                        "memo": f"시나리오 단계: baseline 체크포인트 {title}",
                    },
                }
                for label, title, seconds in [
                    ("10m", "10분", 600),
                    ("30m", "30분", 1800),
                    ("1h", "1시간", 3600),
                    ("3h", "3시간", 10800),
                    ("6h", "6시간", 21600),
                    ("12h", "12시간", 43200),
                    ("24h", "24시간", 86400),
                    ("72h", "72시간", 259200),
                ]
            ],
        ],
    },
]

_DOOR_WALL_SCENARIO = {
    "id": "m3_location_door_wall",
    "name": "M3 location door/wall 2-zone",
    "description": "Collect occupied location labels with two stable zones: door_side and wall_side.",
    "steps": [
        {
            "id": "door_side",
            "title": "door_side occupied",
            "duration_seconds": 180,
            "event": {
                "event_type": "location_door_side",
                "state_label": "occupied_door_side",
                "motion_state": "stationary",
                "transition_phase": "stable",
                "occupancy_label": 1,
                "location_label": 0,
                "location_schema": "door_wall",
                "grid_shape": [1, 2],
                "person_count": 1,
                "posture": "standing",
                "memo": "M3 two-zone location: door_side",
            },
        },
        {
            "id": "wall_side",
            "title": "wall_side occupied",
            "duration_seconds": 180,
            "event": {
                "event_type": "location_wall_side",
                "state_label": "occupied_wall_side",
                "motion_state": "stationary",
                "transition_phase": "stable",
                "occupancy_label": 1,
                "location_label": 1,
                "location_schema": "door_wall",
                "grid_shape": [1, 2],
                "person_count": 1,
                "posture": "standing",
                "memo": "M3 two-zone location: wall_side",
            },
        },
    ],
}

_QUICK_LABEL_SCENARIOS = [
    {
        "id": "quick_empty_none_unknown",
        "name": "Quick label: empty / no location / no breathing",
        "description": "Single-label capture for vacant room samples.",
        "steps": [
            {
                "id": "quick_empty_collect",
                "title": "empty / no location / no breathing",
                "duration_seconds": 0,
                "event": {
                    "event_type": "empty_none_unknown",
                    "state_label": "empty_none_unknown",
                    "motion_state": "stationary",
                    "transition_phase": "stable",
                    "occupancy_label": 0,
                    "person_count": 0,
                    "location_label": None,
                    "location_schema": None,
                    "grid_shape": None,
                    "memo": "quick label session: empty / no location / no breathing",
                },
            },
        ],
    },
    {
        "id": "quick_occupied_door_side_breathing_normal",
        "name": "Quick label: occupied / door side / normal breathing",
        "description": "Single-label capture for occupied door-side normal-breathing samples.",
        "steps": [
            {
                "id": "quick_door_normal_collect",
                "title": "occupied / door side / normal breathing",
                "duration_seconds": 0,
                "event": {
                    "event_type": "occupied_door_side_breathing_normal",
                    "state_label": "occupied_door_side_breathing_normal",
                    "motion_state": "stationary",
                    "transition_phase": "stable",
                    "door_state": "closed",
                    "occupancy_label": 1,
                    "person_count": 1,
                    "location_label": 0,
                    "location_schema": "door_wall",
                    "grid_shape": [1, 2],
                    "breathing_label": "normal",
                    "memo": "quick label session: occupied / door_side / normal breathing",
                },
            },
        ],
    },
    {
        "id": "quick_occupied_wall_side_breathing_normal",
        "name": "Quick label: occupied / wall side / normal breathing",
        "description": "Single-label capture for occupied wall-side normal-breathing samples.",
        "steps": [
            {
                "id": "quick_wall_normal_collect",
                "title": "occupied / wall side / normal breathing",
                "duration_seconds": 0,
                "event": {
                    "event_type": "occupied_wall_side_breathing_normal",
                    "state_label": "occupied_wall_side_breathing_normal",
                    "motion_state": "stationary",
                    "transition_phase": "stable",
                    "door_state": "closed",
                    "occupancy_label": 1,
                    "person_count": 1,
                    "location_label": 1,
                    "location_schema": "door_wall",
                    "grid_shape": [1, 2],
                    "breathing_label": "normal",
                    "memo": "quick label session: occupied / wall_side / normal breathing",
                },
            },
        ],
    },
    {
        "id": "quick_bad_segment",
        "name": "Quick label: bad segment",
        "description": "Single-label capture for segments that should be excluded or reviewed.",
        "steps": [
            {
                "id": "quick_bad_segment_collect",
                "title": "bad segment",
                "duration_seconds": 0,
                "event": {
                    "event_type": "bad_segment",
                    "state_label": "bad_segment",
                    "motion_state": "unknown",
                    "transition_phase": "invalid",
                    "memo": "quick label session: bad segment",
                },
            },
        ],
    },
]

_SCENARIOS = [
    scenario
    for scenario in _SCENARIOS
    if scenario.get("id") not in {"m3_location_3x3", "m3_location_2x2"}
]
_SCENARIOS.insert(3, _DOOR_WALL_SCENARIO)
_SCENARIOS.extend(_QUICK_LABEL_SCENARIOS)


class CollectionEventLogger:
    """Append-only sidecar labels for raw CSI collection sessions."""

    def __init__(
        self,
        state: State,
        registry: NodeRegistry,
        tracker: NodeTracker,
        role_controller=None,
    ) -> None:
        self._state = state
        self._registry = registry
        self._tracker = tracker
        self._role_controller = role_controller
        self._last_event: dict | None = None
        self._active_session: dict | None = None
        self._ui_started_at = datetime.now(timezone.utc)
        self._recover_recent_state()

    def status(self) -> dict:
        room_id = self._room_id()
        date_key = self._date_key()
        day_dir = self._day_dir(room_id, date_key)
        raw_summary = self._raw_summary(day_dir)
        active_rx_nodes = self._safe_alive_rx_nodes()
        registered_nodes = self._registered_nodes()
        connectivity_summary = self._connectivity_summary(
            registered_nodes,
            active_rx_nodes,
            raw_summary,
        )
        timestamp_ms, timestamp = _utc_now()
        return {
            "timestamp_ms": timestamp_ms,
            "timestamp": timestamp,
            "home_id": self._state.home_id,
            "room_id": room_id,
            "run_id": self._run_id(room_id, date_key),
            "mode": self._state.mode.value,
            "events_path": str(day_dir / "events.jsonl"),
            "raw_dir": str(day_dir),
            "raw": raw_summary,
            "active_rx_nodes": active_rx_nodes,
            "registered_nodes": registered_nodes,
            "connectivity": connectivity_summary,
            "station": connectivity_summary,
            "last_event": self._last_event,
            "active_session": self._active_session,
            "guard_seconds": COLLECTION_EVENT_GUARD_SECONDS,
        }

    def scenarios(self) -> list[dict]:
        return [
            scenario
            for scenario in _SCENARIOS
            if not scenario["id"].startswith("m1_legacy_")
        ]

    def handle_control(self, payload: dict) -> dict:
        action = _clean_str(payload.get("action")).lower()
        if not action:
            raise ValueError("action is required")
        if self._role_controller is None:
            raise ValueError("role controller is not available")

        ok = True
        detail = ""
        event_type = f"control_{action}"
        if action == "timesync":
            ok = bool(self._role_controller.sync_time(force=True, reason="ui"))
            detail = "TIMESYNC broadcast requested"
        elif action == "scan_active":
            candidates = self._role_candidates()
            target_ips = [node.ip for node in candidates if _clean_str(node.ip)]
            self._role_controller.set_scan_active(
                self._state.is_scanning,
                target_ips=target_ips,
            )
            detail = f"SET_SCAN_ACTIVE resent active={self._state.is_scanning}"
        elif action == "start_scan":
            detail = self._start_scan("ui-control")
        elif action == "stop_scan":
            detail = self._stop_scan("ui-control")
        elif action == "prepare_scan":
            detail = self._prepare_scan()
        elif action == "stop":
            candidates = self._role_candidates()
            target_ips = [node.ip for node in candidates if _clean_str(node.ip)]
            self._role_controller.stop_all(target_ips=target_ips)
            self._role_controller.force_all_rx(candidates, persistent=False)
            detail = "STOP requested and all nodes forced RX"
        elif action == "hello_probe":
            candidates = self._role_candidates()
            target_ips = [node.ip for node in candidates if _clean_str(node.ip)]
            self._role_controller.sync_time(force=True, reason="ui-hello-probe")
            self._role_controller.set_scan_active(
                self._state.is_scanning,
                target_ips=target_ips,
            )
            detail = "HELLO probe requested via TIMESYNC and scan-active rebroadcast"
        elif action == "role_resync":
            tx_node, candidates = self._role_resync()
            if tx_node is None:
                ok = False
                detail = "no alive paired nodes for role resync"
            else:
                detail = (
                    f"role resync sent tx={tx_node.mac} "
                    f"nodes={len(candidates)}"
                )
        else:
            raise ValueError(f"unknown control action: {action}")

        event = self.append_event(
            {
                "event_type": event_type,
                "event_phase": "control",
                "memo": detail,
                "allow_offline": True,
            }
        )["event"]
        return {"ok": ok, "action": action, "detail": detail, "event": event}

    def _role_candidates(self):
        nodes = [
            node
            for node in self._registry.alive_nodes(_LIVE_NODE_STALE_SECONDS)
            if node.esp_num is not None and _clean_str(node.ip)
        ]
        return sorted(
            nodes,
            key=lambda node: (node.esp_num is None, node.esp_num or 0, node.mac),
        )

    def _role_resync(self):
        nodes = self._role_candidates()
        if not nodes:
            return None, []

        preferred_tx_mac = self._initial_tx_mac()
        tx_node = None
        if preferred_tx_mac:
            tx_node = next(
                (
                    node
                    for node in nodes
                    if _normalize_mac(node.mac) == preferred_tx_mac
                ),
                None,
            )

        if tx_node is None:
            current_tx = self._registry.get_tx()
            current_tx_mac = _normalize_mac(current_tx.mac) if current_tx else ""
            if current_tx_mac:
                tx_node = next(
                    (
                        node
                        for node in nodes
                        if _normalize_mac(node.mac) == current_tx_mac
                    ),
                    None,
                )

        if tx_node is None:
            tx_node = nodes[0]
        tx_mac = _normalize_mac(tx_node.mac)
        if not self._role_controller.apply_single_tx(
            tx_mac,
            nodes,
            persistent=False,
        ):
            return None, nodes
        return tx_node, nodes

    def _initial_tx_mac(self) -> str | None:
        home_id = _clean_str(self._state.home_id)
        if not home_id:
            return None
        path = Path.home() / ".local/state/edge-gateway/initial_tx.json"
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        home = (payload.get("homes") or {}).get(home_id) or {}
        return _normalize_mac(home.get("mac")) or None

    def _prepare_scan(self) -> str:
        candidates = self._role_candidates()
        target_ips = [node.ip for node in candidates if _clean_str(node.ip)]
        self._role_controller.sync_time(
            force=True,
            reason="ui-prepare-scan",
            target_ips=target_ips,
        )
        self._role_controller.set_scan_active(
            self._state.is_scanning,
            target_ips=target_ips,
        )
        tx_node, candidates = self._role_resync()
        if tx_node is None:
            return "scan readiness requested; no alive paired nodes for role resync"
        return f"scan readiness requested tx={tx_node.mac} nodes={len(candidates)}"

    def _start_scan(self, reason: str) -> str:
        self._state.transition("START_SCAN", "BASELINE_LEARNING")
        self._state.set_baseline_trigger("UI_COLLECTION")
        candidates = self._role_candidates()
        target_ips = [node.ip for node in candidates if _clean_str(node.ip)]
        self._role_controller.sync_time(force=True, reason=reason, target_ips=target_ips)
        self._role_controller.set_scan_active(True, target_ips=target_ips)
        tx_node, candidates = self._role_resync()
        if tx_node is None:
            return "baseline learning start requested active=true; no alive paired nodes for role resync"
        return f"baseline learning start requested active=true tx={tx_node.mac} nodes={len(candidates)}"

    def _stop_scan(self, reason: str) -> str:
        self._state.transition("STOP_SCAN", "IDLE")
        candidates = self._role_candidates()
        target_ips = [node.ip for node in candidates if _clean_str(node.ip)]
        self._role_controller.set_scan_active(False, target_ips=target_ips)
        self._role_controller.stop_all(target_ips=target_ips)
        self._role_controller.force_all_rx(candidates, persistent=False)
        return f"scan stop requested active=false reason={reason}"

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
        now_ms, now = _utc_now()
        duration_minutes = _duration_minutes(payload.get("duration_minutes"))
        target_ended_at_ms = (
            now_ms + duration_minutes * 60 * 1000 if duration_minutes is not None else None
        )
        target_ended_at = (
            _utc_from_ms(target_ended_at_ms) if target_ended_at_ms is not None else None
        )
        self._active_session = {
            "session_id": _new_session_id(),
            "scenario_id": scenario["id"],
            "scenario_name": scenario["name"],
            "started_at_ms": now_ms,
            "started_at": now,
            "ended_at": None,
            "ended_at_ms": None,
            "operator": _clean_str(payload.get("operator")) or None,
            "memo": _clean_str(payload.get("memo")) or "",
            "collection_room_alias": _clean_str(payload.get("collection_room_alias")) or None,
            "door_position": _clean_str(payload.get("door_position")) or "south",
            "current_step_index": -1,
            "step_started_at": None,
            "step_started_at_ms": None,
            "step_count": len(scenario["steps"]),
            "target_duration_minutes": duration_minutes,
            "target_ended_at_ms": target_ended_at_ms,
            "target_ended_at": target_ended_at,
            "scan_started_by_session": _truthy(payload.get("activate_scan")),
        }

        scan_detail = None
        try:
            if self._active_session["scan_started_by_session"]:
                scan_detail = self._start_scan("session-start")

            start_event = self.append_event(
                {
                    "event_type": "session_start",
                    "allow_offline": True,
                    "memo": _clean_str(payload.get("memo")) or f"scenario={scenario['id']}",
                    "collection_room_alias": self._active_session["collection_room_alias"],
                    "door_position": self._active_session["door_position"],
                    "collection_duration_minutes": duration_minutes,
                    "session_target_ended_at_ms": target_ended_at_ms,
                    "session_target_ended_at": target_ended_at,
                }
            )
            step_event = self.advance_step({"memo": "첫 시나리오 단계", "allow_offline": True})
        except Exception:
            if self._active_session and self._active_session.get("scan_started_by_session"):
                try:
                    self._stop_scan("session-start-failed")
                except Exception:
                    pass
            self._active_session = None
            raise
        return {
            "ok": True,
            "session": self._active_session,
            "scan_detail": scan_detail,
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
        step_started_at_ms, step_started_at = _utc_now()
        self._active_session["current_step_index"] = next_index
        self._active_session["step_started_at"] = step_started_at
        self._active_session["step_started_at_ms"] = step_started_at_ms

        event_payload = dict(step["event"])
        event_payload["event_phase"] = "step_start"
        if _truthy(payload.get("allow_offline")):
            event_payload["allow_offline"] = True
        if _clean_str(payload.get("memo")):
            event_payload["memo"] = _clean_str(payload.get("memo"))
        return self.append_event(event_payload)

    def end_session(self, payload: dict) -> dict:
        if self._active_session is None:
            raise ValueError("no active collection session")

        session = self._active_session
        ended_at_ms, ended_at = _utc_now()
        session["ended_at_ms"] = ended_at_ms
        session["ended_at"] = ended_at
        result = self.append_event(
            {
                "event_type": "session_end",
                "event_phase": "session_end",
                "allow_offline": True,
                "memo": _clean_str(payload.get("memo")) or "session ended",
            }
        )
        stop_detail = None
        if session.get("scan_started_by_session") and not _truthy(payload.get("keep_scan_active")):
            stop_detail = self._stop_scan("session-end")
        self._active_session = None
        return {"ok": True, "session": session, "event": result["event"], "scan_detail": stop_detail}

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
        event_phase = _clean_str(payload.get("event_phase"))
        allow_offline = _truthy(payload.get("allow_offline")) or (
            event_type in _RAW_OPTIONAL_EVENT_TYPES
            or event_type in {"session_start", "session_end"}
            or event_phase in {"step_start", "session_end", "rest_start", "rest_end"}
        )
        if (
            self._state.mode.value == "BASELINE_LEARNING"
            and not raw_summary.get("is_live")
            and not allow_offline
        ):
            raise ValueError(
                "baseline capture is not active yet; wait until Live Raw CSI is receiving"
            )
        timestamp_ms, timestamp = _utc_now()
        # Event labels are source-of-truth timestamps. Raw CSI matching is done
        # after capture finishes, when the full jsonl stream is available.
        raw_live_path = raw_summary["latest_path"] if raw_summary.get("is_live") else None

        record = {
            "event_id": uuid.uuid4().hex,
            "timestamp_ms": timestamp_ms,
            "timestamp": timestamp,
            "event_type": event_type,
            "event_phase": _clean_str(payload.get("event_phase")) or None,
            "room_id": room_id,
            "collection_room_alias": _clean_str(payload.get("collection_room_alias")) or None,
            "door_position": _clean_str(payload.get("door_position")) or None,
            "home_id": self._state.home_id,
            "run_id": self._run_id(room_id, date_key),
            "mode": self._state.mode.value,
            "label_source": "operator",
            **session_context,
            "transition_guard_seconds": _int_or_default(
                payload.get("transition_guard_seconds"),
                COLLECTION_EVENT_GUARD_SECONDS,
            ),
            "collection_duration_minutes": _optional_int(
                payload.get("collection_duration_minutes")
            )
            if _clean_str(payload.get("collection_duration_minutes")) != ""
            else (
                self._active_session.get("target_duration_minutes")
                if self._active_session
                else None
            ),
            "session_target_ended_at_ms": _optional_int(
                payload.get("session_target_ended_at_ms")
            )
            if _clean_str(payload.get("session_target_ended_at_ms")) != ""
            else (
                self._active_session.get("target_ended_at_ms")
                if self._active_session
                else None
            ),
            "session_target_ended_at": _clean_str(payload.get("session_target_ended_at"))
            or (
                self._active_session.get("target_ended_at")
                if self._active_session
                else None
            ),
            "occupancy_label": _optional_int(payload.get("occupancy_label")),
            "location_label": _optional_int(payload.get("location_label")),
            "location_schema": _location_schema(payload),
            "grid_shape": _grid_shape(payload),
            "room_width_m": _optional_float(payload.get("room_width_m")),
            "room_height_m": _optional_float(payload.get("room_height_m")),
            "room_x_norm": _optional_float(payload.get("room_x_norm")),
            "room_y_norm": _optional_float(payload.get("room_y_norm")),
            "room_x_m": _optional_float(payload.get("room_x_m")),
            "room_y_m": _optional_float(payload.get("room_y_m")),
            "sensing_roi_x_norm": _optional_float(payload.get("sensing_roi_x_norm")),
            "sensing_roi_y_norm": _optional_float(payload.get("sensing_roi_y_norm")),
            "floorplan_x_norm": _optional_float(payload.get("floorplan_x_norm")),
            "floorplan_y_norm": _optional_float(payload.get("floorplan_y_norm")),
            "breathing_label": _clean_str(payload.get("breathing_label")) or None,
            "baseline_window_seconds": _optional_int(payload.get("baseline_window_seconds")),
            "posture": _clean_str(payload.get("posture")) or None,
            "person_count": _optional_int(payload.get("person_count")),
            "state_label": _clean_str(payload.get("state_label")) or None,
            "motion_state": _clean_str(payload.get("motion_state")) or None,
            "transition_phase": _clean_str(payload.get("transition_phase")) or None,
            "door_state": _clean_str(payload.get("door_state")) or None,
            "target_location_label": _optional_int(payload.get("target_location_label")),
            "target_location_schema": _clean_str(payload.get("target_location_schema")) or None,
            "settle_guard_seconds": _optional_int(payload.get("settle_guard_seconds")),
            "breathing_phase": _clean_str(payload.get("breathing_phase")) or None,
            "memo": _clean_str(payload.get("memo")) or "",
            "raw_csi_file_count": raw_summary["file_count"],
            "raw_csi_path_at_event": raw_live_path,
            "event_csi_match_status": "pending_postprocess",
            "latest_raw_csi_path": None,
            "latest_raw_csi_history_path": raw_summary["latest_path"],
            "latest_raw_csi_is_live": bool(raw_summary.get("is_live")),
            "latest_raw_csi_age_seconds": raw_summary.get("latest_age_seconds"),
            "latest_raw_csi_frame": None,
            "latest_raw_csi_context": [],
            "event_to_latest_raw_csi_delta_ms": None,
            "matched_raw_csi_frame": None,
            "matched_raw_csi_context": [],
            "matched_raw_csi_window_ms": None,
            "matched_raw_csi_window_frame_count": None,
            "matched_raw_csi_within_window": None,
            "event_to_matched_raw_csi_delta_ms": None,
            "event_to_matched_raw_csi_abs_delta_ms": None,
            "active_rx_nodes": self._safe_alive_rx_nodes(),
            "registered_nodes": self._registered_nodes(),
        }
        _validate_label_ranges(record)
        self._validate_event_consistency(record, day_dir)

        path = day_dir / "events.jsonl"
        with path.open("a", encoding="utf-8") as fp:
            fp.write(json.dumps(record, ensure_ascii=True, separators=(",", ":")) + "\n")

        self._last_event = record
        log.info(
            "collection event recorded: type=%s ts=%s mode=%s "
            "state=%s motion=%s transition=%s loc=%s target=%s "
            "raw_live=%s raw_path=%s active_rx=%s path=%s match_status=%s",
            event_type,
            timestamp,
            record.get("mode"),
            record.get("state_label"),
            record.get("motion_state"),
            record.get("transition_phase"),
            record.get("location_label"),
            record.get("target_location_label"),
            record.get("latest_raw_csi_is_live"),
            record.get("raw_csi_path_at_event"),
            record.get("active_rx_nodes"),
            path,
            record.get("event_csi_match_status"),
        )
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

    def _validate_event_consistency(self, record: dict, day_dir: Path) -> None:
        if not record.get("breathing_label"):
            return
        if record.get("person_count") is not None and int(record["person_count"]) <= 0:
            raise ValueError("breathing event requires person_count > 0")
        if record.get("occupancy_label") == 0:
            raise ValueError("breathing event cannot be recorded while vacant")
        if record.get("occupancy_label") == 1:
            return
        current_occupancy = self._current_occupancy_label(day_dir)
        if current_occupancy != 1:
            raise ValueError(
                "breathing event requires an occupied state first; record person_entered before breathing"
            )

    def _current_occupancy_label(self, day_dir: Path) -> int | None:
        path = day_dir / "events.jsonl"
        if not path.exists():
            return None
        try:
            lines = path.read_text(encoding="utf-8").splitlines()[-200:]
        except OSError:
            return None
        for line in reversed(lines):
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("occupancy_label") is not None:
                return int(event["occupancy_label"])
        return None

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
            "step_started_at_ms": session.get("step_started_at_ms") if session else None,
            "step_started_at": session.get("step_started_at") if session else None,
            "operator": session.get("operator") if session else None,
            "collection_room_alias": _clean_str(payload.get("collection_room_alias"))
            or (session.get("collection_room_alias") if session else None),
            "door_position": _clean_str(payload.get("door_position"))
            or (session.get("door_position") if session else None),
        }

    def _raw_summary(self, day_dir: Path) -> dict:
        files = sorted(day_dir.glob("csi_stream_*.jsonl")) if day_dir.exists() else []
        if not files:
            return {
                "file_count": 0,
                "latest_path": None,
                "latest_size_bytes": 0,
                "latest_modified_at": None,
                "latest_line_count": 0,
                "latest_tail": [],
                "latest_age_seconds": None,
                "is_live": False,
                "ui_started_at": self._ui_started_at.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
            }

        latest = max(files, key=lambda path: path.stat().st_mtime)
        stat = latest.stat()
        modified_at = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
        age_seconds = max(
            0.0,
            (datetime.now(timezone.utc) - modified_at).total_seconds(),
        )
        is_current_process_file = modified_at >= self._ui_started_at
        is_live = is_current_process_file and age_seconds <= _LIVE_RAW_STALE_SECONDS
        return {
            "file_count": len(files),
            "latest_path": str(latest),
            "latest_size_bytes": stat.st_size,
            "latest_line_count": None,
            "latest_tail": _tail_jsonl(latest, limit=3) if is_live else [],
            "latest_age_seconds": round(age_seconds, 1),
            "is_live": is_live,
            "is_current_process_file": is_current_process_file,
            "ui_started_at": self._ui_started_at.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
            "latest_modified_at": modified_at.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]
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
                    "started_at_ms": event.get("timestamp_ms"),
                    "started_at": event.get("timestamp"),
                    "ended_at": None,
                    "ended_at_ms": None,
                    "operator": event.get("operator"),
                    "memo": event.get("memo") or "",
                    "collection_room_alias": event.get("collection_room_alias"),
                    "door_position": event.get("door_position") or "south",
                    "current_step_index": -1,
                    "step_started_at": None,
                    "step_started_at_ms": None,
                    "target_duration_minutes": event.get("collection_duration_minutes"),
                    "target_ended_at_ms": event.get("session_target_ended_at_ms"),
                    "target_ended_at": event.get("session_target_ended_at"),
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
                    active["step_started_at_ms"] = event.get("step_started_at_ms")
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
            last_seen_age = None
            if node.last_seen:
                last_seen_age = round(max(0.0, time.time() - node.last_seen), 1)
            nodes.append(
                {
                    "esp_num": node.esp_num,
                    "mac": node.mac,
                    "role": node.role.value,
                    "ip": node.ip,
                    "last_seen_age_seconds": last_seen_age,
                }
            )
        return sorted(nodes, key=lambda item: (item["esp_num"] is None, item["esp_num"] or 0))

    def _connectivity_summary(
        self,
        registered_nodes: list[dict],
        active_rx_nodes: list[int],
        raw_summary: dict,
    ) -> dict:
        registered_by_mac = {
            mac: node
            for node in registered_nodes
            if (mac := _normalize_mac(node.get("mac")))
        }
        live_by_mac = {
            node.mac.strip().upper(): node
            for node in self._registry.alive_nodes(_LIVE_NODE_STALE_SECONDS)
            if _normalize_mac(node.mac)
        }
        live_set = set(live_by_mac)
        registered_set = set(registered_by_mac)
        matched_macs = sorted(live_set & registered_set)
        missing_macs = sorted(registered_set - live_set)
        unknown_macs = sorted(live_set - registered_set)
        active_rx_set = set(active_rx_nodes)
        live_nodes = [
            {
                "esp_num": registered_by_mac[mac].get("esp_num"),
                "mac": mac,
                "role": registered_by_mac[mac].get("role"),
                "ip": registered_by_mac[mac].get("ip") or live_by_mac[mac].ip,
                "last_seen_age_seconds": registered_by_mac[mac].get("last_seen_age_seconds"),
                "has_recent_csi": registered_by_mac[mac].get("esp_num") in active_rx_set,
            }
            for mac in matched_macs
        ]
        missing_nodes = [
            {
                "esp_num": registered_by_mac[mac].get("esp_num"),
                "mac": mac,
                "role": registered_by_mac[mac].get("role"),
                "ip": registered_by_mac[mac].get("ip"),
                "last_seen_age_seconds": registered_by_mac[mac].get("last_seen_age_seconds"),
                "has_recent_csi": registered_by_mac[mac].get("esp_num") in active_rx_set,
            }
            for mac in missing_macs
        ]
        unknown_nodes = [
            {
                "esp_num": live_by_mac[mac].esp_num,
                "mac": mac,
                "role": live_by_mac[mac].role.value,
                "ip": live_by_mac[mac].ip,
                "last_seen_age_seconds": round(max(0.0, time.time() - live_by_mac[mac].last_seen), 1),
            }
            for mac in unknown_macs
        ]

        mode = self._state.mode.value
        matched_count = len(matched_macs)
        registered_count = len(registered_set)
        min_required = min(_LIVE_NODE_READY_MIN_COUNT, registered_count) if registered_count else _LIVE_NODE_READY_MIN_COUNT
        can_start_collection = False
        if mode == "BASELINE_LEARNING" and raw_summary.get("is_live"):
            readiness = "collecting"
            readiness_text = "수집 중"
        elif mode != "IDLE":
            readiness = "busy"
            readiness_text = f"대기 필요: 현재 모드 {mode}"
        elif registered_count <= 0:
            readiness = "unknown"
            readiness_text = "대기 필요: 등록된 ESP 없음"
        elif matched_count >= min_required:
            readiness = "ready"
            readiness_text = "수집 가능"
            can_start_collection = True
        elif matched_count > 0:
            readiness = "partial"
            readiness_text = f"대기 필요: ESP {matched_count}/{min_required} 활성"
        else:
            readiness = "offline"
            readiness_text = "대기 필요: ESP HELLO 수신 없음"

        return {
            "source": "node_registry",
            "readiness": readiness,
            "readiness_text": readiness_text,
            "can_start_collection": can_start_collection,
            "min_required": min_required,
            "station_count": matched_count,
            "live_count": matched_count,
            "active_csi_count": len(active_rx_set),
            "registered_count": registered_count,
            "matched_count": matched_count,
            "station_macs": matched_macs,
            "live_macs": matched_macs,
            "matched_nodes": live_nodes,
            "alive_nodes": live_nodes,
            "missing_registered_nodes": missing_nodes,
            "unknown_station_macs": unknown_macs,
            "unknown_live_nodes": unknown_nodes,
            "diagnostic": "RPI is a Wi-Fi station; AP station dump is not used.",
            "error": None,
        }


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
            elif method == "POST" and path == "/api/control":
                payload = _decode_payload(request)
                result = self._logger.handle_control(payload)
                await self._send_json(writer, 200, result)
            elif method == "POST" and path == "/api/events":
                payload = _decode_payload(request)
                result = self._logger.append_event(payload)
                await self._send_json(writer, 200, result)
            else:
                await self._send_json(writer, 404, {"ok": False, "error": "not found"})
        except (BrokenPipeError, ConnectionResetError):
            log.debug("collection UI client disconnected before response completed")
        except Exception as exc:
            log.warning("collection UI request failed: %s", exc)
            try:
                await self._send_json(writer, 400, {"ok": False, "error": str(exc)})
            except (BrokenPipeError, ConnectionResetError, OSError):
                log.debug("collection UI client disconnected while sending error")
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass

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


def _utc_now() -> tuple[int, str]:
    now = datetime.now(timezone.utc)
    timestamp_ms = int(now.timestamp() * 1000)
    timestamp = now.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    return timestamp_ms, timestamp


def _utc_from_ms(timestamp_ms: int) -> str:
    dt = datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _utc_ts() -> str:
    return _utc_now()[1]


def _clean_str(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _normalize_mac(value) -> str | None:
    text = _clean_str(value).upper()
    if not text:
        return None
    return text


def _optional_int(value) -> int | None:
    text = _clean_str(value)
    if text == "":
        return None
    return int(text)


def _optional_float(value) -> float | None:
    text = _clean_str(value)
    if text == "":
        return None
    return float(text)


def _duration_minutes(value) -> int | None:
    minutes = _optional_int(value)
    if minutes is None:
        return None
    if minutes <= 0:
        raise ValueError("duration_minutes must be greater than 0")
    if minutes > 1440:
        raise ValueError("duration_minutes must be 1440 or less")
    return minutes


def _truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def _int_or_default(value, default: int) -> int:
    parsed = _optional_int(value)
    return default if parsed is None else parsed


def _location_schema(payload: dict) -> str | None:
    location = _optional_int(payload.get("location_label"))
    raw = _clean_str(payload.get("location_schema"))
    if location is None and raw == "":
        return None
    schema = raw or "door_wall"
    if schema not in {"door_wall", "room_xy_v1"}:
        raise ValueError("location_schema must be door_wall or room_xy_v1")
    return schema


def _grid_shape(payload: dict) -> list[int] | None:
    schema = _location_schema(payload)
    if schema == "door_wall":
        return [1, 2]
    return None


def _tail_jsonl(path: Path, limit: int = 3) -> list[dict]:
    try:
        lines = _tail_lines(path, limit)
    except OSError:
        return []

    rows: list[dict] = []
    for line in lines:
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        csi = record.get("csi") or {}
        rows.append(
            {
                "timestamp": record.get("timestamp"),
                "link_id": record.get("link_id"),
                "tx_esp_num": record.get("tx_esp_num"),
                "rx_esp_num": record.get("rx_esp_num"),
                "seq": record.get("seq"),
                "rssi": record.get("rssi"),
                "subcarrier_count": csi.get("subcarrier_count"),
            }
        )
    return rows


def _tail_lines(path: Path, limit: int, block_size: int = 4096) -> list[str]:
    if limit <= 0:
        return []

    with path.open("rb") as fp:
        fp.seek(0, 2)
        file_size = fp.tell()
        offset = file_size
        chunks: list[bytes] = []
        newline_count = 0

        while offset > 0 and newline_count <= limit:
            read_size = min(block_size, offset)
            offset -= read_size
            fp.seek(offset)
            chunk = fp.read(read_size)
            chunks.append(chunk)
            newline_count += chunk.count(b"\n")

    data = b"".join(reversed(chunks))
    return data.decode("utf-8", errors="ignore").splitlines()[-limit:]


def _raw_csi_timestamp_ms(record: dict) -> int | None:
    value = record.get("timestamp_ms")
    if value is not None:
        try:
            return int(value)
        except (TypeError, ValueError):
            pass

    timestamp = record.get("timestamp")
    if timestamp:
        try:
            dt = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
            return int(dt.timestamp() * 1000)
        except ValueError:
            return None
    return None


def _raw_csi_frame_summary(record: dict, path: Path | None = None) -> dict:
    csi = record.get("csi") or {}
    return {
        "timestamp_ms": _raw_csi_timestamp_ms(record),
        "timestamp": record.get("timestamp"),
        "timestamp_source": record.get("timestamp_source"),
        "esp_timestamp_ms": record.get("esp_timestamp_ms"),
        "esp_timestamp": record.get("esp_timestamp"),
        "rpi_received_at_ms": record.get("rpi_received_at_ms"),
        "rpi_received_at": record.get("rpi_received_at"),
        "rpi_to_esp_delta_ms": record.get("rpi_to_esp_delta_ms"),
        "link_id": record.get("link_id"),
        "tx_esp_num": record.get("tx_esp_num"),
        "rx_esp_num": record.get("rx_esp_num"),
        "seq": record.get("seq"),
        "rssi": record.get("rssi"),
        "subcarrier_count": csi.get("subcarrier_count"),
        "source_path": str(path) if path else None,
    }


def _match_raw_csi_by_timestamp(day_dir: Path, timestamp_ms: int) -> dict:
    result = {
        "nearest_frame": None,
        "delta_ms": None,
        "abs_delta_ms": None,
        "window_ms": _EVENT_MATCH_WINDOW_MS,
        "window_frame_count": 0,
        "window_context": [],
        "within_window": False,
    }
    if not day_dir.exists():
        return result

    nearest_abs: int | None = None
    window_candidates: list[tuple[int, int, dict]] = []
    upper_bound_ms = timestamp_ms + _EVENT_MATCH_WINDOW_MS

    for path in sorted(day_dir.glob("csi_stream_*.jsonl")):
        try:
            fp = path.open("r", encoding="utf-8")
        except OSError:
            continue
        with fp:
            for line in fp:
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                frame_ts = _raw_csi_timestamp_ms(record)
                if frame_ts is None:
                    continue

                delta_ms = timestamp_ms - frame_ts
                abs_delta = abs(delta_ms)
                summary = None
                if nearest_abs is None or abs_delta < nearest_abs:
                    summary = _raw_csi_frame_summary(record, path)
                    nearest_abs = abs_delta
                    result["nearest_frame"] = summary
                    result["delta_ms"] = delta_ms
                    result["abs_delta_ms"] = abs_delta

                if abs_delta <= _EVENT_MATCH_WINDOW_MS:
                    summary = summary or _raw_csi_frame_summary(record, path)
                    window_candidates.append((abs_delta, frame_ts, summary))

                if frame_ts > upper_bound_ms and nearest_abs is not None:
                    break

    result["window_frame_count"] = len(window_candidates)
    if not window_candidates:
        result["window_context"] = []
        return result

    closest = sorted(window_candidates, key=lambda item: (item[0], item[1]))[
        :_EVENT_MATCH_CONTEXT_LIMIT
    ]
    nearest = closest[0]
    result["nearest_frame"] = nearest[2]
    result["delta_ms"] = timestamp_ms - nearest[1]
    result["abs_delta_ms"] = nearest[0]
    result["within_window"] = True
    result["window_context"] = [
        item[2] for item in sorted(closest, key=lambda item: item[1])
    ]
    return result

def _validate_label_ranges(record: dict) -> None:
    occupancy = record.get("occupancy_label")
    if occupancy is not None and occupancy not in (0, 1):
        raise ValueError("occupancy_label must be 0 or 1")
    location = record.get("location_label")
    location_schema = record.get("location_schema") or "door_wall"
    if location_schema not in {"door_wall", "room_xy_v1"}:
        raise ValueError("location_schema must be door_wall or room_xy_v1")
    if location_schema == "door_wall":
        max_location = 1
        if location is not None and not 0 <= location <= max_location:
            raise ValueError(f"location_label must be 0..{max_location} for {location_schema}")
    elif location is not None:
        raise ValueError("room_xy_v1 events must not set location_label")
    for field in (
        "room_x_norm",
        "room_y_norm",
        "sensing_roi_x_norm",
        "sensing_roi_y_norm",
        "floorplan_x_norm",
        "floorplan_y_norm",
    ):
        value = record.get(field)
        if value is not None and not 0.0 <= float(value) <= 1.0:
            raise ValueError(f"{field} must be between 0 and 1")
    guard = record.get("transition_guard_seconds")
    if guard is not None and guard < 0:
        raise ValueError("transition_guard_seconds must be >= 0")


_INDEX_HTML = """<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>HERE:O CSI 수집 라벨링</title>
  <style>
    :root { color-scheme: light; font-family: Arial, sans-serif; }
    body { margin: 0; background: #f7f8fa; color: #20252b; }
    main { max-width: 980px; margin: 0 auto; padding: 18px; }
    h1 { font-size: 24px; margin: 0 0 14px; }
    h2 { font-size: 16px; margin: 0 0 10px; }
    .status, .panel { background: #fff; border: 1px solid #d9dee6; border-radius: 8px; padding: 14px; margin-bottom: 14px; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px; }
    button { min-height: 48px; border: 1px solid #c5ccd6; border-radius: 8px; background: #fff; color: #20252b; font-weight: 700; cursor: pointer; }
    button:disabled { cursor: not-allowed; opacity: .45; }
    button.primary { background: #145c9e; color: #fff; border-color: #145c9e; }
    button.warn { background: #7a3d10; color: #fff; border-color: #7a3d10; }
    button.toggle-btn.active { background: #0f6d4f; color: #fff; border-color: #0f6d4f; box-shadow: inset 0 0 0 2px rgba(255,255,255,.28); }
    button.toggle-btn.active::after { content: "기록됨"; display: block; margin-top: 3px; font-size: 11px; font-weight: 600; opacity: .9; }
    button.pending { opacity: .64; pointer-events: none; }
    .screen-tabs { display: flex; flex-wrap: wrap; gap: 6px; margin: 0 0 14px; }
    .screen-tabs button { min-height: 38px; border-radius: 6px; }
    .screen-tabs button.active { background: #145c9e; color: #fff; border-color: #145c9e; }
    [data-screen] { display: none; }
    [data-screen].active-screen { display: block; }
    .control-log { min-height: 42px; border-left: 4px solid #145c9e; background: #f8fafc; padding: 10px; border-radius: 6px; font-size: 13px; }
    .baseline-rest { border-left: 4px solid #b7791f; background: #fff8e8; color: #613b0a; padding: 10px; border-radius: 6px; margin-top: 10px; }
    .node-table { width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 12px; }
    .node-table th, .node-table td { border-bottom: 1px solid #d9dee6; padding: 6px; text-align: left; }
    .node-table th { background: #f0f3f6; }
    .fullscreen-toggle {
      position: fixed;
      top: 10px;
      right: 10px;
      z-index: 9999;
      min-height: 42px;
      padding: 10px 14px;
      border: 0;
      border-radius: 8px;
      background: rgba(15, 23, 42, .82);
      color: #fff;
      box-shadow: 0 8px 24px rgba(15, 23, 42, .18);
    }
    .fullscreen-toggle:hover { background: rgba(15, 23, 42, .94); }
    input, select, textarea { width: 100%; box-sizing: border-box; min-height: 40px; border: 1px solid #c5ccd6; border-radius: 6px; padding: 8px; background: #fff; }
    textarea { min-height: 70px; resize: vertical; }
    label { display: block; font-size: 12px; color: #53606d; margin-bottom: 4px; }
    .form-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 10px; }
    .row { display: flex; flex-wrap: wrap; gap: 8px; align-items: end; }
    .row > div { flex: 1 1 180px; }
    .muted { color: #53606d; font-size: 13px; }
    .readiness { border: 1px solid #cbd5e1; border-left-width: 6px; border-radius: 8px; padding: 10px 12px; margin: 10px 0; background: #f8fafc; color: #334155; }
    .readiness.ready { border-left-color: #0f6d4f; background: #effcf6; color: #14532d; }
    .readiness.collecting { border-left-color: #145c9e; background: #eef6ff; color: #123a63; }
    .readiness.partial, .readiness.busy, .readiness.unknown { border-left-color: #b7791f; background: #fff8e8; color: #613b0a; }
    .readiness.offline { border-left-color: #862929; background: #fff1f1; color: #6b1f1f; }
    .readiness-meta { margin-top: 6px; line-height: 1.45; font-size: 12px; word-break: break-all; }
    .session { border-left: 4px solid #145c9e; padding-left: 10px; }
    .danger { background: #862929; color: #fff; border-color: #862929; }
    .last-event { border-left: 4px solid #0f6d4f; border-radius: 6px; background: #f0fbf6; padding: 10px; margin-top: 10px; font-size: 13px; }
    .last-event.empty { border-color: #c5ccd6; background: #f7f8fa; color: #53606d; }
    .machine-card { border: 1px solid #c5ccd6; border-radius: 8px; padding: 12px; background: #fbfcfd; margin-top: 10px; }
    .machine-state { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 8px; margin-bottom: 10px; }
    .machine-state div { border-left: 4px solid #145c9e; background: #fff; border-radius: 6px; padding: 8px; }
    .machine-guide { color: #334155; line-height: 1.45; margin: 8px 0 12px; }
    .machine-primary { min-height: 64px; font-size: 18px; width: 100%; }
    .machine-actions { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px; margin-top: 8px; }
    .machine-actions button.active-flow { background: #0f6d4f; color: #fff; border-color: #0f6d4f; }
    .legacy-collection-flow { display: none !important; }
    .quick-collection-panel { border-left: 6px solid #145c9e; }
    .quick-recording-controls { margin-bottom: 10px; }
    .countdown { font-size: 20px; font-weight: 800; color: #145c9e; }
    .step-list { display: grid; gap: 6px; margin: 10px 0 0; padding: 0; list-style: none; }
    .step-list li { border: 1px solid #d9dee6; border-radius: 6px; padding: 8px; background: #fbfcfd; }
    .step-list li.active { border-color: #145c9e; background: #edf6ff; }
    .segmented { display: inline-grid; grid-auto-flow: column; gap: 4px; padding: 4px; border: 1px solid #c5ccd6; border-radius: 8px; background: #f0f3f6; }
    .segmented button { min-height: 40px; border-radius: 6px; background: transparent; border-color: transparent; }
    .segmented button.active { background: #145c9e; color: #fff; border-color: #145c9e; }
    .room-map-wrap { display: grid; grid-template-columns: minmax(320px, 1fr) 220px; gap: 12px; align-items: start; margin-top: 12px; }
    .room-map { position: relative; width: 100%; aspect-ratio: 8 / 3; min-height: 0; border: 2px solid #20252b; border-radius: 6px; background: #fff; padding: 0; overflow: hidden; }
    .room-grid-map { position: absolute; inset: 12px 24px 12px 12px; min-height: 0; cursor: crosshair; background: linear-gradient(to right, rgba(20,92,158,.12) 1px, transparent 1px), linear-gradient(to bottom, rgba(20,92,158,.12) 1px, transparent 1px), #f8fafc; background-size: 12.5% 100%, 100% 25%; border: 1px dashed #9aa7b8; border-radius: 4px; }
    .room-grid-map.coordinate-map::after { content: "4.0m x 1.5m room coordinate plane"; position: absolute; left: 10px; bottom: 8px; font-size: 11px; font-weight: 700; color: #53606d; background: rgba(255,255,255,.86); padding: 3px 6px; border-radius: 4px; }
    .coord-target { position: absolute; width: 18px; height: 18px; margin: -9px 0 0 -9px; border: 3px solid #0f6d4f; border-radius: 999px; background: rgba(15,109,79,.16); box-shadow: 0 0 0 3px rgba(255,255,255,.84); pointer-events: none; display: none; }
    .coord-target.visible { display: block; }
    .coord-readout { position: absolute; left: 12px; top: 12px; z-index: 3; pointer-events: none; border-left: 4px solid #0f6d4f; background: rgba(240,251,246,.92); color: #14532d; padding: 8px 10px; border-radius: 6px; font-size: 13px; }
    .room-cell { min-height: 72px; border-style: dashed; border-radius: 6px; background: #f8fafc; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; }
    .room-cell .cell-num { font-size: 22px; font-weight: 800; }
    .room-cell .cell-hint { font-size: 12px; font-weight: 600; color: #53606d; }
    .door-marker { position: absolute; border: 2px solid #145c9e; background: #edf6ff; text-align: center; font-size: 11px; font-weight: 800; color: #145c9e; }
    .door-marker.south { left: 50%; bottom: -2px; transform: translateX(-50%); width: 88px; height: 18px; border-bottom: 0; border-radius: 10px 10px 0 0; line-height: 18px; }
    .door-marker.north { left: 50%; top: -2px; transform: translateX(-50%); width: 88px; height: 18px; border-top: 0; border-radius: 0 0 10px 10px; line-height: 18px; }
    .door-marker.west { left: -2px; top: 50%; transform: translateY(-50%); width: 18px; height: 88px; border-left: 0; border-radius: 0 10px 10px 0; writing-mode: vertical-rl; line-height: 18px; }
    .door-marker.east { right: -2px; top: 50%; transform: translateY(-50%); width: 18px; height: 88px; border-right: 0; border-radius: 10px 0 0 10px; writing-mode: vertical-rl; line-height: 18px; }
    .room-legend { border: 1px solid #d9dee6; border-radius: 8px; padding: 10px; background: #fbfcfd; font-size: 13px; }
    .room-legend code { word-break: break-all; }
    pre { white-space: pre-wrap; margin: 0; font-size: 12px; background: #f0f3f6; padding: 10px; border-radius: 6px; max-height: 220px; overflow: auto; }
    @media (max-width: 760px) {
      .room-map-wrap { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
<button id="fullscreenButton" class="fullscreen-toggle" type="button" onclick="toggleFullscreen()" title="전체화면 전환">전체화면</button>
<main>
  <h1>HERE:O CSI 수집 라벨링</h1>
  <nav class="screen-tabs" aria-label="수집 UI 화면">
    <button type="button" data-screen-tab="status" onclick="showScreen('status')">상태</button>
    <button type="button" data-screen-tab="request" onclick="showScreen('request')">재요청</button>
    <button type="button" data-screen-tab="collection" onclick="showScreen('collection')">수집</button>
    <button type="button" data-screen-tab="result" onclick="showScreen('result')">결과</button>
  </nav>
  <section class="status">
    <h2>수집 상태</h2>
    <div id="status" class="muted">불러오는 중...</div>
    <div id="nodeStatus"></div>
  </section>

  <section class="panel" data-screen="request">
    <h2>재요청 / 순환 수집</h2>
    <div class="grid">
      <button type="button" onclick="sendControl('prepare_scan')">스캔 준비 요청</button>
      <button type="button" onclick="sendControl('hello_probe')">HELLO 재요청</button>
      <button type="button" onclick="sendControl('timesync')">시간 동기화</button>
      <button type="button" onclick="sendControl('role_resync')">역할 재동기화</button>
      <button class="legacy-collection-flow" type="button" onclick="sendControl('start_scan')">CSI 수집 시작 요청</button>
      <button type="button" onclick="sendControl('stop_scan')">CSI 수집 중지 요청</button>
      <button type="button" onclick="sendControl('scan_active')">CSI 활성화 재전송</button>
      <button class="danger" type="button" onclick="sendControl('stop')">ESP STOP</button>
    </div>
    <div class="row" style="margin-top:12px;">
      <button id="loopRecaptureStartButton" class="primary" type="button" onclick="startLoopRecapture()">선택 시나리오 순환 수집 시작</button>
      <button id="loopRecaptureStopButton" class="danger" type="button" onclick="stopLoopRecapture()">순환 수집 중지</button>
      <span class="muted">수집 시간만큼 1회 수집 후 3분 휴식하고 같은 시나리오를 반복합니다.</span>
    </div>
    <div id="baselineRestStatus" class="baseline-rest" style="display:none;"></div>
    <div id="rerequestLog" class="control-log" style="margin-top:12px;">아직 재요청 없음</div>
  </section>

  <section class="panel legacy-collection-flow" aria-hidden="true">
    <h2>시나리오 진행</h2>
    <div class="row">
      <div><label>수집 시나리오</label><select id="scenarioSelect"></select></div>
      <div><label>진행자</label><input id="operator" placeholder="선택 입력"></div>
      <div><label>세션 메모</label><input id="sessionMemo" placeholder="선택 입력"></div>
      <div><label>수집 시간(분)</label><input id="sessionDurationMinutes" type="number" min="1" max="1440" step="1" value="10"></div>
      <div><label>수집 방 기준</label><select id="roomAlias"><option value="roomA_small">roomA 쪽방</option><option value="roomB_exit">roomB 비상구방</option><option value="current">현재 RPi room_id</option></select></div>
      <button type="button" onclick="setSessionDurationMinutes(10)">10분</button>
      <button type="button" onclick="setSessionDurationMinutes(60)">60분</button>
      <button class="primary" onclick="startSession()">시작</button>
      <button onclick="nextStep()">다음 단계</button>
      <button class="danger" onclick="endSession()">종료</button>
    </div>
    <div id="session" class="muted session" style="margin-top:12px;">진행 중인 세션 없음</div>
    <ul id="steps" class="step-list"></ul>
  </section>

  <section class="panel legacy-collection-flow" aria-hidden="true">
    <h2>상태 머신 수집</h2>
    <div class="form-grid">
      <div><label>목표 위치 스키마</label><select id="machineLocationSchema" onchange="setMachineLocationSchema(this.value)"><option value="door_wall">door/wall / 2구역</option></select></div>
      <div><label>목표 위치</label><select id="machineLocation"></select></div>
      <div><label>정지 안정화 시간</label><input id="settleGuardSeconds" type="number" min="1" value="5"></div>
      <div><label>현재 방 기준</label><input id="machineRoomMirror" readonly></div>
    </div>
    <div class="machine-card">
      <div id="machineState" class="machine-state"></div>
      <div id="machineGuide" class="machine-guide"></div>
      <button id="machinePrimary" class="primary machine-primary" type="button" onclick="runMachinePrimary()">불러오는 중...</button>
      <div id="machineActions" class="machine-actions"></div>
    </div>
  </section>

  <section class="panel quick-collection-panel">
    <h2>빠른 이벤트 기록</h2>
    <div class="row quick-duration-row">
      <div>
        <label>수집 시간</label>
        <div class="segmented quick-duration-controls" role="group" aria-label="빠른 라벨 수집 시간">
          <button id="quickDuration10" class="active" type="button" onclick="setQuickDurationMinutes(10)">10분</button>
          <button id="quickDuration60" type="button" onclick="setQuickDurationMinutes(60)">60분</button>
        </div>
      </div>
      <div class="muted">라벨 버튼을 누르면 선택한 시간 동안 같은 이벤트 라벨로 raw CSI를 저장합니다.</div>
    </div>
    <div id="quickSessionStatus" class="readiness unknown">대기 중: 10분 또는 60분을 선택한 뒤 이벤트 버튼을 누르세요.</div>
    <div class="grid quick-recording-controls">
      <button type="button" onclick="sendControl('prepare_scan')">수집 준비 확인</button>
      <button class="danger" type="button" onclick="stopQuickCollection()">정지</button>
    </div>
    <div class="grid">
      <button class="toggle-btn event-toggle combined-label-toggle" data-event-type="empty_none_unknown" onclick="sendCombinedLabel('empty')">공실 / 위치없음 / 호흡없음</button>
      <button class="primary toggle-btn event-toggle combined-label-toggle" data-event-type="occupied_door_side_breathing_normal" onclick="sendCombinedLabel('door_normal')">문쪽 / 재실 / 일반호흡</button>
      <button class="primary toggle-btn event-toggle combined-label-toggle" data-event-type="occupied_wall_side_breathing_normal" onclick="sendCombinedLabel('wall_normal')">벽쪽 / 재실 / 일반호흡</button>
      <button class="warn toggle-btn event-toggle" data-event-type="bad_segment" onclick="startQuickLabelSession('bad')">불량 구간</button>
    </div>
    <div id="lastEvent" class="last-event empty">아직 기록된 이벤트 없음</div>
  </section>

  <section class="panel">
    <h2>방 기준 위치 라벨</h2>
    <div class="row">
      <div>
        <label>위치 스키마</label>
        <div class="segmented" role="group" aria-label="위치 스키마">
          <button id="schemaDoorWall" class="active" type="button" onclick="setLocationSchema('room_xy_v1')">room XY / coordinate</button>
        </div>
      </div>
      <div>
        <label>문 위치</label>
        <select id="doorPosition" disabled>
          <option value="east" selected>east / right wall</option>
        </select>
      </div>
    </div>
    <div class="room-map-wrap">
      <div class="room-map door-east" id="roomMap" aria-label="4m by 1.5m room map with door on right wall">
        <div class="room-grid-map schema-door_wall" id="locationButtons"></div>
        <div id="coordReadout" class="coord-readout">No coordinate label recorded yet.</div>
        <div class="door-marker east" id="doorMarker">EAST</div>
      </div>
      <div class="room-legend">
        <b>기준</b><br>
        <span id="doorPositionHelp">문은 왼쪽(west)입니다. 왼쪽 열이 문쪽, 오른쪽 열이 안쪽입니다.</span><br><br>
        <b>현재 수집 방</b><br>
        <code id="roomAliasPreview">roomA_small</code><br><br>
        <b>저장 필드</b><br>
        `location_schema`, `room_x_norm`, `room_y_norm`, `room_x_m`, `room_y_m`, `sensing_roi_*`, `floorplan_*`
      </div>
    </div>
  </section>

  <section class="panel">
    <h2>직접 이벤트 기록</h2>
    <div class="form-grid">
      <div><label>이벤트 타입</label><input id="eventType" value="note"></div>
      <div><label>재실 여부</label><select id="occupancy"><option value="">선택 안 함</option><option value="0">0 빈 방</option><option value="1">1 재실</option></select></div>
      <div><label>위치</label><select id="location"></select></div>
      <div><label>호흡</label><select id="breathing"><option value="">선택 안 함</option><option value="normal">일반</option><option value="deep">깊은 호흡</option><option value="hold">숨 참기</option><option value="irregular">불규칙</option><option value="unknown">알 수 없음</option></select></div>
      <div><label>자세</label><select id="posture"><option value="">선택 안 함</option><option value="sitting">앉음</option><option value="standing">서 있음</option><option value="lying">누움</option><option value="moving">이동 중</option></select></div>
      <div><label>인원 수</label><input id="personCount" type="number" min="0" value=""></div>
    </div>
    <p><label>메모</label><textarea id="memo"></textarea></p>
    <button class="primary manual-event-save" onclick="sendCustom()">직접 이벤트 저장</button>
  </section>

  <section class="panel">
    <h2>최근 기록</h2>
    <pre id="events"></pre>
  </section>
  <section class="panel">
    <h2>Live Raw CSI</h2>
    <pre id="rawLive"></pre>
  </section>
</main>
<script>
let scenarios = [];
let latestStatus = null;
let currentLabelState = null;
const BASELINE_REST_SECONDS = 180;
let currentScreen = 'collection';
let baselineRest = null;
let baselineRestAfterSession = false;
let baselineRestEventInFlight = false;
let loopRecaptureActive = false;
let loopRecaptureCycle = 0;
let quickRecordingStarting = false;
let quickDurationMinutes = 10;
let loopRecaptureStarting = false;

async function toggleFullscreen() {
  try {
    if (!document.fullscreenElement) {
      await document.documentElement.requestFullscreen();
    } else {
      await document.exitFullscreen();
    }
  } catch (error) {
    alert('브라우저에서 전체화면 전환을 허용하지 않았습니다.');
  }
}

function updateFullscreenButton() {
  const button = document.getElementById('fullscreenButton');
  if (!button) return;
  button.textContent = document.fullscreenElement ? '전체화면 해제' : '전체화면';
}

function initScreens() {
  const sections = Array.from(document.querySelectorAll('main > section'));
  sections.forEach((section, index) => {
    if (section.dataset.screen) return;
    if (index === 0) {
      section.dataset.screen = 'status';
    } else if (index >= sections.length - 2) {
      section.dataset.screen = 'result';
    } else {
      section.dataset.screen = 'collection';
    }
  });
  showScreen(currentScreen);
}

function showScreen(name) {
  currentScreen = name;
  document.querySelectorAll('[data-screen]').forEach(section => {
    section.classList.toggle('active-screen', section.dataset.screen === name);
  });
  document.querySelectorAll('[data-screen-tab]').forEach(button => {
    button.classList.toggle('active', button.dataset.screenTab === name);
  });
}

document.addEventListener('fullscreenchange', updateFullscreenButton);

const EVENT_LABELS = {
  m1_vacant_start: 'M1 공실',
  m1_occupied_start: 'M1 재실',
  vacant_start: '빈 방 시작',
  person_entered: '입실',
  person_exited: '퇴실',
  empty_none_unknown: '공실 / 위치없음 / 호흡없음',
  occupied_door_side_breathing_normal: '문쪽 / 재실 / 일반호흡',
  occupied_wall_side_breathing_normal: '벽쪽 / 재실 / 일반호흡',
  occupied_static: '재실 상태 유지',
  breathing_normal: '일반 호흡',
  breathing_deep: '깊은 호흡',
  breathing_hold: '숨 참기',
  breathing_recovery: '일반 호흡 회복',
  bad_segment: '불량 구간',
  enter_start: '입실 시작',
  enter_complete: '입실 완료',
  move_start: '이동 시작',
  stop_complete: '정지 완료',
  breathing_shallow_start: '얕은 호흡 시작',
  breathing_shallow_end: '얕은 호흡 종료',
  breathing_deep_start: '깊은 호흡 시작',
  breathing_deep_end: '깊은 호흡 종료',
  breath_hold_start: '숨참기 시작',
  breath_hold_end: '숨참기 종료',
  exit_start: '퇴실 시작',
  exit_complete: '퇴실 완료',
  session_start: '시나리오 시작',
  session_end: '시나리오 종료',
  baseline_sweep_start: 'Baseline 시작',
  baseline_checkpoint: 'Baseline 체크포인트',
  baseline_rest_start: 'Baseline 휴식 시작',
  baseline_rest_end: 'Baseline 휴식 종료',
  control_timesync: '시간 동기화 재요청',
  control_scan_active: 'CSI 활성화 재전송',
  control_stop: 'ESP STOP',
  control_start_scan: 'CSI 수집 시작',
  control_stop_scan: 'CSI 수집 중지',
  control_role_resync: '역할 재동기화',
  control_hello_probe: 'HELLO 재요청'
};

const SETTLE_GUARD_DEFAULT_SECONDS = 5;
const MACHINE_EVENT_TYPES = new Set([
  'vacant_start',
  'enter_start',
  'enter_complete',
  'move_start',
  'stop_complete',
  'breathing_shallow_start',
  'breathing_shallow_end',
  'breathing_deep_start',
  'breathing_deep_end',
  'breath_hold_start',
  'breath_hold_end',
  'exit_start',
  'exit_complete',
  'bad_segment'
]);

const BREATHING_END_EVENT = {
  shallow: 'breathing_shallow_end',
  deep: 'breathing_deep_end',
  hold: 'breath_hold_end'
};

const ROOM_WIDTH_M = 4.0;
const ROOM_HEIGHT_M = 1.5;
const ROOM_LOCATION_SCHEMA = 'room_xy_v1';
const locationButtons = document.getElementById('locationButtons');
let currentLocationSchema = ROOM_LOCATION_SCHEMA;
let machineLocationSchema = 'door_wall';
let lastRoomCoordinate = null;
let currentMachineState = null;
let autoEndSessionInFlight = false;

function locationCount(schema) {
  return schema === 'door_wall' ? 2 : 0;
}

function gridShape(schema) {
  return schema === 'door_wall' ? [1, 2] : null;
}

function locationEventType(schema, idx) {
  return Number(idx) === 0 ? 'location_door_side' : 'location_wall_side';
}

function cellHint(schema, idx) {
  return Number(idx) === 0 ? 'door_side' : 'wall_side';
  const cols = schema === '2x2' ? 2 : 3;
  const row = Math.floor(idx / cols);
  const col = idx % cols;
  const door = selectedDoorPosition();
  const rowLabel = schema === '2x2' ? ['상', '하'][row] : ['상', '중', '하'][row];
  const colLabel = schema === '2x2' ? ['좌', '우'][col] : ['좌', '중', '우'][col];
  const nearToFar = schema === '2x2' ? ['문쪽', '안쪽'] : ['문쪽', '중앙', '안쪽'];
  const farToNear = schema === '2x2' ? ['안쪽', '문쪽'] : ['안쪽', '중앙', '문쪽'];

  if (door === 'west') return rowLabel + '-' + nearToFar[col];
  if (door === 'east') return rowLabel + '-' + farToNear[col];
  if (door === 'north') return nearToFar[row] + '-' + colLabel;
  return farToNear[row] + '-' + colLabel;
}

function selectedRoomAlias() {
  const el = document.getElementById('roomAlias');
  return el ? el.value : 'current';
}

function selectedDoorPosition() {
  const el = document.getElementById('doorPosition');
  return el ? el.value : 'east';
}

function doorLabel(door) {
  const labels = {
    west: 'left wall (west)',
    east: 'right wall (east)',
    north: 'top wall (north)',
    south: 'bottom wall (south)'
  };
  return labels[door] || door;
}

function doorDescription(door) {
  return 'Door is fixed on the right vertical wall for this collection room.';
}

function renderDoorPosition() {
  const door = selectedDoorPosition();
  const map = document.getElementById('roomMap');
  const marker = document.getElementById('doorMarker');
  const help = document.getElementById('doorPositionHelp');
  if (map) {
    map.className = 'room-map door-' + door;
    map.setAttribute('aria-label', '4m by 1.5m room map with door on ' + doorLabel(door));
  }
  if (marker) {
    marker.className = 'door-marker ' + door;
    marker.textContent = door.toUpperCase();
  }
  if (help) help.textContent = doorDescription(door);
}

function round4(value) {
  return Math.round(Number(value) * 10000) / 10000;
}

function clamp01(value) {
  return Math.max(0, Math.min(1, Number(value)));
}

function roomPointFromPointerEvent(event) {
  const surface = document.getElementById('locationButtons');
  const rect = surface.getBoundingClientRect();
  const xNorm = clamp01((event.clientX - rect.left) / rect.width);
  const yNorm = clamp01((event.clientY - rect.top) / rect.height);
  return {
    x_norm: round4(xNorm),
    y_norm: round4(yNorm),
    x_m: round4(xNorm * ROOM_WIDTH_M),
    y_m: round4(yNorm * ROOM_HEIGHT_M)
  };
}

function renderCoordinateTarget(point) {
  const target = document.getElementById('coordTarget');
  const readout = document.getElementById('coordReadout');
  if (target) {
    target.classList.add('visible');
    target.style.left = (point.x_norm * 100) + '%';
    target.style.top = (point.y_norm * 100) + '%';
  }
  if (readout) {
    readout.textContent = 'last label x=' + point.x_norm + ' y=' + point.y_norm + ' / ' + point.x_m + 'm, ' + point.y_m + 'm';
  }
}

function coordinatePayload(point) {
  return {
    event_type: 'location_room_xy',
    state_label: 'occupied_room_xy',
    motion_state: 'stationary',
    transition_phase: 'stable',
    occupancy_label: 1,
    person_count: 1,
    location_label: null,
    location_schema: 'room_xy_v1',
    grid_shape: null,
    room_width_m: ROOM_WIDTH_M,
    room_height_m: ROOM_HEIGHT_M,
    room_x_norm: point.x_norm,
    room_y_norm: point.y_norm,
    room_x_m: point.x_m,
    room_y_m: point.y_m,
    sensing_roi_x_norm: point.x_norm,
    sensing_roi_y_norm: point.y_norm,
    floorplan_x_norm: point.x_norm,
    floorplan_y_norm: point.y_norm,
    collection_room_alias: selectedRoomAlias(),
    door_position: selectedDoorPosition(),
    posture: 'standing',
    memo: 'room coordinate label x=' + point.x_norm + ' y=' + point.y_norm
  };
}

function handleCoordinateClick(event) {
  const point = roomPointFromPointerEvent(event);
  lastRoomCoordinate = point;
  renderCoordinateTarget(point);
  return sendEvent(coordinatePayload(point), {autoStart:true});
}

function locationPayload(idx) {
  const zone = Number(idx) === 0 ? 'door_side' : 'wall_side';
  return {
    event_type: locationEventType(currentLocationSchema, idx),
    state_label: 'occupied_' + zone,
    motion_state: 'stationary',
    transition_phase: 'stable',
    occupancy_label: 1,
    person_count: 1,
    location_label: idx,
    location_schema: currentLocationSchema,
    grid_shape: gridShape(currentLocationSchema),
    collection_room_alias: selectedRoomAlias(),
    door_position: selectedDoorPosition(),
    posture: 'standing',
    memo: 'location zone: ' + zone
  };
}

function renderLocationControls() {
  renderDoorPosition();
  locationButtons.className = 'room-grid-map coordinate-map schema-' + currentLocationSchema;
  locationButtons.innerHTML = '<div id="coordTarget" class="coord-target"></div>';
  locationButtons.onclick = handleCoordinateClick;
  const locationSelect = document.getElementById('location');
  if (locationSelect) {
    locationSelect.innerHTML = '<option value="">room XY map click</option>';
  }
  const schemaDoorWall = document.getElementById('schemaDoorWall');
  if (schemaDoorWall) schemaDoorWall.classList.add('active');
  const preview = document.getElementById('roomAliasPreview');
  if (preview) preview.textContent = selectedRoomAlias();
  const readout = document.getElementById('coordReadout');
  if (readout && lastRoomCoordinate) renderCoordinateTarget(lastRoomCoordinate);
  renderMachineLocationOptions();
}

function setLocationSchema(schema) {
  currentLocationSchema = ROOM_LOCATION_SCHEMA;
  renderLocationControls();
  refresh();
}

function setMachineLocationSchema(schema) {
  machineLocationSchema = 'door_wall';
  const schemaSelect = document.getElementById('machineLocationSchema');
  if (schemaSelect) schemaSelect.value = machineLocationSchema;
  renderMachineLocationOptions();
  if (latestStatus) renderStateMachine(latestStatus.events || [], latestStatus);
}

function renderMachineLocationOptions() {
  const select = document.getElementById('machineLocation');
  if (!select) return;
  const previous = select.value;
  select.innerHTML = '';
  for (let i = 0; i < locationCount(machineLocationSchema); i++) {
    const option = document.createElement('option');
    option.value = String(i);
    option.textContent = i + '번 (' + cellHint(machineLocationSchema, i) + ')';
    select.appendChild(option);
  }
  if (previous && Number(previous) < locationCount(machineLocationSchema)) {
    select.value = previous;
  }
  const roomMirror = document.getElementById('machineRoomMirror');
  if (roomMirror) roomMirror.value = selectedRoomAlias() + ' / door=' + selectedDoorPosition();
}

function syncLocationSchemaFromScenario() {
  const scenario = document.getElementById('scenarioSelect').value;
  currentLocationSchema = ROOM_LOCATION_SCHEMA;
  machineLocationSchema = 'door_wall';
  const machineSchemaSelect = document.getElementById('machineLocationSchema');
  if (machineSchemaSelect) machineSchemaSelect.value = machineLocationSchema;
  renderLocationControls();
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
  const station = status.connectivity || status.station || {};
  const connectedText = (station.alive_nodes || station.matched_nodes || [])
    .map(n => '#' + (n.esp_num ?? '?') + ' ' + n.mac + (n.ip ? ' ' + n.ip : '') + (n.has_recent_csi ? ' CSI' : ''))
    .join(', ');
  const missingText = (station.missing_registered_nodes || []).map(n => '#' + (n.esp_num ?? '?') + ' ' + n.mac).join(', ');
  const unknownText = (station.unknown_live_nodes || [])
    .map(n => (n.mac || '') + (n.ip ? ' ' + n.ip : ''))
    .join(', ') || (station.unknown_station_macs || []).join(', ');
  const stationHtml =
    '<div class="readiness ' + escapeHtml(station.readiness || 'unknown') + '">' +
      '<b>' + escapeHtml(station.readiness_text || 'ESP 활성 확인 중') + '</b><br>' +
      '등록/활성: <b>' + escapeHtml(station.live_count ?? station.matched_count ?? 0) + '/' + escapeHtml(station.registered_count ?? 0) + '</b>' +
      ' / 최근 CSI RX: <b>' + escapeHtml(station.active_csi_count ?? 0) + '</b>' +
      ' / 수집 기준: <b>' + escapeHtml(station.min_required ?? '-') + '</b>' +
      ' / source: <b>' + escapeHtml(station.source || '-') + '</b>' +
      '<div class="readiness-meta">' +
        '활성 ESP: ' + escapeHtml(connectedText || '없음') + '<br>' +
        '미수신 등록 ESP: ' + escapeHtml(missingText || '없음') +
        (unknownText ? '<br>미등록 HELLO: ' + escapeHtml(unknownText) : '') +
        (station.error ? '<br>확인 오류: ' + escapeHtml(station.error) : '') +
        (station.diagnostic ? '<br>' + escapeHtml(station.diagnostic) : '') +
      '</div>' +
    '</div>';
  document.getElementById('status').innerHTML =
    '공간: <b>' + status.room_id + '</b><br>' +
    '홈: <b>' + (status.home_id || '미할당') + '</b><br>' +
    '실행 ID: <b>' + status.run_id + '</b><br>' +
    '모드: <b>' + status.mode + '</b><br>' +
    stationHtml +
    '활성 RX: <b>' + (status.active_rx_nodes.join(', ') || '없음') + '</b><br>' +
    'Raw CSI 파일 수: <b>' + (raw.file_count || 0) + '</b><br>' +
    '최근 CSI 파일: <code>' + (raw.latest_path || '아직 없음') + '</code><br>' +
    '이벤트 파일: <code>' + status.events_path + '</code><br>' +
    'Raw 저장 경로: <code>' + status.raw_dir + '</code>';
  const nodeRows = (station.matched_nodes || station.alive_nodes || []).map(n =>
    '<tr>' +
      '<td>#' + escapeHtml(n.esp_num ?? '?') + '</td>' +
      '<td>' + escapeHtml(n.role || '-') + '</td>' +
      '<td>' + escapeHtml(n.mac || '-') + '</td>' +
      '<td>' + escapeHtml(n.ip || '-') + '</td>' +
      '<td>' + escapeHtml(n.last_seen_age_seconds ?? '-') + 's</td>' +
      '<td>' + (n.has_recent_csi ? 'yes' : 'no') + '</td>' +
    '</tr>'
  ).join('');
  const nodeStatus = document.getElementById('nodeStatus');
  if (nodeStatus) {
    nodeStatus.innerHTML = nodeRows
      ? '<table class="node-table"><thead><tr><th>ESP</th><th>역할</th><th>MAC</th><th>IP</th><th>HELLO age</th><th>CSI</th></tr></thead><tbody>' + nodeRows + '</tbody></table>'
      : '<p class="muted">표시할 ESP 상태 없음</p>';
  }
  renderSession(status);
  renderQuickSessionStatus(status);
  renderBaselineRest();
  updateLoopRecaptureControls();
  updateScanGateControls(status);
  const events = await (await fetch('/api/events')).json();
  const eventList = events.events || [];
  latestStatus.events = eventList;
  renderEventState(eventList, status);
  renderStateMachine(eventList, status);
  document.getElementById('events').textContent = eventList.map(e =>
    e.timestamp + '  ' + e.event_type +
    '  sid=' + (e.session_id || '') +
    '  step=' + (e.step_id || '') +
    '  state=' + (e.state_label || '') +
    '  motion=' + (e.motion_state || '') +
    '  phase=' + (e.transition_phase || e.breathing_phase || '') +
    '  schema=' + (e.location_schema || '') +
    '  occ=' + (e.occupancy_label ?? '') +
    '  loc=' + (e.location_label ?? '') +
    '  delta=' + (e.event_to_matched_raw_csi_abs_delta_ms ?? '') +
    '  room=' + (e.collection_room_alias || '') +
    '  br=' + (e.breathing_label ?? '') +
    '  ' + (e.memo || '')
  ).join('\\n');
  renderRawLive(raw);
}

function renderRawLive(raw) {
  const target = document.getElementById('rawLive');
  if (!target) return;
  const tail = raw.latest_tail || [];
  if (!tail.length) {
    if (raw.latest_path) {
      const age = raw.latest_age_seconds ?? '';
      target.textContent = 'No live raw CSI frames yet. Last raw file age=' + age + 's' + String.fromCharCode(10) + raw.latest_path;
    } else {
      target.textContent = 'No live raw CSI frames yet.';
    }
    return;
  }
  target.textContent = tail.map(item =>
    item.timestamp + '  link=' + (item.link_id || '') +
    '  tx=' + (item.tx_esp_num ?? '') +
    '  rx=' + (item.rx_esp_num ?? '') +
    '  seq=' + (item.seq ?? '') +
    '  rssi=' + (item.rssi ?? '') +
    '  sub=' + (item.subcarrier_count ?? '') +
    '  src=' + (item.timestamp_source || '') +
    '  rpi-esp=' + (item.rpi_to_esp_delta_ms ?? '') + 'ms'
  ).join('\\n');
}

function renderStateMachine(events, status) {
  const state = deriveMachineState(events);
  currentMachineState = state;

  const stateEl = document.getElementById('machineState');
  const guideEl = document.getElementById('machineGuide');
  const primary = document.getElementById('machinePrimary');
  const actions = document.getElementById('machineActions');
  if (!stateEl || !guideEl || !primary || !actions) return;

  const matchedDelta = state.lastEvent && state.lastEvent.event_to_matched_raw_csi_abs_delta_ms !== undefined && state.lastEvent.event_to_matched_raw_csi_abs_delta_ms !== null
    ? state.lastEvent.event_to_matched_raw_csi_abs_delta_ms + 'ms'
    : '없음';
  const isSettling = state.phase === 'settling' && state.settleRemainingMs > 0;
  const settleSeconds = Math.ceil(state.settleRemainingMs / 1000);
  const csiLive = isRecordingReady(status);
  const scanReason = scanGateReason(status);
  stateEl.innerHTML =
    '<div><b>현재 상태</b><br>' + escapeHtml(machineStateLabel(state.phase)) + '</div>' +
    '<div><b>위치</b><br>' + escapeHtml(machineLocationLabel(state)) + '</div>' +
    '<div><b>문 상태</b><br>' + escapeHtml(state.doorState || 'closed') + '</div>' +
    '<div><b>CSI 매칭</b><br>' + escapeHtml(matchedDelta) + '</div>' +
    (isSettling ? '<div><b>안정화</b><br><span class="countdown">' + settleSeconds + '초</span></div>' : '');

  const next = nextMachinePrimary(state);
  guideEl.innerHTML = csiLive
    ? next.guide
    : '<span class="countdown">Live Raw CSI 수신 대기 중입니다.</span> CSI frame이 들어온 뒤 이벤트를 기록하세요.';
  primary.textContent = next.label;
  primary.disabled = next.disabled || !csiLive;
  primary.title = csiLive ? '' : scanReason;

  actions.innerHTML = '';
  if (!csiLive) {
    const wait = document.createElement('button');
    wait.type = 'button';
    wait.disabled = true;
    wait.textContent = 'CSI 수신 대기';
    actions.appendChild(wait);
  } else if (isSettling) {
    const wait = document.createElement('button');
    wait.type = 'button';
    wait.disabled = true;
    wait.textContent = '안정화 대기 ' + settleSeconds + '초';
    actions.appendChild(wait);
  } else {
    renderMachineSecondaryActions(actions, state);
  }
  const canAutoStart = canStartScan(status);
  const hasActiveSession = Boolean(status && status.active_session);
  const controlsLocked = quickRecordingStarting || hasActiveSession || (!(csiLive || canAutoStart)) || isSettling;
  const lockReason = quickRecordingStarting
    ? '데이터 수집을 시작하는 중입니다. Live Raw CSI 확인 후 이벤트가 저장됩니다.'
    : hasActiveSession
    ? '라벨 세션 수집 중입니다. 다른 라벨을 시작하려면 먼저 정지하세요.'
    : !csiLive && !canAutoStart
    ? '수집 준비가 완료된 뒤 이벤트 버튼으로 데이터 수집을 시작할 수 있습니다.'
    : '정지 안정화 중입니다. ' + settleSeconds + '초 후 다른 이벤트가 활성화됩니다.';
  setEventControlsLocked(controlsLocked, lockReason);
}

function deriveMachineState(events) {
  const state = {
    phase: 'vacant',
    lastEvent: null,
    locationLabel: null,
    locationSchema: null,
    targetLocationLabel: null,
    targetLocationSchema: null,
    doorState: 'closed',
    breathing: null,
    settleRemainingMs: 0
  };

  events.forEach(e => {
    if (!MACHINE_EVENT_TYPES.has(e.event_type)) return;
    state.lastEvent = e;
    if (e.door_state) state.doorState = e.door_state;
    if (e.target_location_label !== null && e.target_location_label !== undefined) {
      state.targetLocationLabel = Number(e.target_location_label);
      state.targetLocationSchema = e.target_location_schema || e.location_schema || state.targetLocationSchema;
    }
    if (e.location_label !== null && e.location_label !== undefined) {
      state.locationLabel = Number(e.location_label);
      state.locationSchema = e.location_schema || state.locationSchema;
    }

    switch (e.event_type) {
      case 'vacant_start':
      case 'exit_complete':
        state.phase = 'vacant';
        state.locationLabel = null;
        state.locationSchema = null;
        state.targetLocationLabel = null;
        state.targetLocationSchema = null;
        state.breathing = null;
        state.doorState = 'closed';
        break;
      case 'enter_start':
        state.phase = 'entering';
        state.breathing = null;
        break;
      case 'enter_complete':
        state.phase = 'occupied_ready';
        state.breathing = null;
        state.doorState = 'closed';
        break;
      case 'move_start':
        state.phase = 'moving';
        state.breathing = null;
        break;
      case 'stop_complete':
        state.phase = 'settling';
        state.breathing = null;
        state.doorState = 'closed';
        break;
      case 'breathing_shallow_start':
        state.phase = 'breathing';
        state.breathing = 'shallow';
        break;
      case 'breathing_deep_start':
        state.phase = 'breathing';
        state.breathing = 'deep';
        break;
      case 'breath_hold_start':
        state.phase = 'breathing';
        state.breathing = 'hold';
        break;
      case 'breathing_shallow_end':
      case 'breathing_deep_end':
      case 'breath_hold_end':
        state.phase = 'stationary';
        state.breathing = null;
        break;
      case 'exit_start':
        state.phase = 'exiting';
        state.breathing = null;
        break;
    }
  });

  if (state.phase === 'settling' && state.lastEvent) {
    const guard = Number(state.lastEvent.settle_guard_seconds || SETTLE_GUARD_DEFAULT_SECONDS);
    const started = Date.parse(state.lastEvent.timestamp || '');
    if (!Number.isNaN(started)) {
      const remaining = started + guard * 1000 - Date.now();
      state.settleRemainingMs = Math.max(0, remaining);
      if (remaining <= 0) state.phase = 'stationary';
    }
  }
  return state;
}

function machineStateLabel(phase) {
  return {
    vacant: '공실 안정',
    entering: '입실 중',
    occupied_ready: '재실, 위치 이동 대기',
    moving: '실내 이동 중',
    settling: '정지 안정화 중',
    stationary: '정지 안정 상태',
    breathing: '호흡 수집 중',
    exiting: '퇴실 중'
  }[phase] || phase;
}

function machineLocationLabel(state) {
  if (state.locationLabel !== null && state.locationLabel !== undefined) {
    return (state.locationSchema || 'door_wall') + ' ' + cellHint(state.locationSchema || 'door_wall', state.locationLabel);
  }
  if (state.targetLocationLabel !== null && state.targetLocationLabel !== undefined) {
    return '목표 ' + (state.targetLocationSchema || 'door_wall') + ' ' + cellHint(state.targetLocationSchema || 'door_wall', state.targetLocationLabel);
  }
  return '미지정';
}

function nextMachinePrimary(state) {
  if (state.phase === 'vacant') {
    return {
      label: '입실 시작',
      guide: '문을 열고 방 안으로 들어가기 시작할 때 누르세요. 사람이 없을 때는 계속 공실 안정 상태로 봅니다.',
      disabled: false
    };
  }
  if (state.phase === 'entering') {
    return {
      label: '입실 완료 + 문 닫힘',
      guide: '방 안에 완전히 들어간 뒤 문을 닫고 누르세요. 이 시점 이후부터 재실 상태입니다.',
      disabled: false
    };
  }
  if (state.phase === 'occupied_ready' || state.phase === 'stationary') {
    return {
      label: '목표 위치로 이동 시작',
      guide: '목표 위치를 선택한 뒤 이동을 시작하는 순간 누르세요. 이동 중 구간은 학습에서 moving/transition으로 분리합니다.',
      disabled: false
    };
  }
  if (state.phase === 'moving') {
    return {
      label: '정지 완료',
      guide: '선택한 격자 위치에 도착해 몸을 멈춘 뒤 누르세요. 이후 안정화 타이머가 시작됩니다.',
      disabled: false
    };
  }
  if (state.phase === 'settling') {
    return {
      label: '정지 안정화 중 ' + Math.ceil(state.settleRemainingMs / 1000) + '초',
      guide: '<span class="countdown">가만히 서서 움직이지 말고 기다리세요.</span> 정지 안정화 시간이 끝난 뒤 다음 행동 버튼이 활성화됩니다.',
      disabled: true
    };
  }
  if (state.phase === 'breathing') {
    return {
      label: breathingLabel(state.breathing) + ' 종료',
      guide: '현재 호흡 구간을 끝낼 때 누르세요. 종료 후 다시 정지 안정 상태로 돌아갑니다.',
      disabled: false
    };
  }
  if (state.phase === 'exiting') {
    return {
      label: '퇴실 완료 + 문 닫힘',
      guide: '방 밖으로 완전히 나간 뒤 문을 닫고 누르세요. 이후 공실 안정 상태로 돌아갑니다.',
      disabled: false
    };
  }
  return {label: '상태 확인 필요', guide: '최근 이벤트를 확인하세요.', disabled: true};
}

function renderMachineSecondaryActions(container, state) {
  if (state.phase === 'stationary') {
    addMachineButton(container, '얕은 호흡 시작', () => sendBreathingPhase('shallow', 'start'), 'active-flow');
    addMachineButton(container, '깊은 호흡 시작', () => sendBreathingPhase('deep', 'start'), 'active-flow');
    addMachineButton(container, '숨참기 시작', () => sendBreathingPhase('hold', 'start'), 'active-flow');
    addMachineButton(container, '다른 위치로 이동', () => sendMoveStart());
    addMachineButton(container, '퇴실 시작', () => sendExitStart(), 'danger');
  } else if (state.phase === 'occupied_ready') {
    addMachineButton(container, '퇴실 시작', () => sendExitStart(), 'danger');
  } else if (state.phase !== 'vacant' && state.phase !== 'exiting') {
    addMachineButton(container, '불량 구간', () => sendBadSegment(), 'warn');
  }
  addMachineButton(container, '공실 안정으로 초기화', () => sendVacantStable());
}

function isLiveRawCsi(status) {
  const raw = (status || latestStatus || {}).raw || {};
  const tail = raw.latest_tail || [];
  return Boolean(raw.is_live && tail.length > 0);
}

function stationStatus(status) {
  return (status || latestStatus || {}).station || {};
}

function canStartScan(status) {
  const snapshot = status || latestStatus || {};
  const station = stationStatus(snapshot);
  return snapshot.mode === 'IDLE' && station.can_start_collection === true;
}

function isRecordingReady(status) {
  const snapshot = status || latestStatus || {};
  return snapshot.mode === 'BASELINE_LEARNING' && isLiveRawCsi(snapshot);
}

function canPauseScan(status) {
  const snapshot = status || latestStatus || {};
  return snapshot.mode === 'BASELINE_LEARNING';
}

function canStartCollectionFlow(status) {
  return canStartScan(status) || isRecordingReady(status);
}

function scanGateReason(status) {
  const snapshot = status || latestStatus || {};
  const station = stationStatus(snapshot);
  if (snapshot.mode && snapshot.mode !== 'IDLE' && snapshot.mode !== 'BASELINE_LEARNING') {
    return 'System is busy: mode=' + snapshot.mode;
  }
  if (isRecordingReady(snapshot)) return 'CSI collection is already live.';
  if (canStartScan(snapshot)) return '';
  if (station.readiness_text) return station.readiness_text;
  if (station.readiness) return 'Scan is not ready: ' + station.readiness;
  return 'Scan is not ready. Request scan readiness first.';
}

function controlButtonsByAction(action) {
  return Array.from(document.querySelectorAll('button')).filter(
    btn => btn.getAttribute('onclick') === "sendControl('" + action + "')"
  );
}

function controlButtonByAction(action) {
  return controlButtonsByAction(action)[0] || null;
}

function buttonByOnclick(handler) {
  return Array.from(document.querySelectorAll('button')).find(
    btn => btn.getAttribute('onclick') === handler
  );
}

function setButtonLocked(button, locked, reason) {
  if (!button) return;
  button.disabled = Boolean(locked);
  button.title = locked ? (reason || '') : '';
}

function setButtonsLocked(buttons, locked, reason) {
  buttons.forEach(button => setButtonLocked(button, locked, reason));
}

function updateScanGateControls(status) {
  const snapshot = status || latestStatus || {};
  const reason = scanGateReason(snapshot);
  setButtonsLocked(controlButtonsByAction('start_scan'), !canStartScan(snapshot), reason);
  setButtonsLocked(
    controlButtonsByAction('stop_scan'),
    !canPauseScan(snapshot),
    canPauseScan(snapshot) ? '' : '현재 수집 중이 아닙니다.'
  );
  setButtonLocked(
    buttonByOnclick('stopQuickCollection()'),
    !(Boolean(snapshot.active_session) || canPauseScan(snapshot)),
    Boolean(snapshot.active_session) || canPauseScan(snapshot)
      ? ''
      : '현재 수집 중이 아닙니다.'
  );
  setButtonLocked(
    buttonByOnclick('startSession()'),
    !canStartCollectionFlow(snapshot) || Boolean(snapshot.active_session),
    reason
  );
  const prepareButtons = controlButtonsByAction('prepare_scan');
  if (prepareButtons.length) {
    const shouldDisablePrepare = snapshot.mode !== 'IDLE';
    setButtonsLocked(prepareButtons, shouldDisablePrepare, shouldDisablePrepare ? '' : reason);
  }
}

function machineSettlingLocked() {
  return Boolean(
    currentMachineState &&
    currentMachineState.phase === 'settling' &&
    currentMachineState.settleRemainingMs > 0
  );
}

function settleLockMessage() {
  const seconds = Math.ceil((currentMachineState?.settleRemainingMs || 0) / 1000);
  return '정지 안정화 중입니다. ' + seconds + '초 후 다른 이벤트를 기록하세요.';
}

function setEventControlsLocked(locked, reason) {
  const selector = [
    '.occupancy-toggle',
    '.location-toggle',
    '.event-toggle',
    '.breathing-toggle',
    '.manual-event-save'
  ].join(',');
  document.querySelectorAll(selector).forEach(btn => {
    if (locked) {
      if (!btn.dataset.settlePrevTitle) btn.dataset.settlePrevTitle = btn.title || '';
      btn.dataset.settleLocked = 'true';
      btn.disabled = true;
      btn.title = reason;
      return;
    }
    if (btn.dataset.settleLocked === 'true') {
      btn.title = btn.dataset.settlePrevTitle || '';
      delete btn.dataset.settlePrevTitle;
      delete btn.dataset.settleLocked;
      if (!btn.classList.contains('breathing-toggle')) btn.disabled = false;
    }
  });
}

function addMachineButton(container, label, handler, className) {
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.textContent = label;
  if (className) btn.className = className;
  btn.onclick = handler;
  container.appendChild(btn);
}

function runMachinePrimary() {
  const state = currentMachineState || {phase: 'vacant'};
  if (state.phase === 'vacant') return sendEnterStart();
  if (state.phase === 'entering') return sendEnterComplete();
  if (state.phase === 'occupied_ready' || state.phase === 'stationary') return sendMoveStart();
  if (state.phase === 'moving') return sendStopComplete();
  if (state.phase === 'breathing') return sendBreathingPhase(state.breathing, 'end');
  if (state.phase === 'exiting') return sendExitComplete();
}

function selectedMachineLocation() {
  const select = document.getElementById('machineLocation');
  const value = select ? select.value : '0';
  return Number(value || 0);
}

function selectedSettleGuardSeconds() {
  const value = Number(document.getElementById('settleGuardSeconds').value || SETTLE_GUARD_DEFAULT_SECONDS);
  return Math.max(1, value);
}

function machineBasePayload() {
  return {
    collection_room_alias: selectedRoomAlias(),
    door_position: selectedDoorPosition()
  };
}

function sendMachineEvent(payload) {
  return sendEvent(Object.assign(machineBasePayload(), payload));
}

function sendVacantStable() {
  return sendMachineEvent({
    event_type: 'vacant_start',
    state_label: 'vacant_stable',
    motion_state: 'stationary',
    transition_phase: 'stable',
    door_state: 'closed',
    occupancy_label: 0,
    person_count: 0,
    memo: '상태 머신: 공실 안정'
  });
}

function sendEnterStart() {
  return sendMachineEvent({
    event_type: 'enter_start',
    state_label: 'entering',
    motion_state: 'moving',
    transition_phase: 'start',
    door_state: 'open',
    occupancy_label: 0,
    person_count: 0,
    memo: '상태 머신: 입실 시작'
  });
}

function sendEnterComplete() {
  return sendMachineEvent({
    event_type: 'enter_complete',
    state_label: 'occupied_stationary',
    motion_state: 'stationary',
    transition_phase: 'complete',
    door_state: 'closed',
    occupancy_label: 1,
    person_count: 1,
    memo: '상태 머신: 입실 완료, 문 닫힘'
  });
}

function sendMoveStart() {
  const target = selectedMachineLocation();
  return sendMachineEvent({
    event_type: 'move_start',
    state_label: 'occupied_moving',
    motion_state: 'moving',
    transition_phase: 'start',
    door_state: 'closed',
    occupancy_label: 1,
    person_count: 1,
    target_location_label: target,
    target_location_schema: machineLocationSchema,
    location_schema: machineLocationSchema,
    grid_shape: gridShape(machineLocationSchema),
    posture: 'moving',
    memo: '상태 머신: ' + machineLocationSchema + ' ' + target + '번 위치로 이동 시작'
  });
}

function sendStopComplete() {
  const target = currentMachineState && currentMachineState.targetLocationLabel !== null
    ? currentMachineState.targetLocationLabel
    : selectedMachineLocation();
  const schema = currentMachineState && currentMachineState.targetLocationSchema
    ? currentMachineState.targetLocationSchema
    : machineLocationSchema;
  return sendMachineEvent({
    event_type: 'stop_complete',
    state_label: 'occupied_stationary',
    motion_state: 'stationary',
    transition_phase: 'complete',
    door_state: 'closed',
    occupancy_label: 1,
    person_count: 1,
    location_label: target,
    location_schema: schema,
    grid_shape: gridShape(schema),
    target_location_label: target,
    target_location_schema: schema,
    settle_guard_seconds: selectedSettleGuardSeconds(),
    posture: 'standing',
    memo: '상태 머신: ' + schema + ' ' + target + '번 위치 정지 완료'
  });
}

function sendBreathingPhase(kind, phase) {
  const labels = {
    shallow: ['breathing_shallow_start', 'breathing_shallow_end', 'shallow', '얕은 호흡'],
    deep: ['breathing_deep_start', 'breathing_deep_end', 'deep', '깊은 호흡'],
    hold: ['breath_hold_start', 'breath_hold_end', 'hold', '숨참기']
  };
  const spec = labels[kind || 'shallow'];
  const eventType = phase === 'end' ? spec[1] : spec[0];
  const state = currentMachineState || {};
  return sendMachineEvent({
    event_type: eventType,
    state_label: phase === 'end' ? 'occupied_stationary' : 'breathing_' + spec[2],
    motion_state: 'stationary',
    transition_phase: 'stable',
    door_state: 'closed',
    occupancy_label: 1,
    person_count: 1,
    location_label: state.locationLabel,
    location_schema: state.locationSchema,
    grid_shape: state.locationSchema ? gridShape(state.locationSchema) : null,
    breathing_label: spec[2],
    breathing_phase: phase,
    posture: 'standing',
    memo: '상태 머신: ' + spec[3] + (phase === 'end' ? ' 종료' : ' 시작')
  });
}

function sendExitStart() {
  return sendMachineEvent({
    event_type: 'exit_start',
    state_label: 'exiting',
    motion_state: 'moving',
    transition_phase: 'start',
    door_state: 'open',
    occupancy_label: 1,
    person_count: 1,
    memo: '상태 머신: 퇴실 시작'
  });
}

function sendExitComplete() {
  return sendMachineEvent({
    event_type: 'exit_complete',
    state_label: 'vacant_stable',
    motion_state: 'stationary',
    transition_phase: 'complete',
    door_state: 'closed',
    occupancy_label: 0,
    person_count: 0,
    memo: '상태 머신: 퇴실 완료, 문 닫힘'
  });
}

function sendBadSegment() {
  return sendMachineEvent({
    event_type: 'bad_segment',
    state_label: currentMachineState ? currentMachineState.phase : null,
    motion_state: 'unknown',
    transition_phase: 'exclude',
    memo: '상태 머신: 제외할 구간'
  });
}

function breathingLabel(kind) {
  return {shallow: '얕은 호흡', deep: '깊은 호흡', hold: '숨참기'}[kind] || '호흡';
}

function renderEventState(events, status) {
  const state = deriveEventState(events, status);
  currentLabelState = state;
  document.querySelectorAll('button.toggle-btn').forEach(btn => {
    btn.classList.remove('active');
    btn.setAttribute('aria-pressed', 'false');
  });

  document.querySelectorAll('.occupancy-toggle').forEach(btn => {
    if (btn.dataset.eventType === state.occupancyEventType) markActive(btn);
  });
  document.querySelectorAll('.location-toggle').forEach(btn => {
    if (btn.dataset.location === state.location && btn.dataset.schema === state.locationSchema) markActive(btn);
  });
  document.querySelectorAll('.breathing-toggle').forEach(btn => {
    btn.disabled = state.occupancyLabel !== 1;
    btn.title = state.occupancyLabel === 1 ? '' : '먼저 입실 또는 재실 상태를 기록하세요';
    if (btn.dataset.breathing === state.breathing) markActive(btn);
  });
  document.querySelectorAll('.event-toggle').forEach(btn => {
    if (btn.dataset.eventType === state.lastEventType) markActive(btn);
  });

  showLastEvent(state.lastEvent);
}

function deriveEventState(events, status) {
  const state = {
    lastEvent: status.last_event || null,
    lastEventType: status.last_event ? status.last_event.event_type : null,
    occupancyLabel: null,
    occupancyEventType: null,
    location: null,
    locationSchema: null,
    breathing: null
  };

  events.forEach(e => {
    if (e.event_type) {
      state.lastEvent = e;
      state.lastEventType = e.event_type;
    }
    if (e.occupancy_label !== null && e.occupancy_label !== undefined) {
      state.occupancyLabel = Number(e.occupancy_label);
      state.occupancyEventType = e.event_type;
      if (state.occupancyLabel === 0) {
        state.location = null;
        state.locationSchema = null;
        state.breathing = null;
      }
    }
    if (state.occupancyLabel === 1 && e.location_label !== null && e.location_label !== undefined) {
      state.location = String(e.location_label);
      state.locationSchema = e.location_schema || 'door_wall';
    }
    if (state.occupancyLabel === 1 && e.breathing_label) {
      state.breathing = String(e.breathing_label);
    }
  });

  if (status.last_event) {
    state.lastEvent = status.last_event;
    state.lastEventType = status.last_event.event_type;
  }
  return state;
}

function markActive(btn) {
  btn.classList.add('active');
  btn.setAttribute('aria-pressed', 'true');
}

function showLastEvent(event) {
  const el = document.getElementById('lastEvent');
  if (!event) {
    el.className = 'last-event empty';
    el.textContent = '아직 기록된 이벤트 없음';
    return;
  }
  el.className = 'last-event';
  const name = eventLabel(event);
  const time = event.timestamp ? formatDateTime(event.timestamp) : '';
  const memo = event.memo ? ' / 메모: ' + escapeHtml(event.memo) : '';
  el.innerHTML =
    '마지막 기록: <b>' + escapeHtml(name) + '</b><br>' +
    '저장 시각: <b>' + escapeHtml(time) + '</b>' + memo;
}

function eventLabel(event) {
  if (EVENT_LABELS[event.event_type]) {
    return EVENT_LABELS[event.event_type];
  }
  if (event.breathing_label) {
    const breathingLabels = {shallow: '얕은 호흡', normal: '일반 호흡', deep: '깊은 호흡', hold: '숨 참기', irregular: '불규칙 호흡', unknown: '알 수 없음'};
    const phase = event.breathing_phase ? ' ' + (event.breathing_phase === 'end' ? '종료' : '시작') : '';
    return (breathingLabels[event.breathing_label] || event.breathing_label) + phase;
  }
  if (event.location_label !== null && event.location_label !== undefined) {
    if ((event.location_schema || 'door_wall') === 'door_wall') {
      return cellHint('door_wall', event.location_label) + ' (' + (event.location_schema || 'door_wall') + ')';
    }
    return event.location_label + '번 위치' + (event.location_schema ? ' (' + event.location_schema + ')' : '');
  }
  return event.step_title || event.event_type || '이벤트';
}

function formatDateTime(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString('ko-KR', {hour12: false});
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;'
  }[ch]));
}

function renderSession(status) {
  const session = status.active_session;
  const sessionEl = document.getElementById('session');
  const stepsEl = document.getElementById('steps');
  stepsEl.innerHTML = '';
  if (!session) {
    autoEndSessionInFlight = false;
    sessionEl.textContent = '진행 중인 세션 없음';
    return;
  }

  const scenario = scenarios.find(s => s.id === session.scenario_id);
  const stepIndex = Number(session.current_step_index);
  const step = scenario && scenario.steps ? scenario.steps[stepIndex] : null;
  const nowMs = Number(status.timestamp_ms || 0) || Date.now();
  let elapsed = 0;
  if (session.step_started_at) {
    elapsed = Math.max(0, Math.floor((nowMs - Date.parse(session.step_started_at)) / 1000));
  }
  const duration = step ? Number(step.duration_seconds || 0) : 0;
  const remaining = duration > 0 ? Math.max(0, duration - elapsed) : 0;
  const targetEndedAtMs = Number(session.target_ended_at_ms || 0);
  const sessionRemaining = targetEndedAtMs > 0
    ? Math.max(0, Math.ceil((targetEndedAtMs - nowMs) / 1000))
    : null;
  sessionEl.innerHTML =
    '세션: <b>' + session.session_id + '</b><br>' +
    '시나리오: <b>' + session.scenario_name + '</b><br>' +
    '현재 단계: <b>' + (step ? step.title : '없음') + '</b><br>' +
    '경과 시간: <b>' + formatSeconds(elapsed) + '</b>' +
    (duration > 0 ? ' / 남은 시간: <b>' + formatSeconds(remaining) + '</b>' : '');

  if (sessionRemaining !== null) {
    sessionEl.innerHTML +=
      '<br>수집 타이머: <b>' + formatSeconds(sessionRemaining) + '</b>' +
      ' / 목표: <b>' + escapeHtml(session.target_duration_minutes || '') + '분</b>';
    maybeAutoEndSession(sessionRemaining);
  }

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
  if (h > 0) return h + '시간 ' + m + '분';
  if (m > 0) return m + '분 ' + s + '초';
  return s + '초';
}

function selectedScenario() {
  const id = document.getElementById('scenarioSelect')?.value;
  return scenarios.find(s => s.id === id) || null;
}

function scenarioOccupancyPayload(scenario) {
  if (scenario && scenario.id === 'm1_occupied') {
    return {
      occupancy_label: 1,
      person_count: 1,
      state_label: 'occupied_stationary'
    };
  }
  return {
    occupancy_label: 0,
    person_count: 0,
    state_label: 'vacant_stable'
  };
}

function baselineRestRemaining() {
  if (!baselineRest) return 0;
  return Math.max(0, Math.ceil((baselineRest.endedAtMs - Date.now()) / 1000));
}

function renderBaselineRest() {
  const target = document.getElementById('baselineRestStatus');
  if (!target) return;
  if (!baselineRest) {
    target.style.display = 'none';
    target.textContent = '';
    return;
  }
  const remaining = baselineRestRemaining();
  target.style.display = 'block';
  target.innerHTML =
    '<b>Baseline 휴식 중</b><br>' +
    '남은 시간: <b>' + formatSeconds(remaining) + '</b><br>' +
    '시나리오: <b>' + escapeHtml(baselineRest.scenarioName) + '</b>';
  if (remaining <= 0 && !baselineRest.endLogged && !baselineRestEventInFlight) {
    baselineRest.endLogged = true;
    baselineRestEventInFlight = true;
    const payload = Object.assign({
      event_type: 'baseline_rest_end',
      event_phase: 'rest_end',
      memo: 'baseline rest finished',
      collection_room_alias: baselineRest.roomAlias,
      door_position: baselineRest.doorPosition,
      allow_offline: true
    }, baselineRest.occupancyPayload);
    sendEvent(payload, {allowOffline: true}).finally(() => {
      baselineRestEventInFlight = false;
      const continueLoop = loopRecaptureActive;
      baselineRest = null;
      renderBaselineRest();
      if (continueLoop) {
        startNextLoopRecaptureSession();
      }
    });
  }
}

function startBaselineRest(session) {
  const scenario = selectedScenario() || (session ? scenarios.find(s => s.id === session.scenario_id) : null);
  const occupancyPayload = scenarioOccupancyPayload(scenario);
  baselineRest = {
    startedAtMs: Date.now(),
    endedAtMs: Date.now() + BASELINE_REST_SECONDS * 1000,
    scenarioName: scenario ? scenario.name : (session ? session.scenario_name : '선택 시나리오'),
    roomAlias: selectedRoomAlias(),
    doorPosition: selectedDoorPosition(),
    occupancyPayload,
    endLogged: false
  };
  sendEvent(Object.assign({
    event_type: 'baseline_rest_start',
    event_phase: 'rest_start',
    memo: 'baseline rest started: 3 minutes',
    collection_room_alias: baselineRest.roomAlias,
    door_position: baselineRest.doorPosition,
    allow_offline: true
  }, occupancyPayload), {allowOffline: true});
  renderBaselineRest();
}

function updateLoopRecaptureControls() {
  const startButton = document.getElementById('loopRecaptureStartButton');
  const stopButton = document.getElementById('loopRecaptureStopButton');
  const scanAllowed = canStartCollectionFlow(latestStatus);
  if (startButton) {
    startButton.disabled = loopRecaptureActive || loopRecaptureStarting || !scanAllowed;
    startButton.title = scanAllowed ? '' : scanGateReason(latestStatus);
  }
  if (stopButton) stopButton.disabled = !loopRecaptureActive;
}

function setRerequestLog(message) {
  const target = document.getElementById('rerequestLog');
  if (target) {
    target.textContent = '[' + new Date().toLocaleTimeString('ko-KR', {hour12: false}) + '] ' + message;
  }
}

async function startNextLoopRecaptureSession() {
  if (!loopRecaptureActive || loopRecaptureStarting) return null;
  if (latestStatus && latestStatus.active_session) {
    setRerequestLog('진행 중인 세션이 있어 다음 순환 수집 시작을 대기합니다.');
    return null;
  }
  loopRecaptureStarting = true;
  updateLoopRecaptureControls();
  loopRecaptureCycle += 1;
  baselineRestAfterSession = true;
  setRerequestLog('순환 수집 ' + loopRecaptureCycle + '회차 시작 요청 전송');
  const result = await startSession({loopCycle: loopRecaptureCycle});
  loopRecaptureStarting = false;
  updateLoopRecaptureControls();
  if (!result || result.ok === false) {
    loopRecaptureActive = false;
    baselineRestAfterSession = false;
    setRerequestLog('순환 수집 시작 실패. 루프를 중지했습니다.');
  }
  return result;
}

async function startLoopRecapture() {
  if (loopRecaptureActive) return;
  if (!canStartCollectionFlow(latestStatus)) {
    alert(scanGateReason(latestStatus));
    return;
  }
  if (latestStatus && latestStatus.active_session) {
    alert('진행 중인 세션이 있습니다. 종료 후 순환 수집을 시작하세요.');
    return;
  }
  loopRecaptureActive = true;
  loopRecaptureCycle = 0;
  updateLoopRecaptureControls();
  await startNextLoopRecaptureSession();
}

function stopLoopRecapture() {
  loopRecaptureActive = false;
  baselineRestAfterSession = false;
  updateLoopRecaptureControls();
  setRerequestLog('순환 수집 중지. 현재 진행 중인 세션은 수집 화면에서 직접 종료하세요.');
}

async function sendControl(action) {
  if (action === 'start_scan' && !canStartScan(latestStatus)) {
    alert(scanGateReason(latestStatus));
    return null;
  }
  const target = document.getElementById('rerequestLog');
  if (target) target.textContent = action + ' 요청 중...';
  const res = await fetch('/api/control', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({action})
  });
  const data = await res.json().catch(async () => ({error: await res.text()}));
  if (!res.ok || data.ok === false) {
    if (target) target.textContent = data.error || data.detail || JSON.stringify(data);
    alert(data.error || data.detail || JSON.stringify(data));
    return null;
  }
  if (target) {
    target.textContent = '[' + new Date().toLocaleTimeString('ko-KR', {hour12: false}) + '] ' + data.detail;
  }
  if (data.event) showLastEvent(data.event);
  await refresh();
  return data;
}

function sleep(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

async function waitForRecordingReady(timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() <= deadline) {
    await refresh();
    if (isRecordingReady(latestStatus)) return true;
    await sleep(500);
  }
  await refresh();
  return isRecordingReady(latestStatus);
}

async function ensureRecordingForEvent() {
  if (isRecordingReady(latestStatus)) return true;
  if (!canStartScan(latestStatus)) {
    alert(scanGateReason(latestStatus));
    return false;
  }
  if (quickRecordingStarting) {
    return await waitForRecordingReady();
  }

  quickRecordingStarting = true;
  setEventControlsLocked(true, '데이터 수집을 시작하는 중입니다. Live Raw CSI 확인 후 이벤트가 저장됩니다.');
  try {
    const started = await sendControl('start_scan');
    if (!started) return false;
    const ready = await waitForRecordingReady();
    if (!ready) {
      alert('데이터 수집 시작 요청은 보냈지만 Live Raw CSI가 아직 확인되지 않았습니다. ESP 연결과 UI 상태를 확인하세요.');
      return false;
    }
    return true;
  } finally {
    quickRecordingStarting = false;
    await refresh();
  }
}

async function postSession(payload) {
  const res = await fetch('/api/session', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload)
  });
  const data = await res.json().catch(async () => ({error: await res.text()}));
  if (!res.ok) {
    alert(data.error || JSON.stringify(data));
    return;
  }
  showLastEvent(data.step_event || data.event || data.start_event);
  await refresh();
  return data;
}

function setQuickDurationMinutes(minutes) {
  quickDurationMinutes = minutes === 60 ? 60 : 10;
  [10, 60].forEach(value => {
    const btn = document.getElementById('quickDuration' + value);
    if (btn) btn.classList.toggle('active', value === quickDurationMinutes);
  });
  renderQuickSessionStatus(latestStatus || {});
}

function quickLabelScenarioId(kind) {
  return {
    empty: 'quick_empty_none_unknown',
    door_normal: 'quick_occupied_door_side_breathing_normal',
    wall_normal: 'quick_occupied_wall_side_breathing_normal',
    bad: 'quick_bad_segment'
  }[kind] || null;
}

function quickLabelName(kind) {
  return {
    empty: '공실 / 위치없음 / 호흡없음',
    door_normal: '문쪽 / 재실 / 일반호흡',
    wall_normal: '벽쪽 / 재실 / 일반호흡',
    bad: '불량 구간'
  }[kind] || kind;
}

function renderQuickSessionStatus(status) {
  const target = document.getElementById('quickSessionStatus');
  if (!target) return;
  const snapshot = status || {};
  const session = snapshot.active_session;
  if (!session) {
    target.className = 'readiness unknown';
    target.innerHTML =
      '<b>대기 중</b><br>' +
      quickDurationMinutes + '분을 선택한 상태입니다. 이벤트 버튼을 누르면 라벨 세션이 시작됩니다.';
    return;
  }

  const nowMs = Number(snapshot.timestamp_ms || 0) || Date.now();
  const startedMs = Number(session.started_at_ms || 0);
  const elapsed = startedMs > 0 ? Math.max(0, Math.floor((nowMs - startedMs) / 1000)) : 0;
  const targetEndedAtMs = Number(session.target_ended_at_ms || 0);
  const remaining = targetEndedAtMs > 0
    ? Math.max(0, Math.ceil((targetEndedAtMs - nowMs) / 1000))
    : null;
  target.className = 'readiness collecting';
  target.innerHTML =
    '<b>라벨 세션 수집 중</b><br>' +
    '라벨: <b>' + escapeHtml(session.scenario_name || session.scenario_id || '') + '</b><br>' +
    '진행 시간: <b>' + formatSeconds(elapsed) + '</b>' +
    (remaining !== null ? ' / 남은 시간: <b>' + formatSeconds(remaining) + '</b>' : '') +
    '<div class="readiness-meta">정지를 누르면 목표 시간 전이라도 현재까지 저장된 raw CSI와 이벤트 메타데이터를 유지하고 수집을 종료합니다.</div>';
}

async function startQuickLabelSession(kind) {
  const scenarioId = quickLabelScenarioId(kind);
  if (!scenarioId) {
    alert('알 수 없는 빠른 라벨입니다: ' + kind);
    return null;
  }
  if (latestStatus && latestStatus.active_session) {
    alert('이미 라벨 수집 세션이 진행 중입니다. 먼저 정지를 누른 뒤 새 라벨을 시작하세요.');
    return null;
  }
  if (!canStartCollectionFlow(latestStatus)) {
    alert(scanGateReason(latestStatus));
    return null;
  }

  const label = quickLabelName(kind);
  return await postSession({
    action: 'start',
    scenario_id: scenarioId,
    operator: valueOrNull('operator'),
    memo: 'quick label collection: ' + label + ' / target=' + quickDurationMinutes + 'm',
    collection_room_alias: selectedRoomAlias(),
    door_position: selectedDoorPosition(),
    duration_minutes: quickDurationMinutes,
    activate_scan: true
  });
}

async function stopQuickCollection() {
  if (latestStatus && latestStatus.active_session) {
    await postSession({
      action: 'end',
      memo: 'manual stop from quick collection UI'
    });
    return;
  }
  await sendControl('stop_scan');
}

function setSessionDurationMinutes(minutes) {
  const input = document.getElementById('sessionDurationMinutes');
  if (input) input.value = String(minutes);
}

function sessionDurationMinutes() {
  const input = document.getElementById('sessionDurationMinutes');
  const minutes = Number(input ? input.value : 10);
  if (!Number.isFinite(minutes) || minutes <= 0) {
    alert('수집 시간은 1분 이상으로 입력해야 합니다.');
    return null;
  }
  if (minutes > 1440) {
    alert('수집 시간은 1440분 이하로 입력해야 합니다.');
    return null;
  }
  return Math.floor(minutes);
}

function maybeAutoEndSession(sessionRemainingSeconds) {
  if (sessionRemainingSeconds > 0 || autoEndSessionInFlight) return;
  const finishingSession = latestStatus ? latestStatus.active_session : null;
  autoEndSessionInFlight = true;
  postSession({
    action: 'end',
    memo: 'auto-ended after target duration'
  }).then(() => {
    if (baselineRestAfterSession) {
      baselineRestAfterSession = false;
      startBaselineRest(finishingSession);
    }
  }).finally(() => {
    autoEndSessionInFlight = false;
  });
}

async function startSession(options = {}) {
  if (!canStartCollectionFlow(latestStatus)) {
    alert(scanGateReason(latestStatus));
    return null;
  }
  const durationMinutes = sessionDurationMinutes();
  if (!durationMinutes) return null;
  const memo = valueOrNull('sessionMemo') || '';
  const loopMemo = options.loopCycle ? ('loop cycle ' + options.loopCycle) : '';
  return await postSession({
    action: 'start',
    scenario_id: document.getElementById('scenarioSelect').value,
    operator: valueOrNull('operator'),
    memo: [memo, loopMemo].filter(Boolean).join(' / '),
    collection_room_alias: selectedRoomAlias(),
    door_position: selectedDoorPosition(),
    duration_minutes: durationMinutes,
    activate_scan: true
  });
}

async function startBaselineRecapture() {
  await startLoopRecapture();
}

async function nextStep() {
  await postSession({action: 'next_step'});
}

async function endSession() {
  const finishingSession = latestStatus ? latestStatus.active_session : null;
  await postSession({action: 'end', memo: valueOrNull('sessionMemo') || ''});
  if (baselineRestAfterSession) {
    baselineRestAfterSession = false;
    startBaselineRest(finishingSession);
  }
}

async function sendEvent(payload, options = {}) {
  const allowOffline = Boolean(options.allowOffline || payload.allow_offline);
  const autoStart = Boolean(options.autoStart);
  if (!allowOffline && autoStart) {
    const ready = await ensureRecordingForEvent();
    if (!ready) return;
  }
  if (!allowOffline && !isRecordingReady(latestStatus)) {
    alert('Live Raw CSI가 수신 중일 때만 이벤트를 기록할 수 있습니다. 8765 화면의 Live Raw CSI가 갱신되는지 먼저 확인하세요.');
    return;
  }
  if (!allowOffline && machineSettlingLocked()) {
    alert(settleLockMessage());
    return;
  }
  if (!payload.collection_room_alias) payload.collection_room_alias = selectedRoomAlias();
  if (!payload.door_position) payload.door_position = selectedDoorPosition();
  const payloadMarksOccupied = payload.occupancy_label === 1 || payload.occupancy_label === '1';
  if (payload.breathing_label && !payloadMarksOccupied && (!currentLabelState || currentLabelState.occupancyLabel !== 1)) {
    alert('호흡 이벤트는 재실 상태에서만 기록할 수 있습니다. 먼저 입실 버튼을 눌러주세요.');
    return;
  }
  setPendingToggle(payload, true);
  const res = await fetch('/api/events', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload)
  });
  const data = await res.json().catch(async () => ({error: await res.text()}));
  setPendingToggle(payload, false);
  if (!res.ok) {
    alert(data.error || JSON.stringify(data));
    return;
  }
  if (data.event) showLastEvent(data.event);
  await refresh();
}

function sendCombinedLabel(kind) {
  return startQuickLabelSession(kind);
}

function setPendingToggle(payload, pending) {
  document.querySelectorAll('button.toggle-btn').forEach(btn => {
    const matches =
      (payload.event_type && btn.dataset.eventType === payload.event_type) ||
      (payload.location_label !== null && payload.location_label !== undefined &&
        btn.dataset.location === String(payload.location_label) &&
        (!payload.location_schema || btn.dataset.schema === payload.location_schema)) ||
      (payload.breathing_label && btn.dataset.breathing === payload.breathing_label);
    if (matches) btn.classList.toggle('pending', pending);
  });
}

function valueOrNull(id) {
  const value = document.getElementById(id).value;
  return value === '' ? null : value;
}

async function sendCustom() {
  const loc = valueOrNull('location');
  await sendEvent({
    event_type: valueOrNull('eventType') || 'note',
    occupancy_label: valueOrNull('occupancy'),
    location_label: loc,
    location_schema: loc === null ? null : currentLocationSchema,
    grid_shape: loc === null ? null : gridShape(currentLocationSchema),
    collection_room_alias: selectedRoomAlias(),
    door_position: selectedDoorPosition(),
    breathing_label: valueOrNull('breathing'),
    posture: valueOrNull('posture'),
    person_count: valueOrNull('personCount'),
    memo: valueOrNull('memo') || ''
  });
}

document.getElementById('roomAlias').addEventListener('change', renderLocationControls);
document.getElementById('doorPosition').addEventListener('change', () => {
  renderLocationControls();
  refresh();
});
document.getElementById('scenarioSelect').addEventListener('change', syncLocationSchemaFromScenario);
initScreens();
renderLocationControls();
loadScenarios().then(() => {
  syncLocationSchemaFromScenario();
  refresh();
});
setInterval(refresh, 1000);
</script>
</body>
</html>
"""
