import asyncio
import logging
import os
import subprocess
from pathlib import Path

from core.config import (
    HEALTHCHECK_SECS,
    OCCUPANCY_SECS,
    TX_ROTATION_FRAME_THRESHOLD,
    TX_ROTATION_TRIGGER,
    TX_ROTATION_INTERVAL_S,
    TX_REBOOT_BUDGET_S,
    TDM_PACKET_COUNT,
    TDM_INTERVAL_MS,
    TDM_GUARD_TIME_MS,
)
from core.relay import RelayController
from core.state import Mode, State
from core.tx_rotation import FrameRotationController
from core.store import load_home_id, load_layout
from nodes.node_discovery import NodeDiscovery
from nodes.pairing_manager import PairingManager
from nodes.node_registry import NodeRegistry, NodeRole
from nodes.node_tracker import NodeTracker
from nodes.role_controller import RoleController
from pipeline.csi_receiver import start_csi_receiver
from pipeline.inference import InferenceEngine
from uplink.baseline_recorder import BaselineRecorder
from uplink.baseline_session import BaselineSessionController
from uplink.mqtt_client import MQTTClient
from uplink.ws_uploader import BaselineUploader

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
log = logging.getLogger(__name__)


def _start_watch_csi_ap() -> None:
    script = Path(__file__).parents[2] / "scripts" / "watch_csi_ap.sh"
    if not script.exists():
        return
    if os.geteuid() != 0:
        log.warning(
            "watch_csi_ap skipped: root required for nmcli control; run scripts/connect_csi_ap.sh with sudo or start gateway as root"
        )
        return
    subprocess.Popen(
        ["bash", str(script)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    log.info("watch_csi_ap started")


async def main():
    state = State()
    relay = RelayController(gpio_pin=23)
    relay.setup()
    node_tracker = NodeTracker()
    registry = NodeRegistry()
    role_controller = RoleController(registry, state)
    frame_rotation = FrameRotationController(state, registry, role_controller)
    pairing = PairingManager(registry, role_controller)
    discovery = NodeDiscovery(
        registry,
        on_pairing_signal=pairing.handle_signal,
        on_hello=pairing.handle_hello,
    )
    engine = InferenceEngine()
    ws_queue: asyncio.Queue = asyncio.Queue(maxsize=200)
    record_queue: asyncio.Queue = asyncio.Queue(maxsize=2000)

    if saved_hid := load_home_id():
        state.set_home_id(saved_hid)

    loop = asyncio.get_running_loop()

    async def on_mode_change(new_mode: str):
        relay.set_mode(new_mode)
        frame_rotation.reset()
        if new_mode == Mode.BASELINE_LEARNING:
            tx_node, candidates = _assign_roles(registry, role_controller)
            state.begin_baseline_cycle(
                [node.mac for node in candidates],
                tx_node.mac if tx_node else None,
            )
            _send_scan_start_sync(
                role_controller,
                tx_node,
                candidates,
                reason="baseline start sync",
            )
            asyncio.create_task(
                _run_baseline(
                    state, relay, role_controller, ws_queue, record_queue
                )
            )
        elif new_mode in (Mode.FIRE, Mode.RESCUE):
            tx_node, candidates = _assign_roles(registry, role_controller)
            _send_scan_start_sync(
                role_controller,
                tx_node,
                candidates,
                reason=f"{new_mode.lower()} start sync",
            )
        elif new_mode == Mode.IDLE:
            role_controller.stop_all()
            await ws_queue.put(None)
            await record_queue.put(None)

    mqtt = MQTTClient(
        state,
        node_tracker,
        loop,
        on_mode_change=on_mode_change,
        on_layout_update=lambda layout: pairing.configure(
            state.home_id, layout
        ),
    )
    mqtt.connect()
    discovery.start()

    _start_watch_csi_ap()
    log.info("booting - waiting for home-assignment")
    await state.wait_home_id()
    log.info("home_id: %s", state.home_id)
    pairing.configure(state.home_id, None)

    if cached := load_layout():
        mqtt.layout = cached
        pairing.configure(state.home_id, cached)
        log.info(
            "cached layout loaded (%d nodes)", len(cached.get("esp_nodes", []))
        )

    async def healthcheck_loop():
        while True:
            await asyncio.sleep(HEALTHCHECK_SECS)
            mqtt.publish_healthcheck()

    async def occupancy_loop():
        while True:
            await asyncio.sleep(OCCUPANCY_SECS)
            if state.is_scanning:
                alive_esp_nums = sorted(registry.alive_esp_nums())
                if not alive_esp_nums:
                    alive_nodes = [
                        {
                            "mac": node.mac,
                            "role": node.role.value,
                            "esp_num": node.esp_num,
                        }
                        for node in sorted(
                            registry.all_nodes(),
                            key=lambda node: (
                                node.esp_num is None,
                                node.esp_num or 0,
                                node.mac,
                            ),
                        )
                    ]
                    log.info(
                        "occupancy alive_node empty: registry_nodes=%s",
                        alive_nodes,
                    )
                result = engine.detect(mqtt.baseline, mqtt.layout)
                mqtt.publish_occupancy(
                    person_count=result["person_count"],
                    status=result["status"],
                    location_zone=result["location_zone"],
                    alive_node=registry.alive_esp_nums(),
                )

    async def tx_rotation_loop():
        if TX_ROTATION_TRIGGER == "frames":
            log.info(
                "TX rotation trigger: frames (threshold=%d)",
                TX_ROTATION_FRAME_THRESHOLD,
            )
            while True:
                await asyncio.sleep(3600)

        interval = TX_ROTATION_INTERVAL_S
        if interval <= 0:
            # burst 시간 + ESP 재부팅/AP 전환/wlan0 재연결 여유
            burst_s = (
                TDM_PACKET_COUNT * TDM_INTERVAL_MS + TDM_GUARD_TIME_MS
            ) / 1000
            interval = burst_s + TX_REBOOT_BUDGET_S
        log.info("TX rotation interval: %.2fs", interval)
        while True:
            await asyncio.sleep(interval)
            if state.rotates_tx:
                role_controller.rotate_tx()

    await start_csi_receiver(
        node_tracker,
        registry,
        engine,
        state,
        ws_queue,
        record_queue,
        on_resolved_frame=lambda tx_esp, rx_esp, frame: frame_rotation.observe_frame(
            tx_esp, rx_esp
        ),
    )
    log.info("gateway running - mode: IDLE")

    try:
        await asyncio.gather(
            healthcheck_loop(),
            occupancy_loop(),
            tx_rotation_loop(),
        )
    except asyncio.CancelledError:
        pass
    finally:
        relay.cleanup()
        discovery.stop()
        mqtt.disconnect()
        log.info("gateway stopped")


async def _run_baseline(
    state: State,
    relay: RelayController,
    role_controller: RoleController,
    ws_queue: asyncio.Queue,
    record_queue: asyncio.Queue,
):
    uploader = BaselineUploader(state)
    recorder = BaselineRecorder(state)
    controller = BaselineSessionController(state)

    uploader_task = asyncio.create_task(uploader.run(ws_queue))
    recorder_task = asyncio.create_task(recorder.run(record_queue))
    controller_task = asyncio.create_task(controller.run())

    try:
        await controller_task
    finally:
        await ws_queue.put(None)
        await record_queue.put(None)
        await asyncio.gather(
            uploader_task, recorder_task, return_exceptions=True
        )

    role_controller.stop_all()
    relay.set_mode(Mode.IDLE)
    state.transition("STOP_SCAN", "IDLE")
    log.info("baseline session complete - mode -> IDLE")


def _assign_roles(registry: NodeRegistry, role_controller: RoleController):
    nodes = sorted(
        registry.all_nodes(),
        key=lambda node: (node.esp_num is None, node.esp_num or 0, node.mac),
    )
    if not nodes:
        log.warning("role assignment skipped: no discovered nodes")
        return None, []

    candidates = [node for node in nodes if node.esp_num is not None] or nodes
    tx_node = next(
        (node for node in candidates if node.role == NodeRole.TX),
        candidates[0],
    )
    rx_macs = [node.mac for node in candidates if node.mac != tx_node.mac]
    if tx_node.role == NodeRole.TX and all(
        node.mac == tx_node.mac or node.role == NodeRole.RX
        for node in candidates
    ):
        log.info(
            "role assignment skipped: current TX/RX layout already matches"
        )
        return tx_node, candidates
    role_controller.switch_role(tx_node.mac, rx_macs)
    return tx_node, candidates


def _send_scan_start_sync(
    role_controller: RoleController,
    tx_node,
    candidates,
    reason: str,
) -> None:
    if not tx_node:
        return
    rx_macs = [node.mac for node in candidates if node.mac != tx_node.mac]
    role_controller.switch_role(tx_node.mac, rx_macs)
    log.info("%s: tx=%s rx=%s", reason, tx_node.mac, rx_macs)
