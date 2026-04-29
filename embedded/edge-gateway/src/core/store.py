import json
import logging
from pathlib import Path

from core.config import STORE_DIR

log = logging.getLogger(__name__)

STORE_DIR.mkdir(parents=True, exist_ok=True)

_BASELINE = STORE_DIR / "baseline.json"
_LAYOUT = STORE_DIR / "layout.json"
_HOME_ID = STORE_DIR / "home_id.txt"


def _write(path: Path, data: dict):
    path.write_text(json.dumps(data), encoding="utf-8")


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
    _HOME_ID.write_text(home_id, encoding="utf-8")


def load_home_id() -> str | None:
    try:
        home_id = _HOME_ID.read_text(encoding="utf-8").strip()
        return home_id or None
    except FileNotFoundError:
        return None
