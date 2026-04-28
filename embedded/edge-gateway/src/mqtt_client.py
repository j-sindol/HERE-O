import json
import logging
import time
from datetime import datetime, timezone
from typing import Optional

import paho.mqtt.client as mqtt

from .config import (
    MQTT_BROKER, MQTT_PORT, RPI_SERIAL,
    HEALTHCHECK_INTERVAL_S,
    topic_healthcheck, topic_occupancy,
    topic_control_system, topic_control_baseline, topic_control_layout,
    topic_home_assignment,
)
from .home_id_manager import HomeIdManager
from .mode_manager import ModeManager

logger = logging.getLogger(__name__)


def _utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + \
           f"{datetime.now(timezone.utc).microsecond // 1000:03d}Z"


class MqttGatewayClient:
    """Full MQTT client for the HERE:O gateway protocol.

    Publishes: healthcheck, occupancy
    Subscribes: home-assignment, control/system, control/baseline, control/layout
    """

    def __init__(self, home_id_mgr: HomeIdManager, mode_mgr: ModeManager) -> None:
        self._home_id_mgr = home_id_mgr
        self._mode_mgr = mode_mgr
        self._home_id: Optional[str] = None
        self._layout: Optional[dict] = None
        self._baseline: Optional[dict] = None

        self._client = mqtt.Client()
        self._client.on_connect    = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message    = self._on_message
        self._connected = False

        # LWT: signal OFFLINE if RPi disconnects unexpectedly
        self._client.will_set(
            f"hereo/device/{RPI_SERIAL}/status",
            json.dumps({"status": "OFFLINE", "serial": RPI_SERIAL}),
            qos=1, retain=False
        )

    # ── Connection ────────────────────────────────────────────────────────────

    def connect(self) -> None:
        try:
            self._client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
            self._client.loop_start()
        except OSError as exc:
            logger.warning("MQTT unavailable, running offline: %s", exc)

    def _on_connect(self, client, userdata, flags, rc) -> None:
        self._connected = rc == 0
        if not self._connected:
            logger.error("MQTT connect failed: rc=%d", rc)
            return
        logger.info("MQTT connected: %s:%d", MQTT_BROKER, MQTT_PORT)
        # Always subscribe to home-assignment first; retained message arrives immediately.
        client.subscribe(topic_home_assignment(RPI_SERIAL), qos=1)
        logger.debug("subscribed: %s", topic_home_assignment(RPI_SERIAL))

    def _on_disconnect(self, client, userdata, rc) -> None:
        self._connected = False
        logger.warning("MQTT disconnected: rc=%d", rc)

    # ── Inbound message router ─────────────────────────────────────────────────

    def _on_message(self, client, userdata, msg) -> None:
        try:
            payload = json.loads(msg.payload.decode())
        except json.JSONDecodeError:
            logger.warning("bad JSON on topic %s", msg.topic)
            return

        home_id = self._home_id

        if msg.topic == topic_home_assignment(RPI_SERIAL):
            self._handle_home_assignment(payload)

        elif home_id and msg.topic == topic_control_system(home_id):
            self._mode_mgr.on_control_system(payload)

        elif home_id and msg.topic == topic_control_baseline(home_id):
            self._baseline = payload
            logger.info("baseline received: v=%s", payload.get("baseline_version"))

        elif home_id and msg.topic == topic_control_layout(home_id):
            self._layout = payload
            logger.info("layout received: %d esp nodes", len(payload.get("esp_nodes", [])))

    def _handle_home_assignment(self, payload: dict) -> None:
        self._home_id_mgr.on_home_assignment(payload)
        home_id = self._home_id_mgr.get_home_id()
        if home_id and home_id != self._home_id:
            self._home_id = home_id
            self._subscribe_home_topics(home_id)

    def _subscribe_home_topics(self, home_id: str) -> None:
        topics = [
            (topic_control_system(home_id),   1),
            (topic_control_baseline(home_id), 1),
            (topic_control_layout(home_id),   1),
        ]
        for topic, qos in topics:
            self._client.subscribe(topic, qos=qos)
            logger.debug("subscribed: %s", topic)

    # ── Outbound publishers ────────────────────────────────────────────────────

    def publish_healthcheck(self) -> None:
        home_id = self._home_id
        if not home_id or not self._connected:
            return
        payload = json.dumps({
            "home_id":   home_id,
            "timestamp": _utcnow(),
        })
        self._client.publish(topic_healthcheck(home_id), payload, qos=1)

    def publish_occupancy(
        self,
        person_count: int,
        status: str,
        location_zone: list,
        alive_node: list,
        tmp: float,
    ) -> None:
        home_id = self._home_id
        if not home_id or not self._connected:
            return
        payload = json.dumps({
            "home_id":       home_id,
            "person_count":  person_count,
            "status":        status,
            "location_zone": location_zone,
            "alive_node":    alive_node,
            "tmp":           tmp,
            "timestamp":     _utcnow(),
        })
        self._client.publish(topic_occupancy(home_id), payload, qos=0)

    # ── Accessors ─────────────────────────────────────────────────────────────

    def get_layout(self) -> Optional[dict]:
        return self._layout

    def get_baseline(self) -> Optional[dict]:
        return self._baseline

    def get_home_id(self) -> Optional[str]:
        return self._home_id

    @property
    def is_connected(self) -> bool:
        return self._connected
