import asyncio
import logging

from config import HEALTHCHECK_SECS, OCCUPANCY_SECS
from csi_receiver import start_csi_receiver
from inference import InferenceEngine
from mqtt_client import MQTTClient
from node_tracker import NodeTracker
from state import Mode, State
from store import load_home_id, load_layout
from switch_controller import SwitchController
from ws_uploader import BaselineUploader

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
log = logging.getLogger(__name__)


async def main():
    state        = State()
    node_tracker = NodeTracker()
    engine       = InferenceEngine()
    switch       = SwitchController()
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
        log.info("cached layout loaded (%d nodes)", len(cached.get("esp_nodes", [])))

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

    async def switch_loop():
        """스캔 중 SWITCH_ROLE 사이클 제어 [device-device 4]"""
        while True:
            if state.is_scanning:
                node_ids = [n["esp_num"] for n in (mqtt.layout or {}).get("esp_nodes", [])]
                await switch.run_cycle(node_ids)
            else:
                await asyncio.sleep(0.5)

    await start_csi_receiver(node_tracker, engine, state, ws_queue)
    log.info("gateway running — mode: IDLE")

    try:
        await asyncio.gather(
            healthcheck_loop(),
            occupancy_loop(),
            switch_loop(),
        )
    except asyncio.CancelledError:
        pass
    finally:
        switch.close()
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
