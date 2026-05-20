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
    BASELINE_MIN_ALIVE_NODES,
    BASELINE_NODE_WAIT_POLL_S,
    BASELINE_NODE_WAIT_TIMEOUT_S,
    BASELINE_READY_STABLE_S,
    COLLECTION_UI_ENABLED,
    FRAME_COMPLETE_ROTATE_COUNT,
    HEALTHCHECK_SECS,
    MODEL_INFERENCE_DIR,
    OCCUPANCY_SECS,
    ROLE_SWITCH_NODE_TIMEOUT_SECS,
    SWITCHING_MODE,
    TX_ROTATION_INTERVAL_S,
    TX_REBOOT_BUDGET_S,
    TDM_PACKET_COUNT,
    TDM_INTERVAL_MS,
    TDM_GUARD_TIME_MS,
    RAW_CSI_COLLECTIONS_DIR,
    RAW_CSI_ROOM_ID,
    VERBOSE_RUNTIME_LOGS,
)
from core.relay import RelayController
from core.state import Mode, State
from core.store import load_home_id, load_layout
from app.collection_artifacts import build_collection_artifacts
from app.collection_ui import CollectionEventLogger, CollectionUiServer
from nodes.node_discovery import NodeDiscovery
from nodes.pairing_manager import PairingManager
from nodes.node_registry import NodeRegistry, NodeRole
from nodes.node_tracker import NodeTracker
from nodes.role_controller import RoleController
from pipeline.csi_receiver import start_csi_receiver
from pipeline.frame_grouper import FrameGrouper
from pipeline.fastmode_inference import FastModeInferenceEngine
from pipeline.inference import InferenceEngine
from pipeline.occupancy_stabilizer import OccupancyStabilizer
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


