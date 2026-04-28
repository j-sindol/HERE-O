import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# ── ESP32 ↔ RPi (D2D) ─────────────────────────────────────────────────────────
CSI_PORT = int(os.environ.get("CSI_PORT", 5001))  # RX → RPi CSI JSON
CONTROL_PORT = int(
    os.environ.get("CONTROL_PORT", 5002)
)  # RPi → ESP SWITCH_ROLE broadcast
DISCOVERY_PORT = int(os.environ.get("DISCOVERY_PORT", 9000))  # ESP → RPi HELLO

# TDM defaults (override per SWITCH_ROLE call)
TDM_PACKET_COUNT = int(os.environ.get("TDM_PACKET_COUNT", 100))
TDM_INTERVAL_MS = int(os.environ.get("TDM_INTERVAL_MS", 10))
TDM_GUARD_TIME_MS = int(os.environ.get("TDM_GUARD_TIME_MS", 3))

# ── RPi ↔ EC2 (MQTT) ──────────────────────────────────────────────────────────
MQTT_BROKER = os.getenv("MQTT_BROKER", "k14a206.p.ssafy.io")
MQTT_PORT = int(os.getenv("MQTT_PORT", "443"))
MQTT_PATH = os.getenv("MQTT_PATH", "/mqtt")
MQTT_USE_TLS = os.getenv("MQTT_USE_TLS", "true").lower() == "true"

# ── Timing ────────────────────────────────────────────────────────────────────
HEALTHCHECK_INTERVAL_S = 30
OCCUPANCY_INTERVAL_S = 0.5  # 500 ms per spec

# TX rotation (0 = disabled; set > 0 to enable automatic TDM rotation)
TX_ROTATION_INTERVAL_S = int(os.environ.get("TX_ROTATION_INTERVAL_S", 0))


def _default_serial() -> str:
    for iface in ("eth0", "wlan0"):
        try:
            mac = open(f"/sys/class/net/{iface}/address").read().strip()
            if mac and mac != "00:00:00:00:00:00":
                return f"RPI-MAC-{mac}"
        except OSError:
            continue
    return "RPI-UNKNOWN"


def _resolve_serial() -> str:
    serial = os.getenv("DEVICE_SERIAL")
    if serial:
        return serial
    serial = _default_serial()
    env_path = Path(__file__).parent.parent / ".env"
    try:
        lines = env_path.read_text().splitlines() if env_path.exists() else []
        lines = [l for l in lines if not l.startswith("DEVICE_SERIAL=")]
        lines.append(f"DEVICE_SERIAL={serial}")
        env_path.write_text("\n".join(lines) + "\n")
    except OSError:
        pass
    return serial


DEVICE_SERIAL = _resolve_serial()
WS_SERVER = os.getenv("WS_SERVER", "ws://localhost:8080")

CSI_UDP_PORT = 5001
CTRL_UDP_PORT = 5002
CTRL_BROADCAST = os.getenv("CTRL_BROADCAST", "255.255.255.255")

STORE_DIR = Path(os.getenv("STORE_DIR", "/tmp/edge-gateway"))

NODE_TIMEOUT_SECS = 60
HEALTHCHECK_SECS = 30
OCCUPANCY_SECS = 0.5
FREQ_MHZ = 2412  # 2.4GHz CH1 고정 (device-device spec)

SWITCH_PACKET_COUNT = int(os.getenv("SWITCH_PACKET_COUNT", "100"))
SWITCH_INTERVAL_MS = int(os.getenv("SWITCH_INTERVAL_MS", "10"))
SWITCH_GUARD_MS = int(os.getenv("SWITCH_GUARD_MS", "3"))
