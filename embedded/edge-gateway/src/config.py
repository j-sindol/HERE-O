import os

# ── ESP32 ↔ RPi (D2D) ─────────────────────────────────────────────────────────
CSI_PORT        = int(os.environ.get("CSI_PORT",     5001))  # RX → RPi CSI JSON
CONTROL_PORT    = int(os.environ.get("CONTROL_PORT", 5002))  # RPi → ESP SWITCH_ROLE broadcast
DISCOVERY_PORT  = int(os.environ.get("DISCOVERY_PORT", 9000))  # ESP → RPi HELLO

# TDM defaults (override per SWITCH_ROLE call)
TDM_PACKET_COUNT  = int(os.environ.get("TDM_PACKET_COUNT",  100))
TDM_INTERVAL_MS   = int(os.environ.get("TDM_INTERVAL_MS",    10))
TDM_GUARD_TIME_MS = int(os.environ.get("TDM_GUARD_TIME_MS",   3))

# ── RPi ↔ EC2 (MQTT) ──────────────────────────────────────────────────────────
MQTT_BROKER = os.environ.get("MQTT_BROKER", "localhost")
MQTT_PORT   = int(os.environ.get("MQTT_PORT", 1883))

# Serial number of this RPi (used for home-assignment topic subscription).
RPI_SERIAL = os.environ.get("RPI_SERIAL", "RPI-DEFAULT-SERIAL")

# ── RPi ↔ EC2 (WebSocket — Baseline upload) ───────────────────────────────────
SERVER_WS_URL = os.environ.get("SERVER_WS_URL", "ws://localhost:8080")

# ── Timing ────────────────────────────────────────────────────────────────────
HEALTHCHECK_INTERVAL_S = 30
OCCUPANCY_INTERVAL_S   = 0.5   # 500 ms per spec

# TX rotation (0 = disabled; set > 0 to enable automatic TDM rotation)
TX_ROTATION_INTERVAL_S = int(os.environ.get("TX_ROTATION_INTERVAL_S", 0))


# ── MQTT topic helpers ─────────────────────────────────────────────────────────
def topic_healthcheck(home_id: str) -> str:
    return f"hereo/{home_id}/status/healthcheck"

def topic_occupancy(home_id: str) -> str:
    return f"hereo/{home_id}/event/occupancy"

def topic_control_system(home_id: str) -> str:
    return f"hereo/{home_id}/control/system"

def topic_control_baseline(home_id: str) -> str:
    return f"hereo/{home_id}/control/baseline"

def topic_control_layout(home_id: str) -> str:
    return f"hereo/{home_id}/control/layout"

def topic_home_assignment(serial: str) -> str:
    return f"hereo/device/{serial}/home-assignment"