def _baseline_required_alive_count(registry: NodeRegistry) -> int:
    paired_count = sum(1 for node in registry.all_nodes() if node.esp_num is not None)
    if paired_count <= 0:
        return max(2, BASELINE_MIN_ALIVE_NODES)
    return min(paired_count, max(2, BASELINE_MIN_ALIVE_NODES))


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

    def on_node_hello(mac: str, role: NodeRole) -> None:
        pairing.handle_hello(mac, role)
        role_controller.sync_time(reason="hello")

    pairing = PairingManager(
        registry,
        role_controller,
        on_initial_tx_selected=on_initial_tx_selected,
    )
    frame_complete_count = 0
    frame_complete_tx_mac: str | None = None
    frame_rotate_scheduled = False
    discovery = NodeDiscovery(
        registry,
        on_pairing_signal=pairing.handle_signal,
        on_hello=on_node_hello,
        on_provision_request=pairing.handle_provision_request,
        on_ready=role_controller.observe_ready,
    )
    engine = InferenceEngine()
    occupancy_stabilizer = OccupancyStabilizer(sample_interval_s=OCCUPANCY_SECS)
    fastmode_inference = FastModeInferenceEngine(MODEL_INFERENCE_DIR)
    latest_live_inference = occupancy_stabilizer.snapshot(
        mode=state.mode.value,
        phase="idle",
    )
    ws_queue: asyncio.Queue = asyncio.Queue(maxsize=200)
    raw_queue: asyncio.Queue = asyncio.Queue()
    raw_recorder = RawCsiRecorder(state, registry)
    collection_ui_task: asyncio.Task | None = None
    baseline_capture_active = False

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
        frame_complete_tx_mac = tx_mac.strip().upper() if tx_mac else None
        frame_rotate_scheduled = False

    def _set_baseline_capture_active(active: bool) -> None:
        nonlocal baseline_capture_active
        baseline_capture_active = active

    def _runtime_rotation_enabled() -> bool:
        if state.mode == Mode.BASELINE_LEARNING:
            return baseline_capture_active or state.is_scanning
        return state.rotates_tx

    def _run_frame_rotate() -> None:
        nonlocal frame_rotate_scheduled
        frame_rotate_scheduled = False
        if _runtime_rotation_enabled() and pairing.has_initial_tx:
            role_controller.rotate_tx()

    def on_frame_complete(frame_set) -> None:
        nonlocal frame_complete_count, frame_complete_tx_mac, frame_rotate_scheduled
        if SWITCHING_MODE != "frame" or not _runtime_rotation_enabled():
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
        nonlocal baseline_task, latest_live_inference
        mode_value = new_mode.value if isinstance(new_mode, Mode) else str(new_mode)
        relay.set_mode(new_mode)
        role_controller.sync_time(force=True, reason=f"mode:{new_mode}")
        engine.reset()
        occupancy_stabilizer.reset()
        latest_live_inference = occupancy_stabilizer.snapshot(
            mode=mode_value,
            phase=(
                "fastmode_warmup"
                if new_mode in (Mode.FIRE, Mode.RESCUE)
                else ("idle" if new_mode == Mode.IDLE else "not_fire_rescue")
            ),
            alive_node=registry.alive_esp_nums(),
            active_csi_node=node_tracker.alive_nodes(),
        )
        if new_mode == Mode.BASELINE_LEARNING:
            _set_baseline_capture_active(False)
            role_controller.set_scan_active(False)
            if not pairing.has_initial_tx:
                log.warning("baseline start ignored: initial TX not selected yet")
                _reset_frame_rotation()
                role_controller.stop_all()
                return
            _drain_queue(ws_queue)
            _reset_frame_rotation()
            if baseline_task is not None and not baseline_task.done():
                baseline_task.cancel()
            baseline_task = asyncio.create_task(
                _run_baseline(
                    state,
                    registry,
                    role_controller,
                    ws_queue,
                    on_mode_change,
                    _set_baseline_capture_active,
                )
            )
        elif new_mode in (Mode.FIRE, Mode.RESCUE):
            role_controller.set_scan_active(state.is_scanning)
            if not pairing.has_initial_tx:
                log.warning("%s start ignored: initial TX not selected yet", new_mode)
                _reset_frame_rotation()
                role_controller.stop_all()
                return
            tx_node, _ = _assign_roles(registry, role_controller)
            _reset_frame_rotation(tx_node.mac if tx_node else None)
        elif new_mode == Mode.IDLE:
            _set_baseline_capture_active(False)
            role_controller.set_scan_active(False)
            _reset_frame_rotation()
            role_controller.stop_all()
            _drain_queue(ws_queue)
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
            required = _baseline_required_alive_count(registry)
            if len(paired_alive_nodes) < required:
                stable_rounds = 0
                continue

            stable_rounds += 1
            if stable_rounds < 2:
                continue

            initial_tx_mac = pairing.selected_initial_tx_mac
            if not initial_tx_mac:
                stable_rounds = 0
                continue

            initial_tx_mac = initial_tx_mac.strip().upper()
            candidates = sorted(
                paired_alive_nodes,
                key=lambda node: (node.esp_num is None, node.esp_num or 0, node.mac),
            )
            if not any(node.mac.strip().upper() == initial_tx_mac for node in candidates):
                stable_rounds = 0
                continue

            if not role_controller.apply_single_tx(initial_tx_mac, candidates, persistent=False):
                stable_rounds = 0
                continue

            _reset_frame_rotation(initial_tx_mac)

            log.info(
                "boot role resync applied: tx=%s alive_nodes=%s required=%d",
                initial_tx_mac,
                [node.mac for node in candidates],
                required,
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
                    "\033[92mM2 breathing: detected=%s bpm=%s conf=%.3f latency=%.1fms\033[0m",
                    result.breathing_detected,
                    result.estimated_bpm,
                    result.confidence,
                    result.inference_latency_ms,
                )

    async def role_maintenance_loop():
        while True:
            await asyncio.sleep(1.0)
            if not (
                state.is_scanning
                or (state.mode == Mode.BASELINE_LEARNING and baseline_capture_active)
            ):
                continue
            if not pairing.has_initial_tx:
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
            current_tx_mac = current_tx.mac.strip().upper() if current_tx else None
            intended_tx_mac = role_controller.current_tx_mac()
            if intended_tx_mac and intended_tx_mac in alive_macs:
                if current_tx_mac == intended_tx_mac:
                    continue

                if current_tx_mac and current_tx_mac != intended_tx_mac:
                    role_controller.set_role(
                        current_tx_mac,
                        NodeRole.RX,
                        persistent=False,
                        target_ip=getattr(current_tx, "ip", None),
                    )

                if role_controller.apply_single_tx(
                    intended_tx_mac,
                    paired_alive_nodes,
                    persistent=False,
                ):
                    _reset_frame_rotation(intended_tx_mac)
                    log.warning(
                        "role maintenance reasserted intended TX: registry_tx=%s intended_tx=%s alive_nodes=%s",
                        current_tx_mac or "none",
                        intended_tx_mac,
                        [node.mac for node in paired_alive_nodes],
                    )
                continue

            if current_tx_mac and current_tx_mac in alive_macs:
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
        nonlocal latest_live_inference
        while True:
            await asyncio.sleep(OCCUPANCY_SECS)
            if state.mode in (Mode.FIRE, Mode.RESCUE):
                rule_result = engine.detect(mqtt.baseline, mqtt.layout)
                raw_result = rule_result
                if fastmode_inference.available:
                    fast_result = fastmode_inference.predict(engine, mqtt.baseline, mqtt.layout)
                    if fast_result.get("status") != "UNKNOWN":
                        raw_result = fast_result
                    else:
                        rule_result["source"] = "baseline_rule_fallback"
                        rule_result["fastmode_reason"] = fast_result.get("reason")
                alive_nodes = registry.alive_esp_nums()
                active_csi_nodes = node_tracker.alive_nodes()
                latest_live_inference = occupancy_stabilizer.update(
                    raw_result,
                    mode=state.mode.value,
                    alive_node=alive_nodes,
                    active_csi_node=active_csi_nodes,
                )
                result = latest_live_inference["stabilized"]
                log.info(
                    "occupancy live: alive_node=%s active_csi_node=%s source=%s raw=%s/%d prob=%s stable=%s/%d votes=%d/%d phase=%s",
                    alive_nodes,
                    active_csi_nodes,
                    raw_result.get("source") or "baseline_rule",
                    raw_result["status"],
                    raw_result["person_count"],
                    raw_result.get("occupied_probability"),
                    result["status"],
                    result["person_count"],
                    latest_live_inference["occupied_votes"],
                    latest_live_inference["history_count"],
                    latest_live_inference["phase"],
                )
                mqtt.publish_occupancy(
                    person_count=result["person_count"],
                    status=result["status"],
                    location_zone=result["location_zone"],
                    alive_node=alive_nodes,
                )
            elif state.mode == Mode.BASELINE_LEARNING:
                occupancy_stabilizer.reset()
                alive_nodes = registry.alive_esp_nums()
                active_csi_nodes = node_tracker.alive_nodes()
                latest_live_inference = occupancy_stabilizer.snapshot(
                    mode=state.mode.value,
                    phase="baseline_learning",
                    alive_node=alive_nodes,
                    active_csi_node=active_csi_nodes,
                )
                log.info(
                    "baseline live snapshot: alive_node=%s active_csi_node=%s",
                    alive_nodes,
                    active_csi_nodes,
                )
                mqtt.publish_occupancy(
                    person_count=0,
                    status=Mode.BASELINE_LEARNING.value,
                    location_zone=[],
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
            if _runtime_rotation_enabled() and pairing.has_initial_tx:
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
        on_csi_rx=role_controller.observe_csi,
    )
    raw_recorder_task = asyncio.create_task(raw_recorder.run(raw_queue))
    if COLLECTION_UI_ENABLED:
        event_logger = CollectionEventLogger(
            state,
            registry,
            node_tracker,
            role_controller=role_controller,
        )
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
        _drain_queue(ws_queue)
        await ws_queue.put(None)
        if baseline_task is not None and not baseline_task.done():
            try:
                await asyncio.wait_for(baseline_task, timeout=45.0)
            except asyncio.TimeoutError:
                log.warning("baseline task did not stop before shutdown; cancelling")
                baseline_task.cancel()
                try:
                    await baseline_task
                except asyncio.CancelledError:
                    pass
            except asyncio.CancelledError:
                pass
        if collection_ui_task is not None:
            collection_ui_task.cancel()
        await raw_queue.put(None)
        await raw_recorder_task
        _postprocess_latest_collection(state)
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
    role_controller: RoleController,
    ws_queue: asyncio.Queue,
    on_mode_change,
    set_baseline_capture_active,
):
    required = _baseline_required_alive_count(registry)
    alive_nodes = await _wait_for_baseline_alive_nodes(registry, required)
    if len(alive_nodes) < required:
        log.warning(
            "baseline start aborted: alive paired nodes %d/%d not ready within %.1fs",
            len(alive_nodes),
            required,
            BASELINE_NODE_WAIT_TIMEOUT_S,
        )
        set_baseline_capture_active(False)
        state.transition("STOP_SCAN", "IDLE")
        await on_mode_change(Mode.IDLE)
        return

    role_controller.sync_time(force=True, reason="baseline-ready")
    _drain_queue(ws_queue)
    tx_node, candidates = _assign_roles(registry, role_controller)
    if tx_node is None:
        log.warning("baseline start aborted: role assignment failed after wait")
        set_baseline_capture_active(False)
        state.transition("STOP_SCAN", "IDLE")
        await on_mode_change(Mode.IDLE)
        return

    state.begin_baseline_cycle(
        [node.mac for node in candidates],
        tx_node.mac,
    )
    log.info(
        "baseline capture prepared: tx=%s alive_nodes=%s required=%d",
        tx_node.mac,
        [node.mac for node in candidates],
        required,
    )
    set_baseline_capture_active(True)
    role_controller.set_scan_active(True)
    uploader = BaselineUploader(state, registry)
    await uploader.run(ws_queue)
    set_baseline_capture_active(False)
    state.transition("STOP_SCAN", "IDLE")
    await on_mode_change(Mode.IDLE)
    await asyncio.sleep(0.2)
    _postprocess_latest_collection(state)
    log.info("baseline session complete - mode -> IDLE")


