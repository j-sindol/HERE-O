import json
import logging
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from core.config import STORE_DIR

log = logging.getLogger(__name__)

STORE_DIR.mkdir(parents=True, exist_ok=True)

_BASELINE = STORE_DIR / "baseline.json"
_LAYOUT = STORE_DIR / "layout.json"
_HOME_ID = STORE_DIR / "home_id.txt"
_PAIRINGS = STORE_DIR / "esp_pairings.json"
_INITIAL_TX = STORE_DIR / "initial_tx.json"


def _write(path: Path, data: dict):
    _atomic_write_text(path, json.dumps(data))


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
        text=True,
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def _read(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def save_baseline(data: dict):
    _write(_BASELINE, data)
    log.info("baseline v%d stored", data.get("baseline_version"))


def load_baseline() -> dict | None:
    return _read(_BASELINE)


def save_layout(data: dict):
    _write(_LAYOUT, data)
    log.info("layout stored (%d nodes)", len(data.get("esp_nodes", [])))


def load_layout() -> dict | None:
    return _read(_LAYOUT)


def save_home_id(home_id: str):
    _atomic_write_text(_HOME_ID, home_id)


def load_home_id() -> str | None:
    try:
        home_id = _HOME_ID.read_text(encoding="utf-8").strip()
        return home_id or None
    except FileNotFoundError:
        return None


def save_pairing(home_id: str, mappings: dict[int, str]):
    payload = _read(_PAIRINGS) or {"homes": {}}
    payload["homes"][home_id] = {
        "home_id": home_id,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "mac_mappings": [
            {"esp_num": esp_num, "mac": mac}
            for esp_num, mac in sorted(mappings.items())
        ],
    }
    _write(_PAIRINGS, payload)
    log.info("pairing stored (%s, %d nodes)", home_id, len(mappings))


def load_pairing(home_id: str) -> dict[int, str]:
    payload = _read(_PAIRINGS) or {}
    home_data = payload.get("homes", {}).get(home_id, {})
    mappings = {}
    for item in home_data.get("mac_mappings", []):
        try:
            mappings[int(item["esp_num"])] = str(item["mac"])
        except (KeyError, TypeError, ValueError):
            continue
    return mappings


def save_initial_tx(home_id: str, mac: str):
    payload = _read(_INITIAL_TX) or {"homes": {}}
    payload["homes"][home_id] = {
        "home_id": home_id,
        "mac": mac.strip().upper(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    _write(_INITIAL_TX, payload)
    log.info("initial TX stored (%s -> %s)", home_id, mac.strip().upper())


def load_initial_tx(home_id: str) -> str | None:
    payload = _read(_INITIAL_TX) or {}
    home_data = payload.get("homes", {}).get(home_id, {})
    mac = home_data.get("mac")
    if not isinstance(mac, str):
        return None
    mac = mac.strip().upper()
    return mac or None
