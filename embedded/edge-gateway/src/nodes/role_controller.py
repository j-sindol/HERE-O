import json
import logging
import socket
import subprocess
import threading
import time

from core.config import (
    CONTROL_PORT,
    CTRL_BROADCAST,
    DEVICE_SERIAL,
    ROLE_SWITCH_NODE_TIMEOUT_SECS,
    TDM_GUARD_TIME_MS,
    TDM_INTERVAL_MS,
    TDM_PACKET_COUNT,
    TX_DEMOTE_CONFIRM_TIMEOUT_S,
    TX_DEMOTE_POLL_INTERVAL_S,
    TX_REBOOT_BUDGET_S,
)
from core.state import State
from nodes.node_registry import NodeRegistry, NodeRole

logger = logging.getLogger(__name__)
SET_ROLE_RETRY_COUNT = 3
SET_ROLE_RETRY_DELAY_SECS = 0.15
TIME_SYNC_MIN_INTERVAL_SECS = 3.0
PENDING_RECOVERY_MAX_ATTEMPTS = 1


def _ctrl_broadcast() -> str:
    try:
        out = subprocess.check_output(
            ["ip", "-4", "addr", "show", "wlan0"],
            text=True, stderr=subprocess.DEVNULL,
        )
        for line in out.splitlines():
            parts = line.split()
            if "inet" in parts and "brd" in parts:
                return parts[parts.index("brd") + 1]
    except Exception:
        pass
    return CTRL_BROADCAST


def _targets(target_ips: list[str] | None) -> list[tuple[str, int]]:
    ips = [ip.strip() for ip in target_ips or [] if ip and ip.strip()]
    return [(ip, CONTROL_PORT) for ip in ips] if ips else [(_ctrl_broadcast(), CONTROL_PORT)]