async def _wait_for_baseline_alive_nodes(
    registry: NodeRegistry,
    required: int,
) -> list:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + BASELINE_NODE_WAIT_TIMEOUT_S
    next_log_at = 0.0
    last_nodes: list = []
    stable_since: float | None = None
    stable_macs: tuple[str, ...] = ()

    while True:
        nodes = _paired_alive_nodes_for_switching(registry)
        last_nodes = nodes
        now = loop.time()
        if len(nodes) >= required:
            current_macs = tuple(sorted(node.mac for node in nodes))
            if BASELINE_READY_STABLE_S <= 0:
                return nodes
            if stable_since is None or current_macs != stable_macs:
                stable_since = now
                stable_macs = current_macs
                log.info(
                    "baseline ESP readiness candidate: alive=%d/%d stable_for=0.0s required_stable=%.1fs",
                    len(nodes),
                    required,
                    BASELINE_READY_STABLE_S,
                )
            elif now - stable_since >= BASELINE_READY_STABLE_S:
                log.info(
                    "baseline ESP readiness stable: alive=%d/%d stable_for=%.1fs",
                    len(nodes),
                    required,
                    now - stable_since,
                )
                return nodes
        else:
            stable_since = None
            stable_macs = ()

        if now >= deadline:
            return last_nodes

        if now >= next_log_at:
            log.info(
                "baseline waiting for ESP HELLO: alive=%d required=%d timeout_left=%.1fs",
                len(nodes),
                required,
                max(0.0, deadline - now),
            )
            next_log_at = now + 5.0

        await asyncio.sleep(BASELINE_NODE_WAIT_POLL_S)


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
    tx_node = next(
        (node for node in candidates if node.role == NodeRole.TX),
        candidates[0],
    )
    role_controller.apply_single_tx(tx_node.mac, candidates, persistent=False)
    return tx_node, candidates


