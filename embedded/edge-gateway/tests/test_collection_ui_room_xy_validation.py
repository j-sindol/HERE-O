from pathlib import Path
import importlib.util
import sys
import types

import pytest


SRC_DIR = Path(__file__).resolve().parents[1] / "src"
SOURCE = SRC_DIR / "app" / "collection_ui.py"
sys.path.insert(0, str(SRC_DIR))
sys.modules.setdefault("dotenv", types.SimpleNamespace(load_dotenv=lambda *_, **__: None))


def load_collection_ui_module():
    spec = importlib.util.spec_from_file_location("collection_ui_under_test", SOURCE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_room_xy_schema_accepts_coordinate_fields_without_location_label() -> None:
    collection_ui = load_collection_ui_module()
    record = {
        "occupancy_label": 1,
        "person_count": 1,
        "location_label": None,
        "location_schema": "room_xy_v1",
        "room_x_norm": 0.35,
        "room_y_norm": 0.7,
        "sensing_roi_x_norm": 0.35,
        "sensing_roi_y_norm": 0.7,
        "floorplan_x_norm": 0.35,
        "floorplan_y_norm": 0.7,
    }

    collection_ui._validate_label_ranges(record)


@pytest.mark.parametrize("field", ["room_x_norm", "room_y_norm", "floorplan_x_norm"])
def test_room_xy_schema_rejects_out_of_range_norm_fields(field: str) -> None:
    collection_ui = load_collection_ui_module()
    record = {
        "occupancy_label": 1,
        "location_label": None,
        "location_schema": "room_xy_v1",
        "room_x_norm": 0.5,
        "room_y_norm": 0.5,
        "floorplan_x_norm": 0.5,
        "floorplan_y_norm": 0.5,
    }
    record[field] = 1.5

    with pytest.raises(ValueError, match=f"{field} must be between 0 and 1"):
        collection_ui._validate_label_ranges(record)


def test_room_xy_schema_rejects_legacy_location_label() -> None:
    collection_ui = load_collection_ui_module()
    record = {
        "occupancy_label": 1,
        "location_label": 0,
        "location_schema": "room_xy_v1",
        "room_x_norm": 0.5,
        "room_y_norm": 0.5,
    }

    with pytest.raises(ValueError, match="room_xy_v1 events must not set location_label"):
        collection_ui._validate_label_ranges(record)
