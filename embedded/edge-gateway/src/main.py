"""HERE:O Edge Gateway — main entry point.

Start with:
    python -m src.main

Key environment variables:
    RPI_SERIAL          Unique serial of this RPi (default: RPI-DEFAULT-SERIAL)
    MQTT_BROKER         Mosquitto broker address (default: localhost)
    SERVER_WS_URL       EC2 WebSocket base URL for baseline upload
    TX_ROTATION_INTERVAL_S  Auto TX rotation period in seconds (0 = off)
"""

import asyncio
import logging
import signal
import sys
import time
from typing import List

from config import HEALTHCHECK_SECS, OCCUPANCY_SECS, TX_ROTATION_INTERVAL_S
from csi_receiver import start_csi_receiver
from inference import InferenceEngine
from mqtt_client import MQTTClient
from node_discovery import NodeDiscovery
from node_tracker import NodeTracker
from role_controller import RoleController
from state import Mode, State
from store import load_home_id, load_layout
from ws_uploader import BaselineUploader

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
log = logging.getLogger(__name__)


async def main():
    # 객체 초기화
    state = State()
    node_tracker = NodeTracker()

    mode_mgr = ModeManager()
    role_ctrl = RoleController(registry)

    engine = InferenceEngine()
    ws_queue: asyncio.Queue = asyncio.Queue(maxsize=200)

    # 이전 실행에서 저장된 home_id 복구 (LWT 설정 및 빠른 부팅을 위해)
    if saved_hid := load_home_id():
        state.set_home_id(saved_hid)

    loop = asyncio.get_running_loop()

    async def on_mode_change(new_mode: str):
        if new_mode == Mode.BASELINE_LEARNING:
            asyncio.create_task(_run_baseline(state, ws_queue))
        elif new_mode == Mode.IDLE:
            # 진행 중인 baseline 세션을 정상 종료
            await ws_queue.put(None)

    mqtt = MQTTClient(state, node_tracker, loop, on_mode_change=on_mode_change)
    mqtt.connect()

    # ── 부팅 시퀀스 [5.1]: home-assignment 수신 대기 ────────────────────────────
    log.info("booting — waiting for home-assignment…")
    await state.wait_home_id()
    log.info("home_id: %s", state.home_id)

    # 이전 layout 캐시 복구
    if cached := load_layout():
        mqtt.layout = cached
        log.info(
            "cached layout loaded (%d nodes)", len(cached.get("esp_nodes", []))
        )

    async def on_mode_change(old: GatewayMode, new: GatewayMode):
        if new == GatewayMode.BASELINE_LEARNING:
            home_id = mqtt_client.get_home_id()
            if home_id:
                logger.info(f"Starting Baseline Session for Home: {home_id}")
                main.current_ws = BaselineWsClient(
                    home_id, len(registry.all_nodes())
                )
                # 비동기 태스크로 세션 실행 (메인 루프 방해 금지)
                main.baseline_task = asyncio.create_task(
                    main.current_ws.run_session_async()
                )
        elif old == GatewayMode.BASELINE_LEARNING:
            if hasattr(main, "current_ws"):
                main.current_ws = None
                logger.info("Baseline Session Ended")

    discovery = NodeDiscovery(registry)
    collector = CsiCollector(on_csi)

    discovery.start()
    collector.start()

    logger.info("Gateway running — waiting for home_id assignment")

    # ── 주기 태스크 ────────────────────────────────────────────────────────────

    async def healthcheck_loop():
        """30초마다 healthcheck 발행 [1.2]"""
        while True:
            await asyncio.sleep(HEALTHCHECK_SECS)
            mqtt.publish_healthcheck()

    async def occupancy_loop():
        """FIRE/RESCUE 모드에서 500ms마다 occupancy 발행 [1.3]"""
        while True:
            await asyncio.sleep(OCCUPANCY_SECS)
            if state.is_scanning:
                result = engine.detect(mqtt.baseline, mqtt.layout)
                mqtt.publish_occupancy(result)

    await start_csi_receiver(node_tracker, engine, state, ws_queue)
    log.info("gateway running — mode: IDLE")

    try:
        await asyncio.gather(
            healthcheck_loop(),
            occupancy_loop(),
            tx_rotation_loop(),
        )
    except asyncio.CancelledError:
        pass
    finally:
        collector.stop()
        discovery.stop()
        mqtt.disconnect()
        log.info("gateway stopped")


async def _run_baseline(state: State, queue: asyncio.Queue):
    """BASELINE_LEARNING 모드에서 WebSocket 업로드 세션 실행 [2]"""
    uploader = BaselineUploader(state)
    await uploader.run(queue)
    state.transition("STOP_SCAN", "IDLE")
    log.info("baseline session complete — mode → IDLE")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