async def _run_collection_ui(event_logger: CollectionEventLogger) -> None:
    try:
        await CollectionUiServer(event_logger).run()
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        log.error("collection UI stopped: %s", exc, exc_info=True)


def _postprocess_latest_collection(state: State) -> None:
    if not state.home_id:
        return
    room_id = RAW_CSI_ROOM_ID or state.home_id
    service_dir = RAW_CSI_COLLECTIONS_DIR / "service_raw" / room_id
    if not service_dir.exists():
        return

    day_dirs = [path for path in service_dir.iterdir() if path.is_dir()]
    if not day_dirs:
        return

    day_dir = max(day_dirs, key=lambda path: path.stat().st_mtime)
    try:
        artifacts = build_collection_artifacts(day_dir)
    except Exception as exc:
        log.error("collection postprocess failed: day_dir=%s error=%s", day_dir, exc, exc_info=True)
        return

    summary = artifacts.get("match_summary") or {}
    log.info(
        "collection postprocess complete: day_dir=%s events=%s labeled=%s raw_frames=%s within_window=%s/%s",
        day_dir,
        summary.get("event_count"),
        summary.get("labeled_event_count"),
        summary.get("raw_frame_count"),
        summary.get("within_window_count"),
        summary.get("labeled_event_count"),
    )
