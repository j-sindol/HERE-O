import asyncio
import logging
import os
import subprocess
import sys
from pathlib import Path

# M2: ai/ 패키지를 in-process로 임포트 (monorepo 구조)
_AI_DIR = Path(__file__).resolve().parents[4] / "ai"
if str(_AI_DIR) not in sys.path:
    sys.path.insert(0, str(_AI_DIR))

try:
    from serve.breathing_engine import BreathingEngine as _BreathingEngine

    _BREATHING_AVAILABLE = True
except Exception as _be_exc:
    _BreathingEngine = None  # type: ignore[assignment,misc]
    _BREATHING_AVAILABLE = False

from core.config import (
    BASELINE_FIRST_FRAME_TIMEOUT_S,
    BASELINE_MIN_ALIVE_NODES,
    BASELINE_NODE_WAIT_TIMEOUT_S,
    COLLECTION_UI_ENABLED,
    FRAME_COMPLETE_ROTATE_COUNT,
    HEALTHCHECK_SECS,
    OCCUPANCY_SECS,
    ROLE_SWITCH_NODE_TIMEOUT_SECS,
    SWITCHING_MODE,
    TX_ROTATION_INTERVAL_S,
    TX_REBOOT_BUDGET_S,
    TDM_PACKET_COUNT,
    TDM_INTERVAL_MS,
    TDM_GUARD_TIME_MS,
    VERBOSE_RUNTIME_LOGS,
)
from core.relay import RelayController
from core.state import Mode, State
from core.store import load_home_id, load_layout
from app.collection_ui import CollectionEventLogger, CollectionUiServer
from nodes.node_discovery import NodeDiscovery
from nodes.pairing_manager import PairingManager
from nodes.node_registry import NodeRegistry, NodeRole
from nodes.node_tracker import NodeTracker
from nodes.role_controller import RoleController
from pipeline.csi_receiver import start_csi_receiver
from pipeline.frame_grouper import FrameGrouper
from pipeline.inference import InferenceEngine
from pipeline.raw_csi_recorder import RawCsiRecorder
from uplink.mqtt_client import MQTTClient
from uplink.ws_uploader import BaselineUploader

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
log = logging.getLogger(__name__)

_VERBOSE_LOGGERS = (
    "pipeline.csi_receiver",
    "nodes.node_discovery",
    "nodes.node_tracker",
    "pipeline.frame_grouper",
)


def _paired_alive_nodes_for_switching(registry: NodeRegistry):
    return [
        node
        for node in registry.alive_nodes(ROLE_SWITCH_NODE_TIMEOUT_SECS)
        if node.esp_num is not None
    ]


def _rotation_enabled(state: State) -> bool:
    return state.rotates_tx


def _normalize_mac(mac: str | None) -> str | None:
    if mac is None:
        return None
    normalized = mac.strip().upper()
    return normalized or None


