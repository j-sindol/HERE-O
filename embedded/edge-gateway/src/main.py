"""HERE:O Edge Gateway — main entry point.

Start with:
    python -m src.main

Key environment variables:
    RPI_SERIAL          Unique serial of this RPi (default: RPI-DEFAULT-SERIAL)
    MQTT_BROKER         Mosquitto broker address (default: localhost)
    SERVER_WS_URL       EC2 WebSocket base URL for baseline upload
    TX_ROTATION_INTERVAL_S  Auto TX rotation period in seconds (0 = off)
"""

import logging
import signal
import sys
import time
from typing import List

from .baseline_ws_client import BaselineWsClient
from .csi_collector import CsiCollector, CsiFrame
from .config import HEALTHCHECK_INTERVAL_S, OCCUPANCY_INTERVAL_S, TX_ROTATION_INTERVAL_S
from .home_id_manager import HomeIdManager
from .mode_manager import GatewayMode, ModeManager
from .mqtt_client import MqttGatewayClient
from .node_discovery import NodeDiscovery
from .node_registry import NodeRegistry
from .role_controller import RoleController

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)-22s %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("gateway")


# ── Occupancy inference placeholder ───────────────────────────────────────────
# Replace this function with actual edge AI model inference.
def infer_occupancy(frames: List[CsiFrame], layout: dict | None):
    return {
        "person_count":  0,
        "status":        "UNKNOWN",
        "location_zone": [],
    }


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    registry    = NodeRegistry()
    home_id_mgr = HomeIdManager()
    mode_mgr    = ModeManager()
    role_ctrl   = RoleController(registry)
    mqtt_client = MqttGatewayClient(home_id_mgr, mode_mgr)

    # Sliding window of recent CSI frames for occupancy inference and baseline upload.
    recent_frames: List[CsiFrame] = []
    baseline_ws: BaselineWsClient | None = None

    def on_csi(src_ip: str, frame: CsiFrame) -> None:
        recent_frames.append(frame)
        # Keep only the last 5 seconds at ~20 Hz → 100 frames max.
        if len(recent_frames) > 100:
            recent_frames.pop(0)
        if baseline_ws is not None:
            baseline_ws.feed_frame(frame)

    def on_mode_change(old: GatewayMode, new: GatewayMode) -> None:
        nonlocal baseline_ws
        if new == GatewayMode.BASELINE_LEARNING:
            home_id = mqtt_client.get_home_id()
            n_nodes = len(registry.all_nodes())
            if home_id:
                baseline_ws = BaselineWsClient(
                    home_id,
                    n_nodes,
                    on_session_closed=lambda: mode_mgr.set_mode(GatewayMode.IDLE),
                )
                baseline_ws.run_session()
        elif old == GatewayMode.BASELINE_LEARNING:
            baseline_ws = None

    mode_mgr.set_callback(on_mode_change)

    # Start subsystems
    discovery = NodeDiscovery(registry)
    collector = CsiCollector(on_csi)
    mqtt_client.connect()
    discovery.start()
    collector.start()

    logger.info("gateway running — waiting for home_id via MQTT home-assignment")

    def shutdown(sig, frame) -> None:
        logger.info("shutting down")
        collector.stop()
        discovery.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    last_healthcheck = 0.0
    last_occupancy   = 0.0
    last_rotation    = time.time()

    while True:
        now = time.time()

        # ── Healthcheck (30 s) ────────────────────────────────────────────────
        if now - last_healthcheck >= HEALTHCHECK_INTERVAL_S:
            mqtt_client.publish_healthcheck()
            last_healthcheck = now

        # ── Occupancy stream (500 ms, FIRE / RESCUE only) ─────────────────────
        if mode_mgr.is_scanning() and now - last_occupancy >= OCCUPANCY_INTERVAL_S:
            result = infer_occupancy(recent_frames, mqtt_client.get_layout())
            mqtt_client.publish_occupancy(
                person_count  = result["person_count"],
                status        = result["status"],
                location_zone = result["location_zone"],
                alive_node    = registry.alive_node_ids(),
            )
            last_occupancy = now

        # ── TX rotation (optional) ────────────────────────────────────────────
        if TX_ROTATION_INTERVAL_S > 0 and now - last_rotation >= TX_ROTATION_INTERVAL_S:
            role_ctrl.rotate_tx()
            last_rotation = now

        # ── Status log ───────────────────────────────────────────────────────
        if int(now) % 60 == 0 and now - last_healthcheck < 1:
            nodes = registry.all_nodes()
            tx = registry.get_tx()
            logger.info("nodes=%d tx=%s mode=%s home_id=%s",
                        len(nodes),
                        tx.node_id if tx else "none",
                        mode_mgr.get_mode().value,
                        mqtt_client.get_home_id() or "pending")

        time.sleep(0.1)


if __name__ == "__main__":
    main()
