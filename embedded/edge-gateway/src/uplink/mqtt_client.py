import asyncio
import json
import logging
import ssl
from datetime import datetime, timezone
from typing import Awaitable, Callable

import paho.mqtt.client as mqtt

from core.config import (
    DEVICE_SERIAL,
    MQTT_BROKER,
    MQTT_PATH,
    MQTT_PORT,
    MQTT_USE_TLS,
)
from core.state import State
from core.store import (
    load_baseline,
    load_home_id,
    save_baseline,
    save_home_id,
    save_layout,
)
from nodes.node_tracker import NodeTracker

log = logging.getLogger(__name__)

OnModeChange = Callable[[str], Awaitable[None]]
OnLayoutUpdate = Callable[[dict], None]
OnEspOn = Callable[[], Awaitable[None]]
OnHomeAssignment = Callable[[str], None]


def _ts() -> str:
    return (
        datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    )


class MQTTClient:
    def __init__(
        self,
        state: State,
        node_tracker: NodeTracker,
        loop: asyncio.AbstractEventLoop,
        on_mode_change: OnModeChange | None = None,
        on_layout_update: OnLayoutUpdate | None = None,
        on_home_assignment: OnHomeAssignment | None = None,
        on_esp_on: OnEspOn | None = None,
    ):
        self.state = state
        self.node_tracker = node_tracker
        self._loop = loop
        self._on_mode_change = on_mode_change
        self._on_layout_update = on_layout_update
        self._on_home_assignment = on_home_assignment
        self._on_esp_on = on_esp_on

        self.baseline: dict | None = load_baseline()
        self.layout: dict | None = None

        self._client = mqtt.Client(
            client_id=f"edge-{DEVICE_SERIAL}",
            clean_session=True,
            callback_api_version=mqtt.CallbackAPIVersion.VERSION1,
            transport="websockets",
        )
        self._client.ws_set_options(path=MQTT_PATH)
        if MQTT_USE_TLS:
            self._client.tls_set(cert_reqs=ssl.CERT_REQUIRED)
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message
        self._client.on_disconnect = self._on_disconnect

        if saved_hid := load_home_id():
            self._set_lwt(saved_hid)

    def connect(self):
        self._client.connect_async(MQTT_BROKER, MQTT_PORT, keepalive=60)
        self._client.loop_start()

    def disconnect(self):
        self._client.loop_stop()
        self._client.disconnect()

    def _set_lwt(self, home_id: str):
        self._client.will_set(
            f"hereo/{home_id}/status/healthcheck",
            json.dumps({"home_id": home_id, "status": "OFFLINE"}),
            qos=1,
        )

    def _on_connect(self, client, userdata, flags, rc):
        if rc != 0:
            log.error("MQTT connect failed (rc=%d)", rc)
            return
        log.info("MQTT connected to %s:%d", MQTT_BROKER, MQTT_PORT)
        client.subscribe(
            f"hereo/device/{DEVICE_SERIAL}/home-assignment", qos=1
        )
        if hid := self.state.home_id:
            client.subscribe(
                [
                    (f"hereo/{hid}/control/system", 1),
                    (f"hereo/{hid}/control/baseline", 1),
                    (f"hereo/{hid}/control/layout", 1),
                    (f"hereo/{hid}/control/esp/on", 1),
                ]
            )
            log.info("re-subscribed to control topics (home_id=%s)", hid)

    def _on_disconnect(self, client, userdata, rc):
        log.warning("MQTT disconnected (rc=%d) - paho will auto-reconnect", rc)

    def _on_message(self, client, userdata, msg):
        future = asyncio.run_coroutine_threadsafe(
            self._dispatch(msg.topic, msg.payload), self._loop
        )
        future.add_done_callback(self._log_dispatch_exception)

    @staticmethod
    def _log_dispatch_exception(future) -> None:
        try:
            future.result()
        except Exception:
            log.exception("MQTT dispatch failed")

    async def _dispatch(self, topic: str, payload: bytes):
        try:
            data = json.loads(payload)
        except json.JSONDecodeError:
            log.warning("invalid JSON on %s", topic)
            return

        hid = self.state.home_id
        if topic == f"hereo/device/{DEVICE_SERIAL}/home-assignment":
            await self._handle_home_assignment(data)
        elif hid and topic == f"hereo/{hid}/control/system":
            await self._handle_system(data)
        elif hid and topic == f"hereo/{hid}/control/baseline":
            await self._handle_baseline(data)
        elif hid and topic == f"hereo/{hid}/control/layout":
            await self._handle_layout(data)
        elif hid and topic == f"hereo/{hid}/control/esp/on":
            await self._handle_esp_on()

    async def _handle_home_assignment(self, data: dict):
        hid = data.get("home_id")
        if not hid:
            return
        previous_hid = self.state.home_id
        self.state.set_home_id(hid)
        save_home_id(hid)
        self._set_lwt(hid)
        if previous_hid and previous_hid != hid:
            self._client.unsubscribe(
                [
                    f"hereo/{previous_hid}/control/system",
                    f"hereo/{previous_hid}/control/baseline",
                    f"hereo/{previous_hid}/control/layout",
                ]
            )
        self._client.subscribe(
            [
                (f"hereo/{hid}/control/system", 1),
                (f"hereo/{hid}/control/baseline", 1),
                (f"hereo/{hid}/control/layout", 1),
                (f"hereo/{hid}/control/esp/on", 1),
            ]
        )
        if self._on_home_assignment:
            self._on_home_assignment(hid)
        log.info("home_id -> %s", hid)

    async def _handle_system(self, data: dict):
        cmd = data.get("command", "")
        mode = data.get("mode", "")
        if not cmd and not mode:
            return
        if mode == "BASELINE_LEARNING":
            self.state.set_baseline_trigger(data.get("trigger"))
        if not self.state.transition(cmd, mode):
            log.warning("invalid command/mode: %s/%s - ignored", cmd, mode)
            return
        log.info("mode -> %s", mode)
        if self._on_mode_change:
            await self._on_mode_change(mode)

    async def _handle_baseline(self, data: dict):
        cur_ver = (self.baseline or {}).get("baseline_version", -1)
        new_ver = data.get("baseline_version", 0)
        if new_ver < cur_ver:
            log.info("baseline v%d rejected (have v%d)", new_ver, cur_ver)
            return
        self.baseline = data
        save_baseline(data)

    async def _handle_layout(self, data: dict):
        self.layout = data
        save_layout(data)
        if self._on_layout_update:
            self._on_layout_update(data)

    async def _handle_esp_on(self):
        log.info("esp/on received - turning relay ON")
        if self._on_esp_on:
            log.info("esp/on callback start")
            try:
                await self._on_esp_on()
            except Exception:
                log.exception("esp/on callback failed")
                raise
            log.info("esp/on callback complete")
        else:
            log.warning("esp/on callback missing")

    def publish_healthcheck(self):
        hid = self.state.home_id
        if not hid:
            return
        self._client.publish(
            f"hereo/{hid}/status/healthcheck",
            json.dumps({"home_id": hid, "timestamp": _ts()}),
            qos=1,
        )

    def publish_breathing(self, result) -> None:
        hid = self.state.home_id
        if not hid:
            return
        payload = json.dumps(
            {
                "home_id": hid,
                "breathing_detected": result.breathing_detected,
                "confidence": result.confidence,
                "estimated_bpm": result.estimated_bpm,
                "spectral_peak_hz": result.spectral_peak_hz,
                "model_version": result.model_version,
                "inference_latency_ms": result.inference_latency_ms,
                "timestamp": _ts(),
            }
        )
        self._client.publish(f"hereo/{hid}/event/breathing", payload, qos=0)

    def publish_occupancy(
        self,
        person_count: int,
        status: str,
        location_zone: list,
        alive_node: list,
    ) -> None:
        hid = self.state.home_id
        if not hid:
            return
        payload = json.dumps(
            {
                "home_id": hid,
                "person_count": person_count,
                "status": status,
                "location_zone": location_zone,
                "alive_node": alive_node,
                "timestamp": _ts(),
            }
        )
        self._client.publish(f"hereo/{hid}/event/occupancy", payload, qos=0)