class RoleController:
    """Broadcast SWITCH_ROLE and STOP commands to ESP nodes."""

    def __init__(self, registry: NodeRegistry, state: State) -> None:
        self._registry = registry
        self._state = state
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        self._lock = threading.Lock()
        self._pending_tx_mac: str | None = None
        self._pending_deadline: float = 0.0
        self._pending_tx_observed = False
        self._pending_expected_rx: set[str] = set()
        self._pending_ready_rx: set[str] = set()
        self._pending_recovery_attempts = 0
        self._current_tx_mac: str | None = None
        self._ready_rx_by_tx: dict[str, set[str]] = {}
        self._last_rx_seen_at: dict[str, float] = {}
        self._last_time_sync_sent = 0.0

    def sync_time(
        self,
        *,
        force: bool = False,
        reason: str = "manual",
        target_ips: list[str] | None = None,
    ) -> bool:
        now = time.monotonic()
        if not force and now - self._last_time_sync_sent < TIME_SYNC_MIN_INTERVAL_SECS:
            return False

        server_time_ms = int(time.time() * 1000)
        payload = json.dumps(
            {
                "cmd": "TIMESYNC",
                "server_time_ms": server_time_ms,
                "device_serial": DEVICE_SERIAL,
            }
        ).encode()
        try:
            for target in _targets(target_ips):
                self._sock.sendto(payload, target)
            self._last_time_sync_sent = now
            logger.info(
                "TIMESYNC sent: reason=%s server_time_ms=%d targets=%s",
                reason,
                server_time_ms,
                target_ips or ["broadcast"],
            )
            return True
        except OSError as exc:
            logger.error("TIMESYNC failed: %s", exc)
            return False

    def switch_role(
        self,
        tx_mac: str,
        rx_macs: list[str],
        packet_count: int = TDM_PACKET_COUNT,
        interval_ms: int = TDM_INTERVAL_MS,
        guard_time_ms: int = TDM_GUARD_TIME_MS,
    ) -> None:
        tx_mac = tx_mac.strip().upper()
        rx_macs = [mac.strip().upper() for mac in rx_macs]
        payload = json.dumps(
            {
                "cmd": "SWITCH_ROLE",
                "current_tx_mac": tx_mac,
                "current_rx_macs": rx_macs,
                "packet_count": packet_count,
                "interval_ms": interval_ms,
                "guard_time_ms": guard_time_ms,
                "server_time_ms": int(time.time() * 1000),
                "scan_active": self._state.is_scanning,
                "device_serial": DEVICE_SERIAL,
            }
        ).encode()
        try:
            self._sock.sendto(payload, (_ctrl_broadcast(), CONTROL_PORT))
            logger.info(
                "SWITCH_ROLE: tx=%s rx=%s pkts=%d ivl=%dms guard=%dms",
                tx_mac,
                rx_macs,
                packet_count,
                interval_ms,
                guard_time_ms,
            )
            with self._lock:
                self._pending_tx_mac = tx_mac
                self._pending_deadline = time.monotonic() + TX_REBOOT_BUDGET_S
                self._pending_tx_observed = False
                self._pending_expected_rx = set(rx_macs)
                self._pending_ready_rx = set()
                self._pending_recovery_attempts = 0
                self._current_tx_mac = tx_mac
                self._ready_rx_by_tx[tx_mac] = set()
        except OSError as exc:
            logger.error("SWITCH_ROLE broadcast failed: %s", exc)

    def stop_all(self, target_ips: list[str] | None = None) -> None:
        payload = json.dumps({"cmd": "STOP", "device_serial": DEVICE_SERIAL}).encode()
        try:
            for target in _targets(target_ips):
                self._sock.sendto(payload, target)
            logger.info("STOP sent targets=%s", target_ips or ["broadcast"])
        except OSError as exc:
            logger.error("STOP failed: %s", exc)

    def set_scan_active(self, active: bool, target_ips: list[str] | None = None) -> None:
        payload = json.dumps(
            {
                "cmd": "SET_SCAN_ACTIVE",
                "active": active,
                "device_serial": DEVICE_SERIAL,
            }
        ).encode()
        try:
            for target in _targets(target_ips):
                self._sock.sendto(payload, target)
            logger.info("SET_SCAN_ACTIVE sent: active=%s targets=%s", active, target_ips or ["broadcast"])
        except OSError as exc:
            logger.error("SET_SCAN_ACTIVE failed: %s", exc)

    def set_role(
        self,
        target_mac: str,
        role: NodeRole,
        persistent: bool = True,
        target_ip: str | None = None,
    ) -> None:
        target_mac = target_mac.strip().upper()
        payload = json.dumps(
            {
                "cmd": "SET_ROLE",
                "target_mac": target_mac,
                "role": role.value,
                "persist": persistent,
                "scan_active": self._state.is_scanning,
                "device_serial": DEVICE_SERIAL,
            }
        ).encode()
        try:
            targets = _targets([target_ip] if target_ip else None)
            for attempt in range(SET_ROLE_RETRY_COUNT):
                for target in targets:
                    self._sock.sendto(payload, target)
                if attempt < SET_ROLE_RETRY_COUNT - 1:
                    time.sleep(SET_ROLE_RETRY_DELAY_SECS)
            logger.info(
                "SET_ROLE: mac=%s role=%s persist=%s retries=%d targets=%s",
                target_mac,
                role.value,
                persistent,
                SET_ROLE_RETRY_COUNT,
                [target[0] for target in targets],
            )
            self._registry.set_role(target_mac, role)
        except OSError as exc:
            logger.error("SET_ROLE broadcast failed: %s", exc)

    def force_all_rx(self, nodes: list, persistent: bool = True) -> None:
        for node in nodes:
            mac = getattr(node, "mac", "")
            if not mac:
                continue
            self.set_role(
                mac,
                NodeRole.RX,
                persistent=persistent,
                target_ip=getattr(node, "ip", None),
            )

    def apply_single_tx(self, tx_mac: str, nodes: list, persistent: bool = False) -> bool:
        tx_mac = tx_mac.strip().upper()
        if not tx_mac:
            logger.warning("apply_single_tx skipped: empty tx_mac")
            return False

        rx_macs: list[str] = []
        valid_nodes: list = []
        target_present = False
        for node in nodes:
            mac = getattr(node, "mac", "").strip().upper()
            if not mac:
                continue
            valid_nodes.append(node)
            if mac == tx_mac:
                target_present = True
            else:
                rx_macs.append(mac)

        if not valid_nodes:
            return False

        if not target_present:
            logger.warning("apply_single_tx skipped: target tx not in nodes tx=%s", tx_mac)
            return False

        self._track_single_tx_locally(tx_mac, valid_nodes)
        self.switch_role(
            tx_mac,
            rx_macs,
            packet_count=TDM_PACKET_COUNT,
            interval_ms=TDM_INTERVAL_MS,
            guard_time_ms=TDM_GUARD_TIME_MS,
        )
        logger.info("apply_single_tx: tx=%s rx=%s persistent=%s", tx_mac, rx_macs, persistent)
        return True

    def _track_single_tx_locally(self, tx_mac: str, nodes: list) -> None:
        for node in nodes:
            mac = getattr(node, "mac", "").strip().upper()
            if not mac:
                continue
            self._registry.set_role(mac, NodeRole.TX if mac == tx_mac else NodeRole.RX)

    def observe_role(self, mac: str, role: NodeRole) -> None:
        mac = mac.strip().upper()
        force_rx = False
        expected_tx = None
        with self._lock:
            if role == NodeRole.RX:
                self._last_rx_seen_at[mac] = time.monotonic()

            expected_tx = self._pending_tx_mac or self._current_tx_mac or self._state.baseline_current_tx_mac
            if role == NodeRole.TX and expected_tx == mac:
                logger.info("handoff observed via HELLO: tx=%s", mac)
                self._pending_tx_observed = True
                self._current_tx_mac = mac
                self._state.observe_baseline_tx(mac)
                self._maybe_finish_pending_switch_locked()
            elif role == NodeRole.TX and expected_tx and expected_tx != mac:
                force_rx = True

        if force_rx:
            logger.warning(
                "unexpected TX observed via HELLO: mac=%s expected=%s -> forcing RX",
                mac,
                expected_tx,
            )
            self.set_role(mac, NodeRole.RX, persistent=False)

    def observe_ready(self, rx_mac: str, tx_mac: str) -> None:
        rx_mac = rx_mac.strip().upper()
        tx_mac = tx_mac.strip().upper()
        with self._lock:
            ready = self._ready_rx_by_tx.setdefault(tx_mac, set())
            if rx_mac not in ready:
                ready.add(rx_mac)
                logger.info("RX ready observed: tx=%s rx=%s", tx_mac, rx_mac)

            if self._pending_tx_mac != tx_mac:
                return

            self._pending_ready_rx.add(rx_mac)
            self._maybe_finish_pending_switch_locked()

    def observe_csi(self, rx_mac: str, tx_mac: str) -> None:
        rx_mac = rx_mac.strip().upper()
        tx_mac = tx_mac.strip().upper()
        if not rx_mac or not tx_mac:
            return

        with self._lock:
            ready = self._ready_rx_by_tx.setdefault(tx_mac, set())
            if rx_mac not in ready:
                ready.add(rx_mac)

            if self._pending_tx_mac != tx_mac or rx_mac not in self._pending_expected_rx:
                return

            if rx_mac not in self._pending_ready_rx:
                self._pending_ready_rx.add(rx_mac)
                logger.info("RX ready inferred from CSI: tx=%s rx=%s", tx_mac, rx_mac)
            self._maybe_finish_pending_switch_locked()

    def ready_rx_macs(self, tx_mac: str) -> set[str]:
        tx_mac = tx_mac.strip().upper()
        with self._lock:
            return set(self._ready_rx_by_tx.get(tx_mac, set()))

    def current_tx_mac(self) -> str | None:
        with self._lock:
            mac = self._current_tx_mac or self._state.baseline_current_tx_mac
        return mac.strip().upper() if mac else None

    def reconcile_alive_nodes(self, alive_macs: set[str]) -> bool:
        alive_macs = {mac.strip().upper() for mac in alive_macs}
        with self._lock:
            if not self._pending_tx_mac:
                return False

            if self._pending_tx_mac not in alive_macs:
                logger.warning(
                    "pending switch cleared: target tx dropped tx=%s alive=%s",
                    self._pending_tx_mac,
                    sorted(alive_macs),
                )
                self._clear_pending_switch_locked()
                return True

            dropped_rx = sorted(self._pending_expected_rx - alive_macs)
            if not dropped_rx:
                return False

            self._pending_expected_rx &= alive_macs
            self._pending_ready_rx &= alive_macs
            logger.warning(
                "pending switch pruned dropped rx: tx=%s dropped_rx=%s remaining_expected_rx=%s",
                self._pending_tx_mac,
                dropped_rx,
                sorted(self._pending_expected_rx),
            )
            self._maybe_finish_pending_switch_locked()
            return True

    def is_switch_in_progress(self) -> bool:
        return self._switch_in_progress()

    def _switch_in_progress(self) -> bool:
        with self._lock:
            pending_tx_mac = self._pending_tx_mac
            pending_deadline = self._pending_deadline

        if not pending_tx_mac:
            return False

        if time.monotonic() <= pending_deadline:
            with self._lock:
                missing_ready = sorted(self._pending_expected_rx - self._pending_ready_rx)
                tx_observed = self._pending_tx_observed
            logger.info(
                "rotate_tx: waiting for handoff/ready tx=%s tx_observed=%s missing_ready=%s",
                pending_tx_mac,
                tx_observed,
                missing_ready,
            )
            return True

        with self._lock:
            missing_ready = sorted(self._pending_expected_rx - self._pending_ready_rx)
            recovery_attempts = self._pending_recovery_attempts
        logger.warning("rotate_tx: AP handoff timeout for tx=%s missing_ready=%s", pending_tx_mac, missing_ready)

        if missing_ready and recovery_attempts < PENDING_RECOVERY_MAX_ATTEMPTS:
            for mac in missing_ready:
                self.set_role(mac, NodeRole.RX, persistent=False)
            with self._lock:
                if self._pending_tx_mac == pending_tx_mac:
                    self._pending_recovery_attempts += 1
                    self._pending_deadline = time.monotonic() + TX_REBOOT_BUDGET_S
            logger.warning(
                "rotate_tx: forced RX recovery sent for tx=%s missing_ready=%s attempt=%d",
                pending_tx_mac,
                missing_ready,
                recovery_attempts + 1,
            )
            return True

        with self._lock:
            if self._pending_tx_mac == pending_tx_mac:
                self._clear_pending_switch_locked()
        return False

    def rotate_tx(self) -> str | None:
        if self._switch_in_progress():
            return None

        alive_nodes = [
            node
            for node in self._registry.alive_nodes(ROLE_SWITCH_NODE_TIMEOUT_SECS)
            if node.esp_num is not None
        ]
        if not alive_nodes:
            logger.warning("rotate_tx: no alive paired nodes")
            return None

        if len(alive_nodes) < 2:
            logger.debug("rotate_tx: only 1 paired node, skipping rotation")
            return None

        # esp_num 순서로 정렬, None은 뒤로
        sorted_nodes = sorted(
            alive_nodes,
            key=lambda n: (n.esp_num is None, n.esp_num or 0, n.mac),
        )

        old_tx = self._intended_tx_node(sorted_nodes)
        if old_tx is None:
            new_tx = sorted_nodes[0]
        else:
            # 현재 TX의 다음 인덱스 → round-robin
            indices = [i for i, n in enumerate(sorted_nodes) if n.mac == old_tx.mac]
            cur_idx = indices[0] if indices else -1
            new_tx = sorted_nodes[(cur_idx + 1) % len(sorted_nodes)]

        if old_tx is not None and old_tx.mac != new_tx.mac:
            demote_started_at = time.monotonic()
            self.set_role(
                old_tx.mac,
                NodeRole.RX,
                persistent=False,
                target_ip=getattr(old_tx, "ip", None),
            )
            self._wait_for_rx_after(old_tx.mac, demote_started_at)

        if not self.apply_single_tx(new_tx.mac, sorted_nodes, persistent=False):
            return None
        logger.info("TX rotated: %s -> %s", old_tx.mac if old_tx else "none", new_tx.mac)
        return new_tx.mac

    def _intended_tx_node(self, sorted_nodes: list) -> object | None:
        with self._lock:
            intended_mac = self._current_tx_mac or self._state.baseline_current_tx_mac

        if intended_mac:
            intended_mac = intended_mac.strip().upper()
            for node in sorted_nodes:
                if getattr(node, "mac", "").strip().upper() == intended_mac:
                    return node

        return self._registry.get_tx()

    def _wait_for_rx_after(self, mac: str, started_at: float) -> bool:
        mac = mac.strip().upper()
        deadline = time.monotonic() + TX_DEMOTE_CONFIRM_TIMEOUT_S
        while time.monotonic() < deadline:
            with self._lock:
                seen_at = self._last_rx_seen_at.get(mac, 0.0)
            if seen_at >= started_at:
                logger.info("TX demote confirmed by HELLO: mac=%s", mac)
                return True
            time.sleep(TX_DEMOTE_POLL_INTERVAL_S)

        logger.warning(
            "TX demote confirm timeout: mac=%s timeout_s=%.2f",
            mac,
            TX_DEMOTE_CONFIRM_TIMEOUT_S,
        )
        return False

    def _maybe_finish_pending_switch_locked(self) -> None:
        if not self._pending_tx_mac:
            return

        if self._pending_expected_rx and not self._pending_ready_rx:
            return

        logger.info(
            "handoff ready sufficient: tx=%s ready_rx=%s missing_rx=%s tx_observed=%s",
            self._pending_tx_mac,
            sorted(self._pending_ready_rx),
            sorted(self._pending_expected_rx - self._pending_ready_rx),
            self._pending_tx_observed,
        )
        self._clear_pending_switch_locked()

    def _clear_pending_switch_locked(self) -> None:
        self._pending_tx_mac = None
        self._pending_deadline = 0.0
        self._pending_tx_observed = False
        self._pending_expected_rx = set()
        self._pending_ready_rx = set()
        self._pending_recovery_attempts = 0
