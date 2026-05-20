import os
import logging
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

log = logging.getLogger(__name__)

MQTT_BROKER = os.getenv("MQTT_BROKER", "k14a206.p.ssafy.io")
MQTT_PORT = int(os.getenv("MQTT_PORT", "443"))
MQTT_PATH = os.getenv("MQTT_PATH", "/mqtt")
MQTT_USE_TLS = os.getenv("MQTT_USE_TLS", "true").lower() == "true"


def _default_serial() -> str:
    for iface in ("eth0", "wlan0"):
        try:
            mac = open(f"/sys/class/net/{iface}/address").read().strip()
            if mac and mac != "00:00:00:00:00:00":
                log.info("resolved DEVICE_SERIAL from %s mac: %s", iface, mac)
                return f"RPI-MAC-{mac}"
        except OSError:
            continue
    log.warning("failed to resolve DEVICE_SERIAL from eth0/wlan0, using fallback")
    return "RPI-UNKNOWN"


def _persist_serial(serial: str) -> None:
    env_path = Path(__file__).resolve().parents[2] / ".env"
    try:
        lines = env_path.read_text().splitlines() if env_path.exists() else []
        lines = [line for line in lines if not line.startswith("DEVICE_SERIAL=")]
        lines.append(f"DEVICE_SERIAL={serial}")
        env_path.write_text("\n".join(lines) + "\n")
        log.info("persisted DEVICE_SERIAL to %s: %s", env_path, serial)
    except OSError as exc:
        log.warning("failed to persist DEVICE_SERIAL to %s: %s", env_path, exc)


def _resolve_serial() -> str:
    resolved_serial = _default_serial()
    env_serial = os.getenv("DEVICE_SERIAL")

    if env_serial == resolved_serial:
        log.info("DEVICE_SERIAL already matches resolved mac-based serial: %s", resolved_serial)
        return resolved_serial

    if env_serial and env_serial != resolved_serial:
        log.warning(
            "DEVICE_SERIAL mismatch: env=%s resolved=%s - updating to resolved value",
            env_serial,
            resolved_serial,
        )

    _persist_serial(resolved_serial)
    return resolved_serial


DEVICE_SERIAL = _resolve_serial()


def _normalize_optional_mac(value: str | None) -> str:
    if not value:
        return ""
    mac = value.strip().upper()
    return "" if mac in {"", "00:00:00:00:00:00"} else mac


def _resolve_store_dir() -> Path:
    if configured := os.getenv("STORE_DIR"):
        return Path(configured)

    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return Path("/var/lib/edge-gateway")

    state_home = os.getenv("XDG_STATE_HOME")
    if state_home:
        return Path(state_home) / "edge-gateway"

    return Path.home() / ".local" / "state" / "edge-gateway"


AP_SSID = os.getenv("AP_SSID", "CSI_TEST_AP")
AP_PASSWORD = os.getenv("AP_PASSWORD", "12345678")
AP_BSSID = _normalize_optional_mac(os.getenv("AP_BSSID"))
if not AP_BSSID:
    log.info("AP_BSSID not configured; ESP provisioning will use SSID/password without BSSID pinning")

WS_SERVER = os.getenv("WS_SERVER", os.getenv("SERVER_WS_URL", "ws://localhost:8080"))

CSI_UDP_PORT = int(os.getenv("CSI_PORT", "5001"))
CTRL_UDP_PORT = int(os.getenv("CONTROL_PORT", "5002"))
CTRL_BROADCAST = os.getenv("CTRL_BROADCAST", "255.255.255.255")
DISCOVERY_PORT = int(os.getenv("DISCOVERY_PORT", "9000"))

STORE_DIR = _resolve_store_dir()
BASELINE_RECORDINGS_DIR = Path(
    os.getenv("BASELINE_RECORDINGS_DIR", str(STORE_DIR / "baseline-recordings"))
)
RAW_CSI_COLLECTIONS_DIR = Path(
    os.getenv("RAW_CSI_COLLECTIONS_DIR", str(STORE_DIR / "hereo-csi-collections"))
)
RAW_CSI_ROOM_ID = os.getenv("RAW_CSI_ROOM_ID", "").strip()
RAW_CSI_NODE_ID = os.getenv("RAW_CSI_NODE_ID", DEVICE_SERIAL).strip() or DEVICE_SERIAL
RAW_CSI_ROTATE_MB = int(os.getenv("RAW_CSI_ROTATE_MB", "256"))
COLLECTION_UI_ENABLED = os.getenv("COLLECTION_UI_ENABLED", "true").lower() == "true"
COLLECTION_UI_HOST = os.getenv("COLLECTION_UI_HOST", "0.0.0.0")
COLLECTION_UI_PORT = int(os.getenv("COLLECTION_UI_PORT", "8765"))
COLLECTION_EVENT_GUARD_SECONDS = int(os.getenv("COLLECTION_EVENT_GUARD_SECONDS", "15"))
MODEL_INFERENCE_DIR = Path(
    os.getenv(
        "MODEL_INFERENCE_DIR",
        str(Path(__file__).resolve().parents[2] / "models" / "current"),
    )
)