def _start_ap() -> None:
    script = Path(__file__).parents[2] / "scripts" / "start_ap.sh"
    if not script.exists():
        return
    if os.geteuid() != 0:
        log.warning(
            "start_ap skipped: root required for nmcli; run scripts/start_ap.sh with sudo or start gateway as root"
        )
        return
    result = subprocess.run(
        ["bash", str(script)],
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        log.info("AP hotspot up:\n%s", result.stdout.strip())
    else:
        log.error("start_ap failed:\n%s", result.stderr.strip())


async def main():
    state = State()
    relay = RelayController(gpio_pin=23)
    relay.setup()
    node_tracker = NodeTracker()
    registry = NodeRegistry()
    role_controller = RoleController(registry, state)
    loop = asyncio.get_running_loop()

    def _start_active_scan_if_ready() -> None:
        if not state.is_scanning or not pairing.has_initial_tx:
            return
        role_controller.timesync()
        tx_node, _ = _assign_roles(registry, role_controller)
        _reset_frame_rotation(tx_node.mac if tx_node else None)
        log.info(
            "scan activation resumed after initial TX selection: mode=%s tx=%s",
            state.mode.value,
            tx_node.mac if tx_node else "none",
        )

    def on_initial_tx_selected(mac: str) -> None:
        relay.close_contact()
        log.info("initial TX finalized -> relay closed (tx=%s)", mac)
        loop.call_soon_threadsafe(_start_active_scan_if_ready)

    pairing = PairingManager(
        registry,
        role_controller,
        on_initial_tx_selected=on_initial_tx_selected,
    )
    frame_complete_count = 0
    frame_complete_tx_mac: str | None = None
    frame_rotate_scheduled = False

    def on_node_hello(mac: str, role: NodeRole) -> None:
        pairing.handle_hello(mac, role)
        role_controller.sync_time(reason="hello")

    discovery = NodeDiscovery(
        registry,
        on_pairing_signal=pairing.handle_signal,
        on_hello=on_node_hello,
        on_provision_request=pairing.handle_provision_request,
        on_ready=role_controller.observe_ready,
    )
    engine = InferenceEngine()
    ws_queue: asyncio.Queue = asyncio.Queue(maxsize=200)
    raw_queue: asyncio.Queue = asyncio.Queue()
    raw_recorder = RawCsiRecorder(state, registry)
    collection_ui_task: asyncio.Task | None = None

    breathing_engine = None
    breathing_queue: asyncio.Queue | None = None
    if _BREATHING_AVAILABLE:
        try:
            breathing_engine = _BreathingEngine()
            breathing_queue = asyncio.Queue(maxsize=10)
            log.info("BreathingEngine loaded")
        except Exception as exc:
            log.warning(
                "BreathingEngine init failed — breathing detection disabled: %s",
                exc,
            )
    else:
        log.info("BreathingEngine unavailable — breathing detection disabled")

    if saved_hid := load_home_id():
        state.set_home_id(saved_hid)

    def _reset_frame_rotation(tx_mac: str | None = None) -> None:
        nonlocal frame_complete_count, frame_complete_tx_mac, frame_rotate_scheduled
        frame_complete_count = 0
        frame_complete_tx_mac = _normalize_mac(tx_mac)
        frame_rotate_scheduled = False

    def _run_frame_rotate() -> None:
        nonlocal frame_rotate_scheduled
        frame_rotate_scheduled = False
        if _rotation_enabled(state) and pairing.has_initial_tx:
            role_controller.rotate_tx()

    def on_frame_complete(frame_set) -> None:
        nonlocal frame_complete_count, frame_complete_tx_mac, frame_rotate_scheduled
        if SWITCHING_MODE != "frame" or not _rotation_enabled(state):
            return
        if frame_rotate_scheduled or role_controller.is_switch_in_progress():
            return

        tx_mac = frame_set.tx_mac.strip().upper()
        if frame_complete_tx_mac != tx_mac:
            frame_complete_tx_mac = tx_mac
            frame_complete_count = 0

        frame_complete_count += 1
        log.info(
            "frame rotate progress: tx=%s complete_count=%d threshold=%d",
            tx_mac,
            frame_complete_count,
            FRAME_COMPLETE_ROTATE_COUNT,
        )
        if frame_complete_count < FRAME_COMPLETE_ROTATE_COUNT:
            return

        frame_complete_count = 0
        frame_rotate_scheduled = True
        loop.call_soon(_run_frame_rotate)

    frame_grouper = FrameGrouper(
        registry,
        node_tracker,
        ready_rx_provider=role_controller.ready_rx_macs,
        on_complete=on_frame_complete,
    )

    def on_verbose_logging_change(enabled: bool) -> None:
        level = logging.DEBUG if enabled else logging.INFO
        for logger_name in _VERBOSE_LOGGERS:
            logging.getLogger(logger_name).setLevel(level)
        log.warning(
            "verbose runtime logging %s", "enabled" if enabled else "disabled"
        )

    baseline_task: asyncio.Task | None = None

    async def on_mode_change(new_mode: str):
        nonlocal baseline_task
        relay.set_mode(new_mode)
        role_controller.sync_time(force=True, reason=f"mode:{new_mode}")
        role_controller.set_scan_active(state.is_scanning)
        if new_mode == Mode.BASELINE_LEARNING:
            if not pairing.has_initial_tx:
                log.warning("baseline start ignored: initial TX not selected yet")
                _reset_frame_rotation()
                role_controller.stop_all()
                return
            if baseline_task is not None and not baseline_task.done():
                baseline_task.cancel()
            baseline_task = asyncio.create_task(
                _prepare_and_run_baseline(
                    state,
                    registry,
                    role_controller,
                    ws_queue,
                    on_mode_change,
                    _reset_frame_rotation,
                )
            )
        elif new_mode in (Mode.FIRE, Mode.RESCUE):
            if not pairing.has_initial_tx:
                log.warning("%s start ignored: initial TX not selected yet", new_mode)
                _reset_frame_rotation()
                role_controller.stop_all()
                return
            tx_node, _ = _assign_roles(registry, role_controller)
            _reset_frame_rotation(tx_node.mac if tx_node else None)
        elif new_mode == Mode.IDLE:
            if baseline_task is not None and not baseline_task.done():
                baseline_task.cancel()
            _reset_frame_rotation()
            role_controller.stop_all()
            await ws_queue.put(None)

    async def on_esp_on():
        relay.open_contact()

    mqtt = MQTTClient(
        state,
        node_tracker,
        loop,
        on_mode_change=on_mode_change,
        on_home_assignment=lambda hid: pairing.configure(hid, mqtt.layout),
        on_layout_update=lambda layout: pairing.configure(
            state.home_id, layout
        ),
        on_esp_on=on_esp_on,
    )
    mqtt.connect()
    discovery.start()
    on_verbose_logging_change(VERBOSE_RUNTIME_LOGS)
    role_controller.set_scan_active(False)

    _start_ap()
    role_controller.sync_time(force=True, reason="boot")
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

    async def boot_role_resync_loop():
        resynced = False
        stable_rounds = 0
        while not resynced:
            await asyncio.sleep(1.0)
            if not pairing.has_initial_tx:
                stable_rounds = 0
                continue
            paired_alive_nodes = _paired_alive_nodes_for_switching(registry)
            if len(paired_alive_nodes) < 2:
                stable_rounds = 0
                continue

            stable_rounds += 1
            if stable_rounds < 2:
                continue

            tx_node, candidates = _assign_roles(registry, role_controller)
            if tx_node is None:
                stable_rounds = 0
                continue

            _reset_frame_rotation(tx_node.mac)

            log.info(
                "boot role resync applied: tx=%s alive_nodes=%s",
                tx_node.mac,
                [node.mac for node in candidates],
            )
            resynced = True

    async def breathing_publish_loop():
        if breathing_queue is None:
            return
        while True:
            result = await breathing_queue.get()
            if state.is_scanning:
                mqtt.publish_breathing(result)
                log.info(
                    "M2 breathing: detected=%s bpm=%s conf=%.3f latency=%.1fms",
                    result.breathing_detected,
                    result.estimated_bpm,
                    result.confidence,
                    result.inference_latency_ms,
                )

    async def role_maintenance_loop():
        while True:
            await asyncio.sleep(1.0)
            if not (state.is_scanning or state.mode == Mode.BASELINE_LEARNING):
                continue
            if not pairing.has_initial_tx:
                continue
            if state.mode == Mode.BASELINE_LEARNING and not state.baseline_current_tx_mac:
                continue

            paired_alive_nodes = _paired_alive_nodes_for_switching(registry)
            alive_macs = {
                node.mac.strip().upper() for node in paired_alive_nodes
            }
            role_controller.reconcile_alive_nodes(alive_macs)

            if len(paired_alive_nodes) < 2:
                continue

            if role_controller.is_switch_in_progress():
                continue

            current_tx = registry.get_tx()
            if current_tx and current_tx.mac.strip().upper() in alive_macs:
                continue

            previous_tx = current_tx.mac if current_tx else "none"
            tx_node, candidates = _assign_roles(registry, role_controller)
            if tx_node is None:
                continue

            _reset_frame_rotation(tx_node.mac)
            log.warning(
                "role maintenance reassigned TX: previous_tx=%s new_tx=%s alive_nodes=%s",
                previous_tx,
                tx_node.mac,
                [node.mac for node in candidates],
            )

    async def occupancy_loop():
        while True:
            await asyncio.sleep(OCCUPANCY_SECS)
            if state.is_scanning:
                result = engine.detect(mqtt.baseline, mqtt.layout)
                alive_nodes = registry.alive_esp_nums()
                active_csi_nodes = node_tracker.alive_nodes()
                log.info(
                    "occupancy snapshot: alive_node=%s active_csi_node=%s status=%s person_count=%d",
                    alive_nodes,
                    active_csi_nodes,
                    result["status"],
                    result["person_count"],
                )
                mqtt.publish_occupancy(
                    person_count=result["person_count"],
                    status=result["status"],
                    location_zone=result["location_zone"],
                    alive_node=alive_nodes,
                )

    async def tx_rotation_loop():
        if SWITCHING_MODE == "frame":
            log.info(
                "TX rotation mode: frame complete (threshold=%d)",
                FRAME_COMPLETE_ROTATE_COUNT,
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
        log.info("TX rotation mode: time interval=%.2fs", interval)
        while True:
            await asyncio.sleep(interval)
            if _rotation_enabled(state) and pairing.has_initial_tx:
                if state.mode == Mode.BASELINE_LEARNING and not state.baseline_current_tx_mac:
                    continue
                role_controller.rotate_tx()

    await start_csi_receiver(
        node_tracker,
        registry,
        engine,
        state,
        ws_queue,
        raw_queue,
        frame_grouper,
        breathing_engine=breathing_engine,
        breathing_queue=breathing_queue,
    )
    raw_recorder_task = asyncio.create_task(raw_recorder.run(raw_queue))
    if COLLECTION_UI_ENABLED:
        event_logger = CollectionEventLogger(state, registry, node_tracker)
        collection_ui_task = asyncio.create_task(_run_collection_ui(event_logger))
    log.info("gateway running - mode: IDLE")

    try:
        await asyncio.gather(
            boot_role_resync_loop(),
            healthcheck_loop(),
            occupancy_loop(),
            role_maintenance_loop(),
            tx_rotation_loop(),
            breathing_publish_loop(),
        )
    except asyncio.CancelledError:
        pass
    finally:
        if collection_ui_task is not None:
            collection_ui_task.cancel()
        await raw_queue.put(None)
        await raw_recorder_task
        if collection_ui_task is not None:
            try:
                await collection_ui_task
            except asyncio.CancelledError:
                pass
        relay.cleanup()
        discovery.stop()
        mqtt.disconnect()
        log.info("gateway stopped")


def _drain_queue(q: asyncio.Queue) -> None:
    while not q.empty():
        try:
            q.get_nowait()
        except asyncio.QueueEmpty:
            break


async def _run_baseline(
    state: State,
    registry: NodeRegistry,
    ws_queue: asyncio.Queue,
    on_mode_change,
):
    uploader = BaselineUploader(state, registry)
    try:
        await uploader.run(ws_queue)
    except asyncio.CancelledError:
        log.info("baseline session cancelled")
        raise

    if state.mode != Mode.BASELINE_LEARNING:
        log.info(
            "baseline session finished without IDLE transition: current_mode=%s",
            state.mode.value,
        )
        return

    state.transition("STOP_SCAN", "IDLE")
    await on_mode_change(Mode.IDLE)
    log.info("baseline session complete - mode -> IDLE")


async def _prepare_and_run_baseline(
    state: State,
    registry: NodeRegistry,
    role_controller: RoleController,
    ws_queue: asyncio.Queue,
    on_mode_change,
    reset_frame_rotation,
):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + BASELINE_NODE_WAIT_TIMEOUT_S
    last_log_at = 0.0

    while True:
        if state.mode != Mode.BASELINE_LEARNING:
            return

        paired_alive_nodes = _paired_alive_nodes_for_switching(registry)
        alive_count = len(paired_alive_nodes)
        if alive_count >= BASELINE_MIN_ALIVE_NODES:
            break

        now = loop.time()
        if now >= deadline:
            log.warning(
                "baseline start aborted: alive paired nodes %d/%d not ready within %.1fs",
                alive_count,
                BASELINE_MIN_ALIVE_NODES,
                BASELINE_NODE_WAIT_TIMEOUT_S,
            )
            state.transition("STOP_SCAN", "IDLE")
            await on_mode_change(Mode.IDLE)
            return

        if now - last_log_at >= 5.0:
            timeout_left = max(0.0, deadline - now)
            log.info(
                "baseline waiting for ESP HELLO: alive=%d required=%d timeout_left=%.1fs",
                alive_count,
                BASELINE_MIN_ALIVE_NODES,
                timeout_left,
            )
            log.info(
                "baseline live snapshot: alive_node=%s active_csi_node=[]",
                sorted(
                    node.esp_num
                    for node in paired_alive_nodes
                    if node.esp_num is not None
                ),
            )
            last_log_at = now

        await asyncio.sleep(0.5)

    alive_macs = {node.mac.strip().upper() for node in paired_alive_nodes}
    role_controller.reconcile_alive_nodes(alive_macs)
    _drain_queue(ws_queue)
    tx_node, candidates = _assign_roles(registry, role_controller)
    if tx_node is None:
        log.warning("baseline start aborted: no TX candidate after node wait")
        state.transition("STOP_SCAN", "IDLE")
        await on_mode_change(Mode.IDLE)
        return

    state.begin_baseline_cycle(
        [node.mac for node in candidates],
        tx_node.mac,
    )
    reset_frame_rotation(tx_node.mac)
    log.info(
        "baseline node gate passed: alive=%d required=%d first_frame_timeout_s=%.1f tx=%s",
        len(candidates),
        BASELINE_MIN_ALIVE_NODES,
        BASELINE_FIRST_FRAME_TIMEOUT_S,
        tx_node.mac,
    )
    role_controller.sync_time(force=True, reason="baseline-ready")
    await _run_baseline(state, registry, ws_queue, on_mode_change)


def _assign_roles(registry: NodeRegistry, role_controller: RoleController):
    alive_nodes = _paired_alive_nodes_for_switching(registry)
    nodes = sorted(
        alive_nodes,
        key=lambda node: (node.esp_num is None, node.esp_num or 0, node.mac),
    )
    if not nodes:
        log.warning("role assignment skipped: no alive paired nodes")
        return None, []

    candidates = nodes
    current_tx = registry.get_tx()
    normalized_current_tx = _normalize_mac(current_tx.mac) if current_tx else None
    tx_node = None
    if normalized_current_tx is not None:
        tx_node = next(
            (node for node in candidates if _normalize_mac(node.mac) == normalized_current_tx),
            None,
        )

    if tx_node is None:
        tx_node = candidates[0]

    rx_macs = [node.mac for node in nodes if _normalize_mac(node.mac) != _normalize_mac(tx_node.mac)]
    role_controller.switch_role(tx_node.mac, rx_macs)
    return tx_node, nodes


async def _run_collection_ui(event_logger: CollectionEventLogger) -> None:
    try:
        await CollectionUiServer(event_logger).run()
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        log.error("collection UI stopped: %s", exc, exc_info=True)