NODE_TIMEOUT_SECS = int(os.getenv("NODE_TIMEOUT_SECS", "13"))
HEALTHCHECK_SECS = float(os.getenv("HEALTHCHECK_SECS", "30"))
OCCUPANCY_SECS = float(os.getenv("OCCUPANCY_SECS", "0.5"))
FREQ_MHZ = int(os.getenv("FREQ_MHZ", "2412"))
VERBOSE_RUNTIME_LOGS = os.getenv("VERBOSE_RUNTIME_LOGS", "false").lower() == "true"
FRAME_GROUPER_WARMUP_MS = 1500
BASELINE_DURATION_S = float(os.getenv("BASELINE_DURATION_S", "600"))
BASELINE_SAMPLING_RATE_HZ = float(os.getenv("BASELINE_SAMPLING_RATE_HZ", "20.0"))
CSI_STATS_LOG_INTERVAL_S = 5.0

SWITCH_PACKET_COUNT = int(os.getenv("SWITCH_PACKET_COUNT", "100"))
SWITCH_INTERVAL_MS = int(os.getenv("SWITCH_INTERVAL_MS", "10"))
SWITCH_GUARD_MS = int(os.getenv("SWITCH_GUARD_MS", "2000"))
SWITCHING_MODE = "frame" if os.getenv("SWITCHING_MODE", "time").lower() == "frame" else "time"
FRAME_COMPLETE_ROTATE_COUNT = int(os.getenv("FRAME_COMPLETE_ROTATE_COUNT", "1"))
TX_ROTATION_INTERVAL_S = int(os.getenv("TX_ROTATION_INTERVAL_S", "0"))
# ESP reboot + AP handoff + wlan0 reconnect 에 필요한 여유 시간
TX_REBOOT_BUDGET_S = int(os.getenv("TX_REBOOT_BUDGET_S", "15"))
TX_DEMOTE_CONFIRM_TIMEOUT_S = float(os.getenv("TX_DEMOTE_CONFIRM_TIMEOUT_S", "0.7"))
TX_DEMOTE_POLL_INTERVAL_S = float(os.getenv("TX_DEMOTE_POLL_INTERVAL_S", "0.05"))
READY_FOR_TX_TIMEOUT_S = float(os.getenv("READY_FOR_TX_TIMEOUT_S", "3.0"))
START_TX_FIRST_CSI_TIMEOUT_S = float(os.getenv("START_TX_FIRST_CSI_TIMEOUT_S", "5.0"))
SCAN_BURST_INTERVAL_S = float(os.getenv("SCAN_BURST_INTERVAL_S", "3"))
_DEFAULT_ROTATION_INTERVAL_S = (
    float(TX_ROTATION_INTERVAL_S)
    if TX_ROTATION_INTERVAL_S > 0
    else ((SWITCH_PACKET_COUNT * SWITCH_INTERVAL_MS + SWITCH_GUARD_MS) / 1000)
    + TX_REBOOT_BUDGET_S
)
CSI_RX_ACTIVE_TIMEOUT_SECS = float(
    os.getenv(
        "CSI_RX_ACTIVE_TIMEOUT_SECS",
        str(max(float(NODE_TIMEOUT_SECS), _DEFAULT_ROTATION_INTERVAL_S + 2.0)),
    )
)
ROLE_SWITCH_NODE_TIMEOUT_SECS = float(
    os.getenv(
        "ROLE_SWITCH_NODE_TIMEOUT_SECS",
        str(max(NODE_TIMEOUT_SECS, TX_REBOOT_BUDGET_S + 12)),
    )
)

# Compatibility aliases for the refactored gateway modules.
CSI_PORT = CSI_UDP_PORT
CONTROL_PORT = CTRL_UDP_PORT
TDM_PACKET_COUNT = SWITCH_PACKET_COUNT
TDM_INTERVAL_MS = SWITCH_INTERVAL_MS
TDM_GUARD_TIME_MS = SWITCH_GUARD_MS

# Compatibility defaults for readiness and runtime switching modules.
BASELINE_FIRST_FRAME_TIMEOUT_S = float(os.getenv("BASELINE_FIRST_FRAME_TIMEOUT_S", "30"))
BASELINE_MIN_ALIVE_NODES = int(os.getenv("BASELINE_MIN_ALIVE_NODES", "8"))
BASELINE_NODE_WAIT_TIMEOUT_S = float(os.getenv("BASELINE_NODE_WAIT_TIMEOUT_S", "60"))
BASELINE_NODE_WAIT_POLL_S = float(os.getenv("BASELINE_NODE_WAIT_POLL_S", "0.5"))
BASELINE_READY_STABLE_S = float(os.getenv("BASELINE_READY_STABLE_S", "2.0"))
